"""Build GeoNames indexes through mappings and time matching on three texts (M9).

Run from the repository root in the project's uv environment, after fetch.py and synthtext.py:

    uv run python tools/geonames/bench.py
    uv run python tools/geonames/bench.py --vocabularies cities15000,cities500 --budget 120

For every vocabulary in mappings/, the script builds an index with the release CLI
(`build --mapping`), measuring wall time and peak memory with tools/retrieval-eval's
measure_command.py, and checks the index's concept count against an independent count of the
rows the mapping keeps. Then it opens each index (trusted) and matches GeoVirus, the synthetic
text and 1,000 MedMentions documents with a one-source Extractor: one thread, Jaccard, thresholds
1.0 and 0.8, warm cache after one untimed pass, every timing loop limited by --budget.

Only aggregate numbers are written (results/*.md and *.json). No GeoNames, GeoVirus, MedMentions
or generated text goes into results or logs. --top-terms prints the most frequent matched terms
to the terminal only, to help review exclude.txt; don't save that output.
"""

import argparse
import ctypes
import datetime
import hashlib
import io
import json
import math
import os
import platform
import subprocess
import sys
import time
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from fetch import GEOVIRUS, check, load_manifest, matches

import speed_metal_oxide
from speed_metal_oxide import Extractor, Source, Vocabulary

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DATA = HERE / "data"
MAPPINGS = HERE / "mappings"
INDEXES = DATA / "indexes"
LOGS = DATA / "logs"
MEASURE = REPO / "tools" / "retrieval-eval" / "measure_command.py"
MEDMENTIONS = REPO / "tools" / "medmentions" / "data" / "full" / "data" / "corpus_pubtator.txt"
SYNTHETIC = DATA / "synthetic" / "cities500-1"
EXCLUDE = HERE / "exclude.txt"
CLI = (
    REPO
    / "target"
    / "release"
    / ("speed-metal-oxide.exe" if sys.platform == "win32" else "speed-metal-oxide")
)
VOCABULARIES = ("cities15000", "cities500", "allCountries", "allCountries-PA")
TEXTS = ("geovirus", "synthetic", "medmentions")
THRESHOLDS = (1.0, 0.8)
MEDMENTIONS_DOCS = 1000
SOURCE_NAME = "geonames"
PROGRESS_SECONDS = 10.0

# Rust's char::is_whitespace (Unicode White_Space), which the mapping reader trims a term with.
# Python's str.strip() would also remove U+001C to U+001F.
WHITE_SPACE = "".join(
    chr(c)
    for c in [
        *range(0x09, 0x0E),
        0x20,
        0x85,
        0xA0,
        0x1680,
        *range(0x2000, 0x200B),
        0x2028,
        0x2029,
        0x202F,
        0x205F,
        0x3000,
    ]
)
# The mapping keys the count check understands; anything else is refused rather than ignored.
COUNTED_KEYS = {
    "path",
    "delimiter",
    "header",
    "quoting",
    "columns",
    "id",
    "terms",
    "categories",
    "keep_if",
}


# ---------------------------------------------------------------------------------------------
# Count check


@dataclass(frozen=True)
class KeptCount:
    """What a mapping keeps from its file, counted in Python."""

    rows: int  # rows read (blank lines aren't rows)
    passed_filter: int  # rows that pass every keep_if test
    concepts: int  # distinct IDs among those with at least one nonblank term


def _keep_test(condition: dict[str, Any]) -> tuple[int, str, Any]:
    tests = [key for key in ("equals", "in", "not_in", "empty") if key in condition]
    if len(tests) != 1 or set(condition) != {"column", tests[0]}:
        raise ValueError("a keep_if condition needs a column and exactly one test")
    return int(condition["column"]), tests[0], condition[tests[0]]


def _holds(test: str, expected: Any, value: str) -> bool:
    if test == "equals":
        return bool(value == expected)
    if test == "in":
        return value in expected
    if test == "not_in":
        return value not in expected
    return (value == "") == bool(expected)


def count_kept(mapping: Path) -> KeptCount:
    """Count, independently of the core, the rows and concepts a mapping keeps.

    Supports the mappings in mappings/: one file, no header, no quoting, numbered columns and a
    fixed column count. A row is kept if it has the column count, passes every keep_if test and
    has at least one term that isn't blank (the core trims terms with Rust's whitespace rule;
    lowercase and Unicode folding are off). Concepts are the distinct IDs of kept rows. Like the
    csv crate, a record ends at CR, LF or CRLF, and blank lines are skipped.
    """
    spec = tomllib.loads(mapping.read_text("utf-8"))
    files = spec.get("file", [])
    if set(spec) != {"file"} or len(files) != 1:
        raise ValueError(f"{mapping.name}: the count check supports one [[file]] and nothing else")
    table: dict[str, Any] = files[0]
    if unknown := set(table) - COUNTED_KEYS:
        raise ValueError(f"{mapping.name}: the count check doesn't support {sorted(unknown)}")
    if table["header"] or table["quoting"]:
        raise ValueError(f"{mapping.name}: the count check needs header and quoting off")
    delimiter: str = table["delimiter"]
    columns = int(table["columns"])
    id_column = int(table["id"])
    terms = [int(t) if isinstance(t, int) else int(t["column"]) for t in table["terms"]]
    tests = [_keep_test(c) for c in table.get("keep_if", [])]
    rows = passed = 0
    ids: set[str] = set()
    with (mapping.parent / table["path"]).open("rb") as source:
        for number, raw in enumerate(source, start=1):
            line = raw.removeprefix(b"\xef\xbb\xbf") if number == 1 else raw
            for record in line.rstrip(b"\n").split(b"\r"):
                if not record:
                    continue
                try:
                    fields = record.decode("utf-8").split(delimiter)
                except UnicodeDecodeError:
                    raise ValueError(f"{mapping.name}: line {number} is not UTF-8") from None
                if len(fields) != columns or not fields[id_column]:
                    raise ValueError(f"{mapping.name}: line {number} is malformed")
                rows += 1
                if not all(_holds(test, value, fields[c]) for c, test, value in tests):
                    continue
                passed += 1
                if any(fields[c].strip(WHITE_SPACE) for c in terms):
                    ids.add(fields[id_column])
    return KeptCount(rows, passed, len(ids))


# ---------------------------------------------------------------------------------------------
# Tallying results


class HasTerm(Protocol):
    @property
    def term(self) -> str: ...


@dataclass
class Tally:
    """Match counts over a set of documents, with and without the exclude list."""

    groups: int = 0
    entries: int = 0
    largest_group: int = 0
    groups_after_exclude: int = 0
    entries_after_exclude: int = 0

    def add(self, groups: Sequence[Sequence[HasTerm]], exclude: frozenset[str]) -> None:
        """Add one document's groups. An entry is excluded if its term is in the list; a group
        whose entries are all excluded is dropped."""
        for group in groups:
            self.groups += 1
            self.entries += len(group)
            self.largest_group = max(self.largest_group, len(group))
            kept = sum(1 for entry in group if entry.term not in exclude)
            self.entries_after_exclude += kept
            self.groups_after_exclude += kept > 0


def read_exclude(path: Path) -> frozenset[str]:
    """One name per line, compared exactly; blank lines and lines starting with # are skipped."""
    lines = path.read_text("utf-8").splitlines()
    return frozenset(line for line in lines if line and not line.startswith("#"))


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile of sorted values (q in (0, 1])."""
    if not sorted_values:
        return math.nan
    return sorted_values[max(0, math.ceil(q * len(sorted_values)) - 1)]


# ---------------------------------------------------------------------------------------------
# Texts


@dataclass(frozen=True)
class TextSet:
    name: str
    documents: list[str]
    description: str

    @property
    def characters(self) -> int:
        return sum(len(d) for d in self.documents)

    @property
    def utf8_bytes(self) -> int:
        return sum(len(d.encode("utf-8")) for d in self.documents)


def load_geovirus(data: Path) -> TextSet:
    path = data / GEOVIRUS.name
    if not matches(path, GEOVIRUS.size, GEOVIRUS.sha256):
        raise SystemExit(f"{path} is missing or not the pinned file: run fetch.py")
    root = ET.parse(path).getroot()
    docs = [article.findtext("text") or "" for article in root.iter("article")]
    return TextSet("geovirus", docs, "GeoVirus: each article's text (annotations ignored)")


def load_synthetic(folder: Path) -> tuple[TextSet, str]:
    """The synthetic documents, checked against their manifest, and the manifest's SHA-256."""
    manifest_path = folder / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"{folder} has no manifest.json: run synthtext.py on cities500.txt")
    manifest_bytes = manifest_path.read_bytes()
    manifest: dict[str, Any] = json.loads(manifest_bytes)
    docs: list[str] = []
    for name, digest in sorted(manifest["documents"].items()):
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"{folder / name} differs from its manifest: run synthtext.py again")
        docs.append(data.decode("utf-8"))
    description = (
        f"synthetic, from {manifest['source']} (seed {manifest['seed']}, "
        f"{manifest['docs']} documents of {manifest['words']} words)"
    )
    return TextSet("synthetic", docs, description), hashlib.sha256(manifest_bytes).hexdigest()


def load_medmentions(path: Path, count: int) -> TextSet:
    if not path.is_file():
        raise SystemExit(f"{path} is missing: run python tools/medmentions/fetch.py")
    sys.path.insert(0, str(REPO / "tools" / "medmentions"))
    from pubtator import read  # noqa: PLC0415  # pyright: ignore

    docs: list[str] = [doc.text for doc in read(path)[:count]]  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return TextSet("medmentions", docs, f"MedMentions full, first {count} titles and abstracts")


# ---------------------------------------------------------------------------------------------
# Environment


def _run(command: Sequence[str], **kwargs: Any) -> str:
    result = subprocess.run(command, check=True, capture_output=True, text=True, **kwargs)
    return str(result.stdout).strip()


def _cpu_name() -> str:
    if sys.platform == "win32":
        import winreg  # noqa: PLC0415 - Windows only

        key = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
            return str(winreg.QueryValueEx(handle, "ProcessorNameString")[0]).strip()
    return platform.processor() or platform.machine()


def _ram_gib() -> float:
    if sys.platform == "win32":

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_uint32),
                ("load", ctypes.c_uint32),
                ("total_physical", ctypes.c_uint64),
                ("available_physical", ctypes.c_uint64),
                ("total_page_file", ctypes.c_uint64),
                ("available_page_file", ctypes.c_uint64),
                ("total_virtual", ctypes.c_uint64),
                ("available_virtual", ctypes.c_uint64),
                ("available_extended_virtual", ctypes.c_uint64),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(MemoryStatus)
        ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(status))
        return status.total_physical / 2**30
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30


def environment(*, cargo: bool) -> dict[str, Any]:
    """Machine, commit and how the CLI and the Python extension were built."""
    build_cli = ["cargo", "build", "--release", "-p", "speed-metal-oxide-cli"]
    if cargo:
        print("building the CLI: " + " ".join(build_cli), file=sys.stderr)
        subprocess.run(build_cli, check=True, cwd=REPO)
    if not CLI.is_file():
        raise SystemExit(f"{CLI} is missing: run {' '.join(build_cli)}")
    code_paths = ["crates", "python", "Cargo.toml", "Cargo.lock", "pyproject.toml"]
    changes = _run(["git", "status", "--porcelain", "--", *code_paths], cwd=REPO)
    return {
        "date": datetime.date.today().isoformat(),
        "cpu": _cpu_name(),
        "ram_gib": round(_ram_gib(), 1),
        "os": platform.platform(),
        "commit": _run(["git", "rev-parse", "HEAD"], cwd=REPO),
        "code_changes": bool(changes),
        "rustc": _run(["rustc", "--version"]),
        "cli": {"build": " ".join(build_cli), "version": _run([str(CLI), "--version"])},
        "python": platform.python_version(),
        "extension": {
            "version": speed_metal_oxide.__version__,
            "file": Path(str(speed_metal_oxide._core.__file__)).name,
            "build": "uv sync (maturin PEP 517 backend, release profile)",
        },
    }


# ---------------------------------------------------------------------------------------------
# Builds


def build(vocabulary: str, *, skip: bool) -> dict[str, Any]:
    """Build one vocabulary's index with the CLI and return its measurements and info."""
    mapping = MAPPINGS / f"{vocabulary}.toml"
    pointer = INDEXES / f"{vocabulary}.smo"
    measured: dict[str, Any] = {}
    if not skip:
        INDEXES.mkdir(parents=True, exist_ok=True)
        LOGS.mkdir(parents=True, exist_ok=True)
        command = [
            str(CLI),
            "build",
            "--mapping",
            str(mapping),
            "--output",
            str(pointer),
            "--source-name",
            SOURCE_NAME,
        ]
        print(f"build {vocabulary}", file=sys.stderr)
        if sys.platform == "win32":
            out = LOGS / f"{vocabulary}-build.json"
            log = LOGS / f"{vocabulary}-build.log"
            measure = [sys.executable, str(MEASURE), "--label", vocabulary]
            measure += ["--out", str(out), "--stdout", str(log), "--", *command]
            subprocess.run(measure, check=True, capture_output=True)
            measured = json.loads(out.read_text("utf-8"))
        else:
            started = time.perf_counter()
            subprocess.run(command, check=True, capture_output=True)
            measured = {"seconds": round(time.perf_counter() - started, 1)}
    if not pointer.is_file():
        raise SystemExit(f"{pointer} is missing: build it (run without --skip-build)")
    info: dict[str, Any] = json.loads(_run([str(CLI), "info", str(pointer)]))
    info.pop("data_file", None)  # a local path; not needed in the results
    return {"measured": measured, "info": info}


# ---------------------------------------------------------------------------------------------
# Matching


@dataclass
class Cell:
    """One (vocabulary, text, threshold) timing."""

    vocabulary: str
    text: str
    threshold: float
    documents: int
    timed_documents: int = 0
    seconds: float = 0.0
    docs_per_second: float = 0.0
    mb_per_second: float = 0.0
    p50_ms: float = 0.0
    p99_ms: float = 0.0
    stopped_by_budget: bool = False
    warm_documents: int = 0
    tally: Tally = field(default_factory=Tally)


@dataclass(frozen=True)
class Settings:
    """What every timing loop shares."""

    exclude: frozenset[str]
    budget: float  # seconds per timing loop
    top_terms: int = 0  # print this many top MedMentions terms (terminal only)


class Matches(Protocol):
    def match(self, text: str) -> Sequence[Sequence[HasTerm]]: ...


def _loop(
    matcher: Matches,
    documents: Sequence[str],
    *,
    budget: float,
    label: str,
    on_result: Any = None,
) -> tuple[list[float], bool]:
    """Match documents in order until done or out of time; return per-document seconds."""
    times: list[float] = []
    started = last_report = time.perf_counter()
    for i, text in enumerate(documents):
        before = time.perf_counter()
        groups = matcher.match(text)
        after = time.perf_counter()
        times.append(after - before)
        if on_result is not None:
            on_result(groups)
        if after - last_report >= PROGRESS_SECONDS:
            print(
                f"  {label}: {i + 1}/{len(documents)} in {after - started:.0f} s", file=sys.stderr
            )
            last_report = after
        if after - started >= budget and i + 1 < len(documents):
            print(f"  {label}: stopped by the time limit at {i + 1}", file=sys.stderr)
            return times, True
    return times, False


def time_cell(
    matcher: Matches,
    texts: TextSet,
    cell: Cell,
    settings: Settings,
    top_terms: Counter[str] | None,
) -> None:
    """One untimed pass, then a timed pass that also tallies the matches into cell."""
    label = f"{cell.vocabulary} {cell.text} t={cell.threshold}"
    budget = settings.budget
    warm, _ = _loop(matcher, texts.documents, budget=budget, label=f"{label} (warm-up)")
    cell.warm_documents = len(warm)

    def record(groups: Sequence[Sequence[HasTerm]]) -> None:
        cell.tally.add(groups, settings.exclude)
        if top_terms is not None:
            top_terms.update(entry.term for group in groups for entry in group)

    times, stopped = _loop(matcher, texts.documents, budget=budget, label=label, on_result=record)
    done = texts.documents[: len(times)]
    total = sum(times)
    ordered = sorted(times)
    cell.timed_documents = len(times)
    cell.seconds = total
    cell.docs_per_second = len(times) / total if total else math.nan
    cell.mb_per_second = sum(len(d.encode("utf-8")) for d in done) / 1e6 / total
    cell.p50_ms = percentile(ordered, 0.5) * 1000
    cell.p99_ms = percentile(ordered, 0.99) * 1000
    cell.stopped_by_budget = stopped


def match_vocabulary(
    vocabulary: str,
    text_sets: Iterable[TextSet],
    thresholds: Sequence[float],
    settings: Settings,
) -> tuple[float, list[Cell]]:
    """Open one index (trusted) and time every text and threshold. Returns open ms and cells."""
    pointer = INDEXES / f"{vocabulary}.smo"
    started = time.perf_counter()
    places = Vocabulary.open(pointer)
    open_ms = (time.perf_counter() - started) * 1000
    cells: list[Cell] = []
    for texts in text_sets:
        for threshold in thresholds:
            extractor = Extractor([Source(places, threshold=threshold)])
            cell = Cell(vocabulary, texts.name, threshold, len(texts.documents))
            top = settings.top_terms if texts.name == "medmentions" else 0
            counter: Counter[str] | None = Counter() if top else None
            time_cell(extractor, texts, cell, settings, counter)
            cells.append(cell)
            if counter is not None:
                # Terminal only, to review exclude.txt. Never written to results or logs.
                print(f"\nmost frequent terms, {vocabulary}, MedMentions, t={threshold}:")
                for term, n in counter.most_common(top):
                    marker = " (excluded)" if term in settings.exclude else ""
                    print(f"  {n:6d}  {term}{marker}")
    return open_ms, cells


# ---------------------------------------------------------------------------------------------
# Report


def _mib(n: float) -> str:
    return f"{n / 2**20:,.1f}"


def _number(n: int | None) -> str:
    return "" if n is None else f"{n:,}"


@dataclass
class Results:
    """Everything a run measured, for the report."""

    env: dict[str, Any]
    geonames: dict[str, Any]  # the fetch manifest's file entries
    synthetic_manifest: str  # SHA-256 of the synthetic text's manifest.json
    text_sets: list[TextSet]
    builds: dict[str, dict[str, Any]] = field(default_factory=dict[str, dict[str, Any]])
    counts: dict[str, KeptCount] = field(default_factory=dict[str, KeptCount])
    opens: dict[str, float] = field(default_factory=dict[str, float])
    cells: list[Cell] = field(default_factory=list[Cell])


def report(results: Results, settings: Settings) -> str:
    """The results as Markdown."""
    env, geonames = results.env, results.geonames
    builds, counts, text_sets = results.builds, results.counts, results.text_sets
    lines = [
        f"# GeoNames benchmark, {env['date']}",
        "",
        "Produced by `tools/geonames/bench.py`. Aggregate numbers only.",
        "",
        (
            "A raw extraction pass, to measure speed and show the output. No place names are "
            "disambiguated: a match only means that the text contains a GeoNames name or, at "
            "0.8, something like one. Many matches aren't places, above all in MedMentions; "
            "this is intentional. See tools/geonames/README.md."
        ),
        "",
        f"- **Machine:** {env['cpu']}, {env['ram_gib']} GiB RAM, {env['os']}",
        f"- **Commit:** `{env['commit']}`"
        + (" with uncommitted changes to library code" if env["code_changes"] else "")
        + f"; {env['rustc']}",
        f"- **CLI:** `{env['cli']['build']}` ({env['cli']['version']})",
        f"- **Python extension:** speed_metal_oxide {env['extension']['version']}, "
        f"{env['extension']['build']}; Python {env['python']}",
        "- **GeoNames:** downloaded (UTC) "
        + ", ".join(
            f"`{name}` {entry['downloaded']} (SHA-256 `{entry['sha256'][:12]}…`)"
            for name, entry in sorted(geonames.items())
            if name.endswith(".txt") and name not in {"readme.txt", "featureCodes_en.txt"}
        ),
        f"- **Synthetic text manifest:** SHA-256 `{results.synthetic_manifest}`",
        f"- **Exclude list:** {len(settings.exclude)} names",
        "",
        "## Builds (R7.2)",
        "",
        "`build --mapping mappings/<vocabulary>.toml --source-name geonames`, release CLI. Wall "
        "time and peak memory from `tools/retrieval-eval/measure_command.py` (peak private is "
        "committed memory). The count check counts, in Python, the rows the mapping keeps.",
        "",
        "| Vocabulary | Rows | Pass keep_if | Count check: concepts | Index: concepts | Terms "
        "| Build s | Peak working set MiB | Peak private MiB | Data file MiB |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for vocabulary, result in builds.items():
        info, measured = result["info"], result["measured"]
        count = counts.get(vocabulary)
        lines.append(
            f"| {vocabulary} | {f'{count.rows:,}' if count else ''} "
            f"| {f'{count.passed_filter:,}' if count else ''} "
            f"| {f'{count.concepts:,}' if count else ''} | {info['concept_count']:,} "
            f"| {info['term_count']:,} | {measured.get('seconds', '')} "
            f"| {_number(measured.get('peak_working_set_mib'))} "
            f"| {_number(measured.get('peak_private_mib'))} | {_mib(info['file_size'])} |"
        )
    lines += [
        "",
        "## Texts",
        "",
        "| Text | Documents | Characters | MB (UTF-8, 10^6 bytes) |",
        "|---|---:|---:|---:|",
    ]
    for texts in text_sets:
        lines.append(
            f"| {texts.description} | {len(texts.documents):,} | {texts.characters:,} "
            f"| {texts.utf8_bytes / 1e6:.2f} |"
        )
    lines += [
        "",
        "## Matching (R5.4, R7.3)",
        "",
        "Python `Extractor` with one `Source` over the index opened trusted (`Vocabulary.open`), "
        "Jaccard, other options default (window 5, best match). One thread, one call per "
        "document, after one untimed pass over the same documents (warm cache). p50 and p99 "
        f"are per document. Each loop stops after {settings.budget:.0f} s; a stopped loop is "
        "marked. "
        "Groups and entries are counted again after dropping entries whose `term` is in "
        "`exclude.txt` (a group with no entries left is dropped).",
        "",
        "Open (trusted, first open in the process, warm page cache): "
        + ", ".join(f"{v} {ms:.1f} ms" for v, ms in results.opens.items())
        + ".",
    ]
    for texts in text_sets:
        lines += [
            "",
            f"### {texts.description}",
            "",
            "| Vocabulary | Threshold | Documents | s | Docs/s | MB/s | p50 ms | p99 ms "
            "| Groups | Entries | Largest group | Groups after exclude | Entries after exclude |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for cell in results.cells:
            if cell.text != texts.name:
                continue
            documents = f"{cell.timed_documents:,}" + (
                f" of {cell.documents:,} (time limit)" if cell.stopped_by_budget else ""
            )
            t = cell.tally
            lines.append(
                f"| {cell.vocabulary} | {cell.threshold} | {documents} | {cell.seconds:.2f} "
                f"| {cell.docs_per_second:,.0f} | {cell.mb_per_second:.2f} | {cell.p50_ms:.2f} "
                f"| {cell.p99_ms:.2f} | {t.groups:,} | {t.entries:,} | {t.largest_group} "
                f"| {t.groups_after_exclude:,} | {t.entries_after_exclude:,} |"
            )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--vocabularies", default=",".join(VOCABULARIES))
    parser.add_argument("--texts", default=",".join(TEXTS))
    parser.add_argument("--thresholds", default=",".join(str(t) for t in THRESHOLDS))
    parser.add_argument("--budget", type=float, default=600.0, help="seconds per timing loop")
    parser.add_argument("--skip-build", action="store_true", help="reuse the built indexes")
    parser.add_argument("--skip-count", action="store_true", help="skip the count check")
    parser.add_argument("--no-cargo", action="store_true", help="don't rebuild the CLI")
    parser.add_argument("--medmentions", type=Path, default=MEDMENTIONS)
    parser.add_argument("--synthetic", type=Path, default=SYNTHETIC)
    parser.add_argument("--exclude", type=Path, default=EXCLUDE)
    parser.add_argument("--out", type=Path, default=HERE / "results" / "benchmark.md")
    parser.add_argument(
        "--top-terms",
        type=int,
        default=0,
        help="print the N most frequent MedMentions terms to the terminal (not saved)",
    )
    args = parser.parse_args()
    vocabularies = [v for v in args.vocabularies.split(",") if v]
    wanted = [t for t in args.texts.split(",") if t]
    thresholds = [float(t) for t in args.thresholds.split(",") if t]
    if unknown := set(wanted) - set(TEXTS):
        parser.error(f"unknown texts: {sorted(unknown)}")

    if problems := check(DATA, load_manifest(DATA)):
        raise SystemExit("data check failed (run fetch.py): " + "; ".join(problems))
    if args.top_terms and isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # place names in any script, even when redirected
    settings = Settings(read_exclude(args.exclude), args.budget, args.top_terms)
    synthetic, synthetic_manifest = load_synthetic(args.synthetic)
    loaders = {
        "geovirus": lambda: load_geovirus(DATA),
        "synthetic": lambda: synthetic,
        "medmentions": lambda: load_medmentions(args.medmentions, MEDMENTIONS_DOCS),
    }
    text_sets = [loaders[name]() for name in TEXTS if name in wanted]
    env = environment(cargo=not args.no_cargo)
    results = Results(env, load_manifest(DATA)["files"], synthetic_manifest, text_sets)

    for vocabulary in vocabularies:
        results.builds[vocabulary] = build(vocabulary, skip=args.skip_build)
    if not args.skip_count:
        for vocabulary in vocabularies:
            print(f"count check {vocabulary}", file=sys.stderr)
            count = count_kept(MAPPINGS / f"{vocabulary}.toml")
            results.counts[vocabulary] = count
            index_concepts = results.builds[vocabulary]["info"]["concept_count"]
            if count.concepts != index_concepts:
                print(
                    f"  {vocabulary}: count check {count.concepts:,}, index {index_concepts:,}",
                    file=sys.stderr,
                )

    for vocabulary in vocabularies:
        open_ms, cells = match_vocabulary(vocabulary, text_sets, thresholds, settings)
        results.opens[vocabulary] = open_ms
        results.cells += cells

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report(results, settings), encoding="utf-8", newline="\n")
    raw = {
        "environment": env,
        "builds": results.builds,
        "counts": {v: asdict(c) for v, c in results.counts.items()},
        "texts": {
            t.name: {
                "documents": len(t.documents),
                "characters": t.characters,
                "bytes": t.utf8_bytes,
            }
            for t in text_sets
        },
        "open_ms": results.opens,
        "cells": [asdict(c) for c in results.cells],
    }
    args.out.with_suffix(".json").write_text(
        json.dumps(raw, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {args.out} and {args.out.with_suffix('.json')}", file=sys.stderr)


if __name__ == "__main__":
    main()
