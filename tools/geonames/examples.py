"""Record what the GeoNames worked examples print on the pinned cities500.txt, and check it (X8).

Run from the repository root in the project's uv environment, after `uv sync` and
`cargo build --release -p mantis-extractor-cli`:

    uv run python tools/geonames/examples.py --write   # run the examples, write results/examples/
    uv run python tools/geonames/examples.py           # rerun them, compare with the saved files

Both examples, docs/examples/geonames and docs/examples/several-sources, run eight times in all:
through `match --config` and through example.py, at two settings each. The example files are
never changed: a run at the second setting uses a copy with one line changed, in a work folder
under target/x8/, and the result files show that change as a diff.

The input is tools/geonames/data/cities500.txt as downloaded on 2026-12-22. Its SHA-256 is pinned
here, and both modes stop if the file is missing or differs: GeoNames changes every day, so another
download can give other places and IDs.

The check reruns every run and compares, exactly, each run's command, change and output, the
sentences, and the example files the runs used. It ignores the provenance (date, commit, builds,
machine). On a difference it prints a unified diff per run and exits with status 1.

The result files hold GeoNames IDs, names and categories (CC BY 4.0), with the attribution line.
Standard library only; example.py runs in the interpreter given by --python.
"""

import argparse
import ctypes
import datetime
import difflib
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "docs/examples"
RESULTS = REPO / "tools/geonames/results/examples"
WORK = REPO / "target/x8"
DATA = REPO / "tools/geonames/data/cities500.txt"
CLI = (
    REPO
    / "target/release"
    / ("mantis-extractor.exe" if sys.platform == "win32" else "mantis-extractor")
)
WRITE_COMMAND = "uv run python tools/geonames/examples.py --write"

# The download of X4 run 8, X4b and X7 (tools/geonames/data/manifest.json).
CITIES500_SHA256 = "36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16"
DOWNLOAD: dict[str, str | int] = {
    "file": "cities500.txt",
    "downloaded": "2026-12-22",
    "size": 41_898_511,
    "sha256": CITIES500_SHA256,
    "zip_sha256": "455541efa7c0eeb829a28f44a4068288f1e4aa67786aaf1091ca798a1f4efd10",
}
ATTRIBUTION = "Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0."

# Synthetic text, written for this task: an exact match (Reykjavik), a name shared by several
# places (Philadelphia), a common word that is also a place name (Nice) and a misspelling that
# matches at 0.9 but not at 1.0 (Thiruvananthapuramm).
GEONAMES_SENTENCES = (
    "Nice weather greeted us in Reykjavik. The next flight went to Philadelphia. "
    "A postcard came from Thiruvananthapuramm."
)
# The several-sources README's sentence, which is also example.py's default.
SEVERAL_SOURCES_SENTENCE = (
    "The Lyon River Lights Festival opens tonight at the Copper Lane Training Center in Lyon."
)

# Example files each example's runs use, relative to docs/examples/. `quoted` files appear in
# full in the result files; the others only by their SHA-256.
EXAMPLE_FILES = {
    "geonames": {
        "files": ["geonames/geonames.toml", "geonames/extractor.toml", "geonames/example.py"],
        "quoted": ["geonames/geonames.toml", "geonames/extractor.toml"],
    },
    "several-sources": {
        "files": [
            "several-sources/extractor.toml",
            "several-sources/example.py",
            "several-sources/local_terms.csv",
            "several-sources/local_terms.toml",
            "geonames/geonames.toml",
        ],
        "quoted": ["several-sources/extractor.toml"],
    },
}

EXPLANATIONS = {
    "geonames": [
        '**An exact match:** "Reykjavik" matches one place, the capital of Iceland. GeoNames '
        'spells its name "Reykjavík"; the text matches the mapping\'s second term, the ASCII '
        'form, so the CLI line has `"preferred":false`.',
        '**A name shared by several places:** "Philadelphia" is the name of five places, in '
        "the United States and South Africa, and all five are in one group.",
        '**A common word that is also a place name:** "Nice", the first word of "Nice '
        'weather", matches the city in France and a place in the United States. A match only '
        "means that the text contains a place name; nothing decides whether it refers to a place "
        '(see the example\'s "What a match means").',
        '**A near match below 1.0:** "Thiruvananthapuramm", misspelled with a doubled last '
        "letter, matches Thiruvananthapuram only at 0.9; the CLI line gives its similarity. It "
        "is the one line the runs at 0.9 add.",
        "The CLI and example.py print the same matches in the same order.",
    ],
    "several-sources": [
        '**Default:** the local list finds "Lyon River Lights Festival" exactly, and "Copper '
        'Lane Training Center" at its threshold of 0.8 although the list spells it "Centre". '
        'GeoNames finds "Lyon" twice, once inside the festival\'s name, and "Center", the '
        "name of six places in the United States. Each source resolves its own overlaps.",
        '**With `cross_source = "source_order"`:** the local list, listed first, wins wherever '
        'two matches overlap, so the "Lyon" and the "Center" inside the local terms are '
        'dropped and only the last "Lyon" stays from GeoNames.',
        "The CLI and example.py print the same matches in the same order.",
    ],
}
NEWER_DOWNLOAD = (
    "GeoNames changes every day. A newer download of `cities500.txt` can give other IDs and other "
    "places, so a reader's output can differ from the output here."
)


# ---------------------------------------------------------------------------------------------
# Runs


@dataclass(frozen=True)
class Change:
    """One line changed in a copy of an example file: `old` replaced by `new`, or `new` added
    as the first line when `old` is None."""

    file: str
    old: str | None
    new: str


@dataclass(frozen=True)
class Run:
    name: str
    example: str  # "geonames" or "several-sources"
    interface: str  # "cli" or "example.py"
    command: tuple[str, ...]
    change: Change | None


CLI_COMMAND = ("mantis-extractor", "match", "--config", "extractor.toml", "--input", "texts")
SEVERAL_EXTRACTOR = (
    "extractor = Extractor([Source(local, threshold=0.8), Source(places, threshold=1.0)])"
)
RUNS = (
    Run("geonames-1.0-cli", "geonames", "cli", CLI_COMMAND, None),
    Run(
        "geonames-0.9-cli",
        "geonames",
        "cli",
        CLI_COMMAND,
        Change("extractor.toml", "threshold = 1.0", "threshold = 0.9"),
    ),
    Run(
        "geonames-1.0-python",
        "geonames",
        "example.py",
        ("python", "example.py", GEONAMES_SENTENCES),
        None,
    ),
    Run(
        "geonames-0.9-python",
        "geonames",
        "example.py",
        ("python", "example.py", GEONAMES_SENTENCES),
        Change(
            "example.py",
            "extractor = Extractor([Source(places, threshold=1.0)])",
            "extractor = Extractor([Source(places, threshold=0.9)])",
        ),
    ),
    Run("several-sources-default-cli", "several-sources", "cli", CLI_COMMAND, None),
    Run(
        "several-sources-source-order-cli",
        "several-sources",
        "cli",
        CLI_COMMAND,
        Change("extractor.toml", None, 'cross_source = "source_order"'),
    ),
    Run(
        "several-sources-default-python",
        "several-sources",
        "example.py",
        ("python", "example.py"),
        None,
    ),
    Run(
        "several-sources-source-order-python",
        "several-sources",
        "example.py",
        ("python", "example.py"),
        Change(
            "example.py",
            SEVERAL_EXTRACTOR,
            SEVERAL_EXTRACTOR[:-1] + ', cross_source="source_order")',
        ),
    ),
)
# The CLI run that each example.py run must agree with (step 3).
PAIRS = {
    "geonames-1.0-python": "geonames-1.0-cli",
    "geonames-0.9-python": "geonames-0.9-cli",
    "several-sources-default-python": "several-sources-default-cli",
    "several-sources-source-order-python": "several-sources-source-order-cli",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def check_data(path: Path, sha256: str = CITIES500_SHA256) -> None:
    """Stop unless `path` is the pinned cities500.txt (or the file with the given hash)."""
    if not path.is_file():
        raise SystemExit(
            f"{path} is missing. These results need cities500.txt as downloaded on "
            f"{DOWNLOAD['downloaded']} (SHA-256 {DOWNLOAD['sha256']}); don't download a new one."
        )
    found = sha256_file(path)
    if found != sha256:
        raise SystemExit(
            f"{path} has SHA-256 {found}, not {sha256}. These results need cities500.txt as "
            f"downloaded on {DOWNLOAD['downloaded']}; a newer download gives other places."
        )


def changed_text(text: str, change: Change) -> str:
    """`text` with the change applied. The line to change must occur exactly once."""
    lines = text.splitlines(keepends=True)
    if change.old is None:
        return change.new + "\n" + text
    found = [i for i, line in enumerate(lines) if change.old in line]
    if len(found) != 1:
        raise ValueError(f"{change.file}: {change.old!r} occurs {len(found)} times, not once")
    (index,) = found
    lines[index] = lines[index].replace(change.old, change.new)
    return "".join(lines)


def diff_text(name: str, old: str, new: str) -> str:
    """A unified diff with no context, as shown in the result files."""
    lines = difflib.unified_diff(
        old.splitlines(keepends=True),
        new.splitlines(keepends=True),
        fromfile=f"a/{name}",
        tofile=f"b/{name}",
        n=0,
    )
    return "".join(lines).rstrip("\n")


def _place(source: Path, target: Path) -> None:
    """Link `source` at `target`, or copy it where links aren't possible."""
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


def prepare(run: Run, work: Path, data: Path, examples: Path = EXAMPLES) -> tuple[Path, str | None]:
    """Copy the example folders for one run into `work` (emptied first), as in the repository,
    with cities500.txt beside the GeoNames mapping. Returns the folder to run in and the diff."""
    if work.exists():
        shutil.rmtree(work)
    folders = ["geonames"] if run.example == "geonames" else ["geonames", "several-sources"]
    for folder in folders:
        shutil.copytree(
            examples / folder, work / folder, ignore=shutil.ignore_patterns("README.md")
        )
    _place(data, work / "geonames/cities500.txt")
    here = work / run.example
    texts = here / "texts"
    texts.mkdir()
    if run.example == "geonames":
        (texts / "places.txt").write_text(GEONAMES_SENTENCES, encoding="utf-8")
    else:
        (texts / "events.txt").write_text(SEVERAL_SOURCES_SENTENCE, encoding="utf-8")
    diff = None
    if run.change is not None:
        path = here / run.change.file
        old = path.read_text(encoding="utf-8")
        new = changed_text(old, run.change)
        path.write_text(new, encoding="utf-8")
        diff = diff_text(run.change.file, old, new)
    return here, diff


def execute(run: Run, folder: Path, cli: Path, python: Path) -> list[str]:
    """Run one command in `folder` and return its printed lines."""
    program = str(cli) if run.interface == "cli" else str(python)
    result = subprocess.run(
        [program, *run.command[1:]],
        cwd=folder,
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"{run.name} failed ({result.returncode}):\n{result.stderr}")
    return result.stdout.splitlines()


def as_printed(example: str, cli_lines: Sequence[str]) -> list[str]:
    """CLI JSON lines in the format example.py prints for the same example."""
    lines: list[str] = []
    for line in cli_lines:
        row = json.loads(line)
        printed = f"{row['qualified_id']} {row['text']} {', '.join(row['categories'])}"
        lines.append(printed if example == "geonames" else f"{row['source']} {printed}")
    return lines


def check_interfaces(runs: Sequence[dict[str, Any]]) -> list[str]:
    """The pairs of runs whose example.py lines differ from the CLI's lines (empty if none)."""
    by_name = {run["run"]: run for run in runs}
    problems: list[str] = []
    for python_run, cli_run in PAIRS.items():
        example = by_name[python_run]["example"]
        if by_name[python_run]["output"] != as_printed(example, by_name[cli_run]["output"]):
            problems.append(f"{python_run} differs from {cli_run}")
    return problems


def run_all(
    data: Path, cli: Path, python: Path, *, work: Path = WORK, examples: Path = EXAMPLES
) -> list[dict[str, Any]]:
    """All eight runs, as the "run" records of the JSON lines files."""
    records: list[dict[str, Any]] = []
    for run in RUNS:
        folder, diff = prepare(run, work / run.name, data, examples)
        records.append(
            {
                "record": "run",
                "run": run.name,
                "example": run.example,
                "interface": run.interface,
                "command": list(run.command),
                "change": diff,
                "output": execute(run, folder, cli, python),
            }
        )
    return records


# ---------------------------------------------------------------------------------------------
# Provenance


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True)
    return result.stdout.strip()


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
        return round(status.total_physical / 2**30, 1)
    return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return str(path)


def provenance(cli: Path, python: Path) -> dict[str, Any]:
    """Date, commit, builds and machine: recorded, never compared."""
    probe = (
        "import json, platform, mantis_extractor; "
        "print(json.dumps({'version': mantis_extractor.__version__, "
        "'path': mantis_extractor._core.__file__, 'python': platform.python_version()}))"
    )
    extension = json.loads(
        subprocess.run(
            [str(python), "-c", probe], capture_output=True, text=True, check=True
        ).stdout
    )
    extension_path = Path(extension["path"])
    library = ["crates", "python", "Cargo.toml", "pyproject.toml"]
    return {
        "date": datetime.date.today().isoformat(),
        "commit": _git("rev-parse", "HEAD"),
        "uncommitted_changes": {
            path: bool(_git("status", "--porcelain", "--", path))
            for path in ("crates/", "python/", "docs/examples/", "tools/geonames/")
        },
        "library_files_changed_since_v0.1.0": _git(
            "diff", "--name-only", "v0.1.0", "HEAD", "--", *library
        ).splitlines(),
        "cli": {
            "path": _relative(cli),
            "version": subprocess.run(
                [str(cli), "--version"], capture_output=True, text=True, check=True
            ).stdout.strip(),
            "sha256": sha256_file(cli),
            "build": "cargo build --release -p mantis-extractor-cli",
        },
        "extension": {
            "path": _relative(extension_path),
            "version": extension["version"],
            "sha256": sha256_file(extension_path),
            "build": "uv sync (maturin PEP 517 backend, release profile)",
        },
        "python": extension["python"],
        "machine": {"cpu": _cpu_name(), "ram_gib": _ram_gib(), "os": platform.platform()},
        "written_by": WRITE_COMMAND,
        "tool_sha256": sha256_file(Path(__file__)),
    }


def inputs(example: str, examples: Path = EXAMPLES) -> dict[str, Any]:
    """The example files the runs use (SHA-256, and the text of quoted ones) and the text."""
    files: dict[str, Any] = {}
    for name in EXAMPLE_FILES[example]["files"]:
        path = examples / name
        text = path.read_text(encoding="utf-8")  # LF line endings on every checkout
        entry: dict[str, Any] = {"sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
        if name in EXAMPLE_FILES[example]["quoted"]:
            entry["text"] = text
        files[name] = entry
    sentences = GEONAMES_SENTENCES if example == "geonames" else SEVERAL_SOURCES_SENTENCE
    return {"files": files, "sentences": sentences}


def run_info(
    example: str, provenance_: dict[str, Any], examples: Path = EXAMPLES
) -> dict[str, Any]:
    return {
        "record": "run_info",
        "example": example,
        **provenance_,
        "data": DOWNLOAD,
        "inputs": inputs(example, examples),
        "attribution": ATTRIBUTION,
    }


# ---------------------------------------------------------------------------------------------
# Writers


def to_jsonl(info: dict[str, Any], runs: Sequence[dict[str, Any]]) -> str:
    return "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in [info, *runs])


def read_jsonl(text: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    records = [json.loads(line) for line in text.splitlines() if line.strip()]
    if not records or records[0].get("record") != "run_info":
        raise ValueError("the first line must be the run_info record")
    return records[0], records[1:]


def shell(command: Sequence[str]) -> str:
    """A command as a reader types it, with arguments that hold spaces in double quotes."""
    return " ".join(f'"{part}"' if " " in part else part for part in command)


def _fence(kind: str, text: str) -> list[str]:
    return [f"```{kind}", text.rstrip("\n"), "```"] if text else [f"```{kind}", "```"]


def to_markdown(info: dict[str, Any], runs: Sequence[dict[str, Any]]) -> str:
    example = info["example"]
    data = info["data"]
    title = "GeoNames" if example == "geonames" else "several sources"
    changes = ", ".join(
        f"`{p}` {'yes' if v else 'no'}" for p, v in info["uncommitted_changes"].items()
    )
    library = info["library_files_changed_since_v0.1.0"]
    out = [
        f"# Recorded output of the {title} worked example (X8)",
        "",
        f"What [docs/examples/{example}/](../../../../docs/examples/{example}/README.md) prints on "
        f"`cities500.txt` as downloaded on {data['downloaded']}, through `match --config` and "
        "through `example.py`. Written by `examples.py --write`, and checked against a rerun by "
        "`examples.py`; don't edit by hand. The same content is in "
        f"[{example}.jsonl]({example}.jsonl).",
        "",
        "## Provenance",
        "",
        f"- **Date:** {info['date']}",
        f"- **Commit:** `{info['commit']}`. Uncommitted changes: {changes}.",
        "- **Library code since `v0.1.0`:** "
        + (
            "unchanged."
            if not library
            else "files added or changed: " + ", ".join(f"`{f}`" for f in library) + "."
        ),
        f"- **CLI:** `{info['cli']['path']}`, `{info['cli']['version']}`, SHA-256 "
        f"`{info['cli']['sha256']}` (`{info['cli']['build']}`)",
        f"- **Python extension:** `{info['extension']['path']}`, version "
        f"{info['extension']['version']}, SHA-256 `{info['extension']['sha256']}` "
        f"({info['extension']['build']}); Python {info['python']}",
        f"- **Data:** `{data['file']}`, downloaded {data['downloaded']}, {data['size']:,} bytes, "
        f"SHA-256 `{data['sha256']}`, from `cities500.zip` with SHA-256 `{data['zip_sha256']}`",
        f"- **Machine:** {info['machine']['cpu']}, {info['machine']['ram_gib']} GiB RAM, "
        f"{info['machine']['os']}",
        f"- **Written by:** `{info['written_by']}` (`examples.py` SHA-256 `{info['tool_sha256']}`)",
        "",
        "## Inputs",
        "",
    ]
    for name, entry in info["inputs"]["files"].items():
        if "text" in entry:
            out += [f"`{name}`:", "", *_fence("toml", entry["text"]), ""]
    others = [n for n, e in info["inputs"]["files"].items() if "text" not in e]
    quoted = [n for n, e in info["inputs"]["files"].items() if "text" in e]
    out += [
        "SHA-256 of every example file the runs use, of its text with LF line endings (as in "
        "the repository, so the same on every checkout):",
        "",
    ]
    out += [f"- `{name}`: `{info['inputs']['files'][name]['sha256']}`" for name in quoted + others]
    document = "texts/places.txt" if example == "geonames" else "texts/events.txt"
    argument = (
        "and the one argument of `python example.py`"
        if example == "geonames"
        else "and the default sentence of `example.py`"
    )
    out += [
        "",
        f"The text, the one line of `{document}` for `match --config` {argument}:",
        "",
        *_fence("text", info["inputs"]["sentences"]),
        "",
        "## What the output shows",
        "",
        *[f"- {line}" for line in EXPLANATIONS[example]],
        "",
        NEWER_DOWNLOAD,
        "",
        "## Runs",
        "",
    ]
    for run in runs:
        kind = "json" if run["interface"] == "cli" else "text"
        out += [f"### `{run['run']}`", "", *_fence("console", shell(run["command"])), ""]
        if run["change"] is None:
            out += ["The example's files as committed.", ""]
        else:
            out += ["In a copy of the example's folder, with one line changed:", ""]
            out += [*_fence("diff", run["change"]), ""]
        count = len(run["output"])
        out += [f"Output, {count} line{'' if count == 1 else 's'}:", ""]
        out += [*_fence(kind, "\n".join(run["output"])), ""]
    out += [ATTRIBUTION, ""]
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------
# Check


def compared(info: dict[str, Any], runs: Sequence[dict[str, Any]]) -> dict[str, list[str]]:
    """What the check compares, as text per part: the inputs and each run. Provenance is left
    out."""
    parts = {"inputs": json.dumps(info["inputs"], indent=2, ensure_ascii=False).splitlines()}
    parts["attribution"] = [info["attribution"]]
    for run in runs:
        parts[run["run"]] = [
            "command: " + json.dumps(run["command"], ensure_ascii=False),
            "change:",
            *(run["change"] or "none").splitlines(),
            "output:",
            *run["output"],
        ]
    return parts


def compare(
    saved: tuple[dict[str, Any], list[dict[str, Any]]],
    fresh: tuple[dict[str, Any], list[dict[str, Any]]],
) -> list[str]:
    """Unified diffs, one per part that differs (empty if the two agree)."""
    before, after = compared(*saved), compared(*fresh)
    diffs: list[str] = []
    for part in sorted(before.keys() | after.keys(), key=lambda p: (p != "inputs", p)):
        old, new = before.get(part, []), after.get(part, [])
        if old != new:
            lines = difflib.unified_diff(old, new, f"saved/{part}", f"rerun/{part}", lineterm="")
            diffs.append("\n".join(lines))
    return diffs


def changed_files(saved: dict[str, Any], fresh: dict[str, Any]) -> list[str]:
    """Example files whose SHA-256 differs from the one recorded."""
    old, new = saved["inputs"]["files"], fresh["inputs"]["files"]
    return sorted(
        n
        for n in old.keys() | new.keys()
        if old.get(n, {}).get("sha256") != new.get(n, {}).get("sha256")
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--write", action="store_true", help="write the result files")
    parser.add_argument("--data", type=Path, default=DATA, help="cities500.txt to use")
    parser.add_argument("--cli", type=Path, default=CLI, help="mantis-extractor binary")
    parser.add_argument("--python", type=Path, default=Path(sys.executable), help="interpreter")
    args = parser.parse_args()

    check_data(args.data)
    if not args.cli.is_file():
        raise SystemExit(
            f"{args.cli} is missing: run cargo build --release -p mantis-extractor-cli"
        )
    runs = run_all(args.data, args.cli, args.python)
    if problems := check_interfaces(runs):
        raise SystemExit("the CLI and example.py disagree, which is a bug:\n" + "\n".join(problems))

    meta = provenance(args.cli, args.python) if args.write else {}
    status = 0
    for example in EXAMPLE_FILES:
        mine = [run for run in runs if run["example"] == example]
        jsonl_path = RESULTS / f"{example}.jsonl"
        if args.write:
            info = run_info(example, meta)
            RESULTS.mkdir(parents=True, exist_ok=True)
            jsonl_path.write_text(to_jsonl(info, mine), encoding="utf-8", newline="\n")
            (RESULTS / f"{example}.md").write_text(
                to_markdown(info, mine), encoding="utf-8", newline="\n"
            )
            print(f"wrote {_relative(jsonl_path)} and {example}.md ({len(mine)} runs)")
            continue
        if not jsonl_path.is_file():
            raise SystemExit(f"{_relative(jsonl_path)} is missing: run with --write")
        saved = read_jsonl(jsonl_path.read_text(encoding="utf-8"))
        fresh = (run_info(example, {}), mine)
        if files := changed_files(saved[0], fresh[0]):
            print(
                f"{example}: example files changed since the results were written: "
                + ", ".join(files)
                + ". Run with --write and review the diff."
            )
        if diffs := compare(saved, fresh):
            status = 1
            print(f"{example}: {len(diffs)} part(s) differ from the saved files:")
            for diff in diffs:
                print(diff)
        else:
            print(f"{example}: no differences ({len(mine)} runs)")
    sys.exit(status)


if __name__ == "__main__":
    main()
