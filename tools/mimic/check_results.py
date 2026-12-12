"""Check tools/mimic/results before committing (task X1).

Fails if a committed results file holds:
- a key or column named like a MIMIC identifier (note_id, subject_id, hadm_id, ...) or a text
  column;
- a local path (a drive letter, a home folder or the MIMIC folder name);
- a concept or semantic-type table with columns other than the expected ones, or a row with fewer
  than MIN_COUNT mentions over both files.

CUIs, semantic types and preferred names are allowed (decisions 5 and 6).

    python tools/mimic/check_results.py [results folder]
"""

from __future__ import annotations

import gzip
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import report  # noqa: E402
import run  # noqa: E402

FORBIDDEN_KEY = re.compile(
    r"^(note_?id|subject_?id|hadm_?id|stay_?id|patient_?id|row_?ids?|rows|text|texts|note_text)$",
    re.IGNORECASE,
)
LOCAL_PATH = re.compile(
    r"(?<![A-Za-z])[A-Za-z]:[\\/]|\\\\|/Users/|/home/|temp_datasets|mimic-iv-note-deidentified",
    re.IGNORECASE,
)
TABLES = {"concepts.tsv.gz": report.CONCEPT_COLUMNS, "semtypes.tsv": report.SEMTYPE_COLUMNS}


def keys(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys(item)


def read_text(path: Path) -> str:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return handle.read()
    return path.read_text(encoding="utf-8")


def check(folder: Path) -> list[str]:
    problems: list[str] = []
    for path in sorted(p for p in folder.iterdir() if p.is_file()):
        text = read_text(path)
        if LOCAL_PATH.search(text):
            problems.append(f"{path.name}: holds a local path")
        if path.suffix == ".json":
            bad = sorted({k for k in keys(json.loads(text)) if FORBIDDEN_KEY.match(k)})
            if bad:
                problems.append(f"{path.name}: forbidden keys {bad}")
        if path.name in TABLES:
            lines = text.splitlines()
            header = tuple(lines[0].split("\t")) if lines else ()
            if header != TABLES[path.name]:
                problems.append(f"{path.name}: unexpected columns {list(header)}")
                continue
            column = header.index("all_mentions")
            low = sum(1 for line in lines[1:] if int(line.split("\t")[column]) < run.MIN_COUNT)
            if low:
                problems.append(f"{path.name}: {low} rows under {run.MIN_COUNT} mentions")
        elif path.suffix in {".tsv", ".gz"}:
            header = text.splitlines()[0].split("\t") if text else []
            bad = sorted(h for h in header if FORBIDDEN_KEY.match(h))
            if bad:
                problems.append(f"{path.name}: forbidden columns {bad}")
    return problems


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else run.RESULTS
    problems = check(folder)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        raise SystemExit(1)
    print(f"{folder.name}: ok", file=sys.stderr)


if __name__ == "__main__":
    main()
