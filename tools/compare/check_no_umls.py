"""Check results files for UMLS content before they are committed (M10a, D5).

Fails (exit 1) and lists file and line for:

- a concept ID (C plus seven digits) outside the synthetic range C9000000-C9999999;
- a semantic type code (T plus three digits) outside the synthetic range T900-T999;
- a run of three or more words that is an English MRCONSO term (STR, LAT = ENG), compared
  lowercase and word by word. Shorter terms are skipped: single words and pairs such as "cell"
  or "peak memory" are ordinary English and would flag every report, and so are terms with no
  letter in them, which would flag the numbers in every table.

Hits are printed for the reviewer on this machine; nothing is written to disk.

    python tools/compare/check_no_umls.py --meta <folder with MRCONSO.RRF> <file> [<file> ...]
"""

import argparse
import re
import sys
from pathlib import Path

WORD = re.compile(r"\w+")
CUI = re.compile(r"\bC(\d{7})\b")
TUI = re.compile(r"\bT(\d{3})\b")
MIN_WORDS = 3
MAX_WORDS = 12


def words(text: str) -> list[str]:
    return WORD.findall(text.lower())


def mrconso_terms(meta: Path) -> set[str]:
    terms: set[str] = set()
    with (meta / "MRCONSO.RRF").open(encoding="utf-8") as table:
        for line in table:
            fields = line.split("|", 15)
            if fields[1] != "ENG":
                continue
            parts = words(fields[14])
            # Terms with no letter (such as "2 5 2") would flag rows of numbers.
            if MIN_WORDS <= len(parts) <= MAX_WORDS and any(c.isalpha() for c in fields[14]):
                terms.add(" ".join(parts))
    return terms


def check(path: Path, terms: set[str]) -> list[str]:
    hits = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        for match in CUI.finditer(line):
            if not match.group(1).startswith("9"):
                hits.append(f"{path}:{number}: concept ID outside the synthetic range")
        for match in TUI.finditer(line):
            if not match.group(1).startswith("9"):
                hits.append(f"{path}:{number}: semantic type code outside the synthetic range")
        parts = words(line)
        for size in range(MIN_WORDS, min(MAX_WORDS, len(parts)) + 1):
            for start in range(len(parts) - size + 1):
                window = " ".join(parts[start : start + size])
                if window in terms:
                    hits.append(f"{path}:{number}: MRCONSO term ({size} words): {window}")
    return hits


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meta", type=Path, required=True)
    parser.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    terms = mrconso_terms(args.meta)
    hits = [hit for path in args.files for hit in check(path, terms)]
    for hit in hits:
        print(hit)
    print(f"checked {len(args.files)} files against {len(terms)} terms: {len(hits)} hits")
    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()
