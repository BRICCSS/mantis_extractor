"""Inputs for the builds limited to st21pv's source vocabularies (M7 question 1).

MedMentions' st21pv concepts come from 18 source vocabularies (the st21pv ReadMe). This writes,
under --out (default target/m7/sources):

- MRCONSO.RRF: the English rows of the current release whose SAB is one of those sources, and a
  copy of MRSTY.RRF, for QuickUMLS's installer, which reads both from one folder;
- st21pv-sources.toml: a mapping for Mantis Extractor's `build --mapping` that reads the
  release's own MRCONSO and MRSTY and keeps the same rows with keep_if on LAT and SAB;
- counts.json: rows and distinct CUIs written, to check the two builds against each other.

The source list comes from tools/accuracy/data/st21pv-sources.json (written by map_cuis.py):
only the sources current in this release. Standard library only.

    python tools/accuracy/sources.py --meta <folder with MRCONSO.RRF> [--out <dir>]
"""

import argparse
import json
import os
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def mapping_toml(mrconso: Path, mrsty: Path, sources: list[str]) -> str:
    """The built-in RRF mapping with a SAB filter added (column 11 of MRCONSO)."""
    listed = ", ".join(f'"{s}"' for s in sources)
    return f"""language = "ENG"

[[file]]
path = {json.dumps(mrconso.resolve().as_posix())}
delimiter = "|"
header = false
quoting = false
trailing_delimiter = true
columns = 18
id = 0
terms = [{{ column = 14, preferred_when = {{ column = 6, equals = "Y" }} }}]
keep_if = [{{ column = 1, equals = "ENG" }}, {{ column = 11, in = [{listed}] }}]
required = [1]

[[file]]
path = {json.dumps(mrsty.resolve().as_posix())}
delimiter = "|"
header = false
quoting = false
trailing_delimiter = true
columns = 6
id = 0
categories = [1]
required = [1]
"""


def filter_mrconso(source: Path, target: Path, sources: set[str]) -> tuple[int, int]:
    """Copy English rows from the given sources; return rows written and distinct CUIs."""
    rows = 0
    cuis: set[str] = set()
    with (
        source.open(encoding="utf-8", newline="") as conso,
        target.open("w", encoding="utf-8", newline="") as out,
    ):
        for line in conso:
            fields = line.split("|", 12)
            if fields[1] == "ENG" and fields[11] in sources:
                out.write(line)
                rows += 1
                cuis.add(fields[0])
    return rows, len(cuis)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meta", type=Path, default=os.environ.get("MANTIS_EXTRACTOR_UMLS_DIR"))
    parser.add_argument("--data", type=Path, default=HERE / "data")
    parser.add_argument("--out", type=Path, default=ROOT / "target/m7/sources")
    args = parser.parse_args()
    if args.meta is None:
        parser.error("give --meta or set MANTIS_EXTRACTOR_UMLS_DIR")
    sources = json.loads((args.data / "st21pv-sources.json").read_text(encoding="utf-8"))
    current: list[str] = sources["current"]
    args.out.mkdir(parents=True, exist_ok=True)
    mrconso, mrsty = args.meta / "MRCONSO.RRF", args.meta / "MRSTY.RRF"
    rows, cuis = filter_mrconso(mrconso, args.out / "MRCONSO.RRF", set(current))
    shutil.copyfile(mrsty, args.out / "MRSTY.RRF")
    (args.out / "st21pv-sources.toml").write_text(
        mapping_toml(mrconso, mrsty, current), encoding="utf-8", newline="\n"
    )
    counts = {"sources": len(current), "rows": rows, "distinct_cuis": cuis}
    (args.out / "counts.json").write_text(json.dumps(counts), encoding="utf-8")
    print(f"{len(current)} sources: {rows:,} English rows, {cuis:,} distinct CUIs")


if __name__ == "__main__":
    main()
