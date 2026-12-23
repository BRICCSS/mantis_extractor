"""Clean NLM's UMLS training sample so that Mantis Extractor can build an index from it.

Usage: python prepare_sample.py MRCONSO MRSTY OUTPUT_FOLDER

MRCONSO and MRSTY are the two files downloaded from NLM's training page. This script drops
their header lines, keeps only the English MRCONSO rows, and keeps only the MRSTY rows of
concepts that remain. It writes UTF-8 MRCONSO.RRF and MRSTY.RRF, with LF line ends, into
OUTPUT_FOLDER. It stops with a message if a file isn't laid out like that sample, so it can't
be run by mistake on real UMLS files, which need no cleaning. Errors name the file and line,
never the row's text. Standard library only; no network access.
"""

import sys
from collections.abc import Iterator
from pathlib import Path

# The column names on the sample's first lines, which real RRF files don't have.
MRCONSO_HEADER = [
    "CUI", "LAT", "TS", "LUI", "STT", "SUI", "ISPREF", "AUI", "SAUI",
    "SCUI", "SDUI", "SAB", "TTY", "CODE", "STR", "SRL", "SUPPRESS",
]  # fmt: skip
MRSTY_HEADER = ["CUI", "TUI", "STN", "STY", "ATUI", "CVF"]
# Fields per row once split on "|": every RRF row ends with a "|", which adds an empty last
# field. MRCONSO rows also have a CVF column that the sample's header leaves out.
MRCONSO_FIELDS = 19
MRSTY_FIELDS = 7
CUI = 0
LAT = 1
ENGLISH = b"ENG"
ARGUMENTS = 3


class SampleError(Exception):
    """The input isn't NLM's training sample. The message names the file and line only."""


def rows(path: Path, header: list[str], fields: int) -> Iterator[tuple[int, list[bytes]]]:
    """Yield (line number, fields) for every data row of a sample file, after its header.

    Lines may end in LF or CRLF, and the last may have no line end. Fields stay bytes, since
    the sample's non-English rows aren't UTF-8.
    """
    with path.open("rb") as file:
        names = [name.strip() for name in file.readline().rstrip(b"\r\n").split(b"|")]
        if names != [name.encode() for name in header]:
            raise SampleError(
                f"{path}: line 1 isn't the header line of NLM's training sample. "
                "This script cleans only that sample; real RRF files need no cleaning."
            )
        for number, line in enumerate(file, start=2):
            row = line.rstrip(b"\r\n").split(b"|")
            if len(row) != fields:
                raise SampleError(f"{path}: line {number} has {len(row)} fields, expected {fields}")
            yield number, row


def decoded(path: Path, number: int, row: list[bytes]) -> str:
    """The row as UTF-8 text, ending in an LF."""
    try:
        return b"|".join(row).decode("utf-8") + "\n"
    except UnicodeDecodeError:
        raise SampleError(f"{path}: line {number} isn't UTF-8") from None


def prepare(mrconso: Path, mrsty: Path, output: Path) -> tuple[int, int, int]:
    """Write the cleaned files into output. Returns (MRCONSO rows, concepts, MRSTY rows)."""
    conso: list[str] = []
    concepts: set[bytes] = set()
    for number, row in rows(mrconso, MRCONSO_HEADER, MRCONSO_FIELDS):
        if row[LAT] == ENGLISH:
            conso.append(decoded(mrconso, number, row))
            concepts.add(row[CUI])
    if not conso:
        raise SampleError(f"{mrconso}: no English rows")
    sty = [
        decoded(mrsty, number, row)
        for number, row in rows(mrsty, MRSTY_HEADER, MRSTY_FIELDS)
        if row[CUI] in concepts
    ]

    output.mkdir(parents=True, exist_ok=True)
    targets = (output / "MRCONSO.RRF", output / "MRSTY.RRF")
    for target in targets:
        if target.exists() and any(target.samefile(source) for source in (mrconso, mrsty)):
            raise SampleError(f"{target}: would overwrite a downloaded file")
    for target, lines in zip(targets, (conso, sty), strict=True):
        with target.open("w", encoding="utf-8", newline="\n") as file:
            file.writelines(lines)
    return len(conso), len(concepts), len(sty)


def main() -> None:
    if len(sys.argv) != 1 + ARGUMENTS:
        sys.exit("usage: python prepare_sample.py MRCONSO MRSTY OUTPUT_FOLDER")
    mrconso, mrsty, output = (Path(arg) for arg in sys.argv[1:])
    try:
        conso, concepts, sty = prepare(mrconso, mrsty, output)
    except SampleError as error:
        sys.exit(f"prepare_sample.py: {error}")
    except OSError as error:
        sys.exit(f"prepare_sample.py: {error.filename}: {error.strerror}")
    print(f"MRCONSO.RRF: {conso} English rows for {concepts} concepts")
    print(f"MRSTY.RRF: {sty} rows")


if __name__ == "__main__":
    main()
