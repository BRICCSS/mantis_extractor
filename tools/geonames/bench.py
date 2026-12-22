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

--repeats N times every cell N times: one untimed pass of every cell first, then N rounds that
each time every cell once, in an order shuffled with --seed, and reports the median and range.
The script doesn't pin itself; start it pinned (on Windows, `cmd /c start "" /b /wait /affinity
4 ...`) and it records the affinity it was given. --previous compares the run with an earlier
benchmark.json.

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
import random
import statistics
import subprocess
import sys
import time
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field, replace
from itertools import pairwise
from pathlib import Path
from typing import Any, Protocol

from fetch import GEOVIRUS, check, load_manifest, matches

import mantis_extractor
from mantis_extractor import Extractor, Source, Vocabulary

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
    / ("mantis-extractor.exe" if sys.platform == "win32" else "mantis-extractor")
)
VOCABULARIES = ("cities15000", "cities500", "allCountries", "allCountries-PA")
TEXTS = ("geovirus", "synthetic", "medmentions")
THRESHOLDS = (1.0, 0.8)
MEDMENTIONS_DOCS = 1000
SOURCE_NAME = "geonames"
PROGRESS_SECONDS = 10.0
DASH = "\u2013"  # en dash, for ranges in the report
MIN_TREND = 2  # vocabularies needed to say whether docs/s falls with the term count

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


def cpus_from_mask(mask: int) -> list[int]:
    """The logical CPUs an affinity mask allows, in order."""
    return [cpu for cpu in range(mask.bit_length()) if mask >> cpu & 1]


def mask_from_cpus(cpus: Iterable[int]) -> int:
    """The affinity mask that allows exactly these logical CPUs."""
    mask = 0
    for cpu in cpus:
        mask |= 1 << cpu
    return mask


def affinity() -> dict[str, Any]:
    """This process's CPU affinity: mask, logical CPUs, and whether it is narrower than the
    system's. Recorded only; the script never sets it."""
    if sys.platform == "win32":
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        process, system = ctypes.c_size_t(), ctypes.c_size_t()
        handle = ctypes.c_void_p(kernel32.GetCurrentProcess())
        if not kernel32.GetProcessAffinityMask(handle, ctypes.byref(process), ctypes.byref(system)):
            raise OSError("GetProcessAffinityMask failed")
        mask, every = process.value, system.value
    elif hasattr(os, "sched_getaffinity"):
        mask = mask_from_cpus(os.sched_getaffinity(0))
        every = mask_from_cpus(range(os.cpu_count() or 1))
    else:  # no affinity API (macOS): report every CPU, not pinned
        mask = every = mask_from_cpus(range(os.cpu_count() or 1))
    return {"mask": hex(mask), "cpus": cpus_from_mask(mask), "pinned": mask != every}


def describe_cpus(cpus: Sequence[int]) -> str:
    """Logical CPUs as short ranges, such as "0-3, 8"."""
    parts: list[str] = []
    start = previous = None
    for cpu in [*cpus, None]:
        if previous is not None and cpu == previous + 1:
            previous = cpu
            continue
        if start is not None and previous is not None:
            parts.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = cpu
    return ", ".join(parts)


# The code a run's numbers depend on, outside the library: its commit is in `commit`, and these
# paths are checked for uncommitted changes.
TOOL_PATHS = [
    "tools/geonames/bench.py",
    "tools/geonames/fetch.py",
    "tools/geonames/mappings",
    "tools/geonames/exclude.txt",
    "tools/medmentions/pubtator.py",
    "tools/retrieval-eval/measure_command.py",
]


def environment(*, cargo: bool) -> dict[str, Any]:
    """Machine, commit and how the CLI and the Python extension were built."""
    build_cli = ["cargo", "build", "--release", "-p", "mantis-extractor-cli"]
    if cargo:
        print("building the CLI: " + " ".join(build_cli), file=sys.stderr)
        subprocess.run(build_cli, check=True, cwd=REPO)
    if not CLI.is_file():
        raise SystemExit(f"{CLI} is missing: run {' '.join(build_cli)}")
    code_paths = ["crates", "python", "Cargo.toml", "Cargo.lock", "pyproject.toml"]
    changes = _run(["git", "status", "--porcelain", "--", *code_paths], cwd=REPO)
    tool_changes = _run(["git", "status", "--porcelain", "--", *TOOL_PATHS], cwd=REPO)
    return {
        "date": datetime.date.today().isoformat(),
        "cpu": _cpu_name(),
        "ram_gib": round(_ram_gib(), 1),
        "os": platform.platform(),
        "affinity": affinity(),
        "tool": {
            "file": "tools/geonames/bench.py",
            "sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "uncommitted_changes": bool(tool_changes),
        },
        "commit": _run(["git", "rev-parse", "HEAD"], cwd=REPO),
        "code_changes": bool(changes),
        "rustc": _run(["rustc", "--version"]),
        "cli": {"build": " ".join(build_cli), "version": _run([str(CLI), "--version"])},
        "python": platform.python_version(),
        "extension": {
            "version": mantis_extractor.__version__,
            "file": Path(str(mantis_extractor._core.__file__)).name,
            "build": "uv sync (maturin PEP 517 backend, release profile)",
        },
    }


# ---------------------------------------------------------------------------------------------
# Builds


def build(vocabulary: str, *, skip: bool) -> dict[str, Any]:
    """Build one vocabulary's index with the CLI and return its measurements and info."""
    mapping = MAPPINGS / f"{vocabulary}.toml"
    pointer = INDEXES / f"{vocabulary}.mantis"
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
class Pass:
    """One timed pass over a cell's documents."""

    round: int  # counts from 1
    position: int  # the cell's place in that round's order, from 0
    seconds: float
    docs_per_second: float
    mb_per_second: float
    p50_ms: float
    p99_ms: float
    timed_documents: int
    stopped_by_budget: bool
    tally_equal: bool  # its matches equal the first pass's, over the documents every pass finished


@dataclass
class Cell:
    """One (vocabulary, text, threshold) timing. With several passes, seconds, docs_per_second
    and mb_per_second are medians over them, p50_ms and p99_ms are over every timed document of
    every pass, timed_documents is the smallest count, and tally is the first pass's.

    Every one of these figures covers the same documents: the first timed_documents, which
    every pass finished. They differ from a pass's own figures only when the time limit stopped
    passes at different documents; each entry in passes keeps what that pass timed."""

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
    repeats: int = 1
    docs_per_second_min: float = 0.0
    docs_per_second_max: float = 0.0
    passes: list[Pass] = field(default_factory=list[Pass])

    @property
    def key(self) -> tuple[str, str, float]:
        return self.vocabulary, self.text, self.threshold

    @property
    def same_matches_every_pass(self) -> bool:
        return all(p.tally_equal for p in self.passes)

    @property
    def passes_stopped_apart(self) -> bool:
        """Whether the time limit stopped this cell's passes at different documents."""
        return len({p.timed_documents for p in self.passes}) > 1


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


@dataclass
class Job:
    """A cell with what times it: its matcher and its documents."""

    cell: Cell
    matcher: Matches
    texts: TextSet
    top_terms: Counter[str] | None = None  # MedMentions terms, counted in round 1 (terminal only)


@dataclass(frozen=True)
class TimedRun:
    """What one timed pass recorded, before it is summarized."""

    round: int
    position: int
    times: list[float]  # seconds per document, in document order
    stopped: bool
    tally: Tally
    # The running tally after each document (tallies[i] covers documents 0..i), so passes the
    # time limit stopped at different points can be compared over the documents all finished.
    # May be left empty when every pass finishes the same documents.
    tallies: list[Tally] = field(default_factory=list[Tally])

    def tally_over(self, documents: int) -> Tally:
        """The tally over the first `documents` documents (at most len(times))."""
        if documents == len(self.times):
            return self.tally
        if not 0 <= documents < len(self.times) or len(self.tallies) != len(self.times):
            raise ValueError("no running tally for that many documents")
        return replace(self.tallies[documents - 1]) if documents else Tally()


def round_orders(count: int, repeats: int, seed: int) -> list[list[int]]:
    """The order of the cells (indices) in each round of timed passes. One round keeps the
    cells' own order. With more, round r (counting from 1) is shuffled with
    random.Random(seed + r), so drift over the run doesn't line up with any cell property."""
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    if repeats == 1:
        return [list(range(count))]
    orders: list[list[int]] = []
    for r in range(1, repeats + 1):
        order = list(range(count))
        random.Random(seed + r).shuffle(order)
        orders.append(order)
    return orders


def _label(cell: Cell) -> str:
    return f"{cell.vocabulary} {cell.text} t={cell.threshold}"


def _warm_up(job: Job, settings: Settings) -> None:
    label = f"{_label(job.cell)} (warm-up)"
    warm, _ = _loop(job.matcher, job.texts.documents, budget=settings.budget, label=label)
    job.cell.warm_documents = len(warm)


def _timed_pass(job: Job, settings: Settings, round_: int, position: int) -> TimedRun:
    tally = Tally()
    tallies: list[Tally] = []
    counter = job.top_terms if round_ == 1 else None

    def record(groups: Sequence[Sequence[HasTerm]]) -> None:
        # Called after each document's timed interval, so tallying isn't timed.
        tally.add(groups, settings.exclude)
        tallies.append(replace(tally))
        if counter is not None:
            counter.update(entry.term for group in groups for entry in group)

    label = _label(job.cell) if round_ == 1 else f"{_label(job.cell)} (round {round_})"
    times, stopped = _loop(
        job.matcher, job.texts.documents, budget=settings.budget, label=label, on_result=record
    )
    return TimedRun(round_, position, times, stopped, tally, tallies)


def summarize(cell: Cell, runs: Sequence[TimedRun], documents: Sequence[str]) -> None:
    """Fill a cell's figures from its timed passes (see Cell). The cell's figures and the
    comparison of matches cover the documents every pass finished, so that a pass the time
    limit stopped later than another isn't reported as one with other matches."""
    if not runs:
        raise ValueError("a cell needs at least one timed pass")
    ordered_runs = sorted(runs, key=lambda run: run.round)
    common = min(len(run.times) for run in ordered_runs)
    first_tally = ordered_runs[0].tally_over(common)
    common_bytes = sum(len(d.encode("utf-8")) for d in documents[:common])
    passes: list[Pass] = []
    seconds: list[float] = []
    rates: list[float] = []
    mb_rates: list[float] = []
    pooled: list[float] = []
    for run in ordered_runs:
        total = sum(run.times)
        done_bytes = sum(len(d.encode("utf-8")) for d in documents[: len(run.times)])
        ordered = sorted(run.times)
        passes.append(
            Pass(
                round=run.round,
                position=run.position,
                seconds=total,
                docs_per_second=len(run.times) / total if total else math.nan,
                mb_per_second=done_bytes / 1e6 / total if total else math.nan,
                p50_ms=percentile(ordered, 0.5) * 1000,
                p99_ms=percentile(ordered, 0.99) * 1000,
                timed_documents=len(run.times),
                stopped_by_budget=run.stopped,
                tally_equal=run.tally_over(common) == first_tally,
            )
        )
        shared = run.times[:common]
        shared_total = sum(shared)
        seconds.append(shared_total)
        rates.append(common / shared_total if shared_total else math.nan)
        mb_rates.append(common_bytes / 1e6 / shared_total if shared_total else math.nan)
        pooled += shared
    pooled.sort()
    cell.passes = passes
    cell.repeats = len(passes)
    cell.seconds = statistics.median(seconds)
    cell.docs_per_second = statistics.median(rates)
    cell.mb_per_second = statistics.median(mb_rates)
    cell.docs_per_second_min = min(rates)
    cell.docs_per_second_max = max(rates)
    cell.p50_ms = percentile(pooled, 0.5) * 1000
    cell.p99_ms = percentile(pooled, 0.99) * 1000
    cell.timed_documents = common
    cell.stopped_by_budget = any(p.stopped_by_budget for p in passes)
    cell.tally = first_tally


def time_jobs(jobs: Sequence[Job], settings: Settings, repeats: int, seed: int) -> list[list[int]]:
    """Time every job and summarize its cell. Returns each round's order (indices into jobs).

    With one repeat, each job gets an untimed pass and then its timed pass, job by job, as the
    script always did. With more, every job's untimed pass comes first, then the rounds."""
    orders = round_orders(len(jobs), repeats, seed)
    runs: list[list[TimedRun]] = [[] for _ in jobs]
    if repeats == 1:
        for position, i in enumerate(orders[0]):
            _warm_up(jobs[i], settings)
            runs[i].append(_timed_pass(jobs[i], settings, 1, position))
    else:
        for job in jobs:
            _warm_up(job, settings)
        for r, order in enumerate(orders, start=1):
            print(f"round {r} of {repeats}", file=sys.stderr)
            for position, i in enumerate(order):
                runs[i].append(_timed_pass(jobs[i], settings, r, position))
    for job, job_runs in zip(jobs, runs, strict=True):
        summarize(job.cell, job_runs, job.texts.documents)
    return orders


def open_vocabulary(vocabulary: str) -> tuple[float, Vocabulary]:
    """Open one index (trusted); return the time it took in ms, and the vocabulary."""
    pointer = INDEXES / f"{vocabulary}.mantis"
    started = time.perf_counter()
    places = Vocabulary.open(pointer)
    return (time.perf_counter() - started) * 1000, places


def make_jobs(
    vocabulary: str,
    places: Vocabulary,
    text_sets: Iterable[TextSet],
    thresholds: Sequence[float],
    settings: Settings,
) -> list[Job]:
    """One job per text and threshold, in that order, each with its own one-source Extractor."""
    jobs: list[Job] = []
    for texts in text_sets:
        for threshold in thresholds:
            top = settings.top_terms if texts.name == "medmentions" else 0
            jobs.append(
                Job(
                    Cell(vocabulary, texts.name, threshold, len(texts.documents)),
                    Extractor([Source(places, threshold=threshold)]),
                    texts,
                    Counter() if top else None,
                )
            )
    return jobs


def print_top_terms(jobs: Iterable[Job], settings: Settings) -> None:
    """Terminal only, to review exclude.txt. Never written to results or logs."""
    for job in jobs:
        if job.top_terms is None:
            continue
        cell = job.cell
        print(f"\nmost frequent terms, {cell.vocabulary}, MedMentions, t={cell.threshold}:")
        for term, n in job.top_terms.most_common(settings.top_terms):
            marker = " (excluded)" if term in settings.exclude else ""
            print(f"  {n:6d}  {term}{marker}")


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
    repeats: int = 1
    seed: int = 0
    rounds: list[list[tuple[str, str, float]]] = field(
        default_factory=list[list[tuple[str, str, float]]]
    )
    previous: dict[str, Any] | None = None  # an earlier benchmark.json, to compare with

    @property
    def tally_mismatches(self) -> list[tuple[str, str, float]]:
        """Cells where some pass's matches differ from the first pass's."""
        return [cell.key for cell in self.cells if not cell.same_matches_every_pass]


def _affinity_line(env: dict[str, Any]) -> str:
    found = env.get("affinity")
    if not found:
        return "- **Affinity:** not recorded"
    cpus = describe_cpus(found["cpus"])
    if not found["pinned"]:
        return f"- **Affinity:** not pinned (logical CPUs {cpus}, mask {found['mask']})"
    label = "CPU" if len(found["cpus"]) == 1 else "CPUs"
    return f"- **Affinity:** logical {label} {cpus} (mask {found['mask']})"


def _same_matches(now: Tally, before: dict[str, Any]) -> str:
    """'yes', or which counts differ, previous run first."""
    diffs = [
        f"{name.replace('_', ' ')} {before.get(name)} → {value}"
        for name, value in asdict(now).items()
        if before.get(name) != value
    ]
    return "yes" if not diffs else "no: " + ", ".join(diffs)


def falls_steadily(rates: Sequence[tuple[str, float]]) -> str:
    """Whether docs/s falls at each step, for vocabularies listed by increasing term count."""
    breaks = [
        f"{larger} ({rate_larger:,.0f}) is not slower than {smaller} ({rate_smaller:,.0f})"
        for (smaller, rate_smaller), (larger, rate_larger) in pairwise(rates)
        if rate_larger >= rate_smaller
    ]
    if not breaks:
        return "falls steadily as the term count grows"
    return "doesn't fall steadily: " + "; ".join(breaks)


def comparison(results: Results, previous: dict[str, Any]) -> list[str]:
    """Markdown lines comparing this run's medians and matches with an earlier run's JSON."""
    before_env: dict[str, Any] = previous.get("environment", {})
    before_cells: dict[tuple[str, str, float], dict[str, Any]] = {
        (c["vocabulary"], c["text"], float(c["threshold"])): c for c in previous.get("cells", [])
    }
    terms = {v: int(b["info"]["term_count"]) for v, b in results.builds.items()}
    order = sorted(terms, key=lambda v: terms[v])
    thresholds = list(dict.fromkeys(cell.threshold for cell in results.cells))
    before_repeats = int(previous.get("repeats", 1))
    affinity_before = before_env.get("affinity")
    lines = [
        "",
        "## Compared with the previous run",
        "",
        f"Previous run: commit `{str(before_env.get('commit', 'unknown'))[:7]}`, "
        f"{before_env.get('date', 'date unknown')}, {before_env.get('cpu', 'CPU unknown')}, "
        + (
            "affinity not recorded"
            if not affinity_before
            else ("pinned" if affinity_before["pinned"] else "not pinned")
        )
        + f", {before_repeats} timed pass{'es' if before_repeats != 1 else ''} per cell. "
        "Ratio is this run's median docs/s over the previous run's. Same matches compares "
        "groups, entries, the largest group and both after-exclude counts. Vocabularies are "
        "listed by term count; under each table, one line per threshold says whether docs/s "
        "falls as the term count grows.",
    ]
    for texts in results.text_sets:
        cells = {(c.vocabulary, c.threshold): c for c in results.cells if c.text == texts.name}
        lines += [
            "",
            f"### {texts.description}",
            "",
            "| Vocabulary | Threshold | Previous docs/s | Docs/s | Range | Ratio | Same matches |",
            "|---|---:|---:|---:|---:|---:|---|",
        ]
        for threshold in thresholds:
            for vocabulary in order:
                cell = cells.get((vocabulary, threshold))
                old = before_cells.get((vocabulary, texts.name, threshold))
                if cell is None or old is None:
                    continue
                ratio = cell.docs_per_second / float(old["docs_per_second"])
                lines.append(
                    f"| {vocabulary} | {threshold} | {float(old['docs_per_second']):,.0f} "
                    f"| {cell.docs_per_second:,.0f} | {cell.docs_per_second_min:,.0f}{DASH}"
                    f"{cell.docs_per_second_max:,.0f} | {ratio:.2f} "
                    f"| {_same_matches(cell.tally, old.get('tally', {}))} |"
                )
        lines.append("")
        for threshold in thresholds:
            now = [
                (v, cells[(v, threshold)].docs_per_second) for v in order if (v, threshold) in cells
            ]
            if len(now) < MIN_TREND:
                continue
            before = [
                (v, float(before_cells[(v, texts.name, threshold)]["docs_per_second"]))
                for v in order
                if (v, texts.name, threshold) in before_cells
            ]
            line = f"- At {threshold}: this run {falls_steadily(now)}"
            if len(before) >= MIN_TREND:
                line += f"; the previous run {falls_steadily(before)}"
            lines.append(line + ".")
    return lines


def report(results: Results, settings: Settings) -> str:
    """The results as Markdown."""
    env, geonames = results.env, results.geonames
    builds, counts, text_sets = results.builds, results.counts, results.text_sets
    repeats = results.repeats
    tool = env.get("tool")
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
        _affinity_line(env),
        f"- **Commit:** `{env['commit']}`"
        + (" with uncommitted changes to library code" if env["code_changes"] else "")
        + f"; {env['rustc']}",
        *(
            [
                f"- **Tool:** `{tool['file']}` SHA-256 `{tool['sha256'][:16]}…`"
                + (
                    ", with uncommitted changes to the benchmark's tools"
                    if tool["uncommitted_changes"]
                    else ""
                )
            ]
            if tool
            else []
        ),
        *(
            [
                f"- **Repeats:** {repeats} timed passes per cell, in {repeats} rounds shuffled "
                f"with seed {results.seed}"
            ]
            if repeats > 1
            else []
        ),
        f"- **CLI:** `{env['cli']['build']}` ({env['cli']['version']})",
        f"- **Python extension:** mantis_extractor {env['extension']['version']}, "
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
    ]
    if repeats > 1:
        mismatches = results.tally_mismatches
        lines += [
            "",
            f"Each cell is timed {repeats} times. Every cell's untimed pass comes first; then "
            f"{repeats} rounds each time every cell once, in an order shuffled with seed "
            f"{results.seed} (`rounds` in the JSON). `s`, `Docs/s` and `MB/s` are medians of "
            f"the {repeats} passes and `Range` is the lowest and highest docs/s; p50 and p99 "
            "are over every timed document of every pass. "
            + (
                "Every pass of every cell gave the same matches."
                if not mismatches
                else "**Passes with different matches:** "
                + ", ".join(f"{v} {t} {thr}" for v, t, thr in mismatches)
                + " (the counts shown are the first pass's)."
            ),
        ]
        if apart := [c for c in results.cells if c.passes_stopped_apart]:
            lines[-1] += (
                " The time limit stopped the passes of "
                + ", ".join(f"{c.vocabulary} {c.text} {c.threshold}" for c in apart)
                + " at different documents: their figures and the comparison of matches cover "
                "the documents every pass finished (`Documents`), and each pass in the JSON "
                "keeps what it timed."
            )
    lines += [
        "",
        "Open (trusted, first open in the process, warm page cache): "
        + ", ".join(f"{v} {ms:.1f} ms" for v, ms in results.opens.items())
        + ".",
    ]
    range_head, range_rule = ("| Range ", "---:|") if repeats > 1 else ("", "")
    for texts in text_sets:
        lines += [
            "",
            f"### {texts.description}",
            "",
            f"| Vocabulary | Threshold | Documents | s | Docs/s {range_head}| MB/s | p50 ms "
            "| p99 ms | Groups | Entries | Largest group | Groups after exclude "
            "| Entries after exclude |",
            f"|---|---:|---:|---:|---:|{range_rule}---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for cell in results.cells:
            if cell.text != texts.name:
                continue
            documents = f"{cell.timed_documents:,}" + (
                f" of {cell.documents:,} (time limit)" if cell.stopped_by_budget else ""
            )
            spread = (
                f"| {cell.docs_per_second_min:,.0f}{DASH}{cell.docs_per_second_max:,.0f} "
                if repeats > 1
                else ""
            )
            t = cell.tally
            lines.append(
                f"| {cell.vocabulary} | {cell.threshold} | {documents} | {cell.seconds:.2f} "
                f"| {cell.docs_per_second:,.0f} {spread}| {cell.mb_per_second:.2f} "
                f"| {cell.p50_ms:.2f} | {cell.p99_ms:.2f} | {t.groups:,} | {t.entries:,} "
                f"| {t.largest_group} | {t.groups_after_exclude:,} | {t.entries_after_exclude:,} |"
            )
    if results.previous is not None:
        lines += comparison(results, results.previous)
    return "\n".join(lines) + "\n"


def raw_results(results: Results) -> dict[str, Any]:
    """The results as the JSON object written beside the Markdown."""
    raw: dict[str, Any] = {
        "environment": results.env,
        "builds": results.builds,
        "counts": {v: asdict(c) for v, c in results.counts.items()},
        "texts": {
            t.name: {
                "documents": len(t.documents),
                "characters": t.characters,
                "bytes": t.utf8_bytes,
            }
            for t in results.text_sets
        },
        "open_ms": results.opens,
        "cells": [asdict(c) for c in results.cells],
        "repeats": results.repeats,
        "seed": results.seed,
        "rounds": [[list(key) for key in order] for order in results.rounds],
        "tally_mismatches": [list(key) for key in results.tally_mismatches],
    }
    if results.previous is not None:
        before = results.previous.get("environment", {})
        raw["previous"] = {"commit": before.get("commit"), "date": before.get("date")}
    return raw


def parse_args() -> argparse.Namespace:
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
    parser.add_argument(
        "--repeats",
        type=int,
        default=1,
        help="timed passes per cell; with more than 1, in rounds shuffled with --seed",
    )
    parser.add_argument("--seed", type=int, default=0, help="seed for the round orders")
    parser.add_argument(
        "--previous", type=Path, help="an earlier benchmark.json to compare this run with"
    )
    args = parser.parse_args()
    if unknown := {t for t in args.texts.split(",") if t} - set(TEXTS):
        parser.error(f"unknown texts: {sorted(unknown)}")
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    return args


def build_and_count(
    results: Results, vocabularies: Sequence[str], args: argparse.Namespace
) -> None:
    """Build every index (unless skipped) and run the count check (unless skipped)."""
    for vocabulary in vocabularies:
        results.builds[vocabulary] = build(vocabulary, skip=args.skip_build)
    if args.skip_count:
        return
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


def match_all(
    results: Results,
    vocabularies: Sequence[str],
    thresholds: Sequence[float],
    settings: Settings,
) -> list[Job]:
    """Open every vocabulary and time every cell, with results.repeats passes each."""
    jobs: list[Job] = []
    text_sets = results.text_sets
    if results.repeats == 1:
        # As the script always did: open a vocabulary, time its cells, then the next one.
        for vocabulary in vocabularies:
            open_ms, places = open_vocabulary(vocabulary)
            results.opens[vocabulary] = open_ms
            vocabulary_jobs = make_jobs(vocabulary, places, text_sets, thresholds, settings)
            time_jobs(vocabulary_jobs, settings, 1, results.seed)
            jobs += vocabulary_jobs
        for position, job in enumerate(jobs):  # positions across the whole run, not per index
            job.cell.passes[0] = replace(job.cell.passes[0], position=position)
        results.rounds = [[job.cell.key for job in jobs]]
    else:
        # Every vocabulary opened first (each still the first open in the process), then the
        # untimed passes, then the shuffled rounds.
        for vocabulary in vocabularies:
            open_ms, places = open_vocabulary(vocabulary)
            results.opens[vocabulary] = open_ms
            jobs += make_jobs(vocabulary, places, text_sets, thresholds, settings)
        orders = time_jobs(jobs, settings, results.repeats, results.seed)
        results.rounds = [[jobs[i].cell.key for i in order] for order in orders]
    results.cells = [job.cell for job in jobs]
    return jobs


def write_results(results: Results, settings: Settings, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report(results, settings), encoding="utf-8", newline="\n")
    out.with_suffix(".json").write_text(
        json.dumps(raw_results(results), indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    if mismatches := results.tally_mismatches:
        print(
            "passes with different matches (a bug, since matching is deterministic): "
            + ", ".join(f"{v} {t} {thr}" for v, t, thr in mismatches),
            file=sys.stderr,
        )
    print(f"wrote {out} and {out.with_suffix('.json')}", file=sys.stderr)


def main() -> None:
    args = parse_args()
    vocabularies = [v for v in args.vocabularies.split(",") if v]
    wanted = [t for t in args.texts.split(",") if t]
    thresholds = [float(t) for t in args.thresholds.split(",") if t]
    previous: dict[str, Any] | None = None
    if args.previous is not None:
        previous = json.loads(args.previous.read_text("utf-8"))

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
    results.repeats, results.seed, results.previous = args.repeats, args.seed, previous

    build_and_count(results, vocabularies, args)
    jobs = match_all(results, vocabularies, thresholds, settings)
    print_top_terms(jobs, settings)
    write_results(results, settings, args.out)


if __name__ == "__main__":
    main()
