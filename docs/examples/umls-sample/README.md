# Worked example: NLM's UMLS training sample

This example goes from the small UMLS sample that the US National Library of Medicine (NLM) publishes for training to a built index and a match, from the command line, from Python and in a spaCy pipeline. It needs no UMLS license.

The files in this folder:

| File | What it is |
|---|---|
| `prepare_sample.py` | Cleans the two downloaded files so that `build` can read them. |
| `example.py` | Builds an index in Python, opens it and matches a sentence. |
| `spacy_example.py` | Matches the same sentence in a spaCy pipeline. |

## What the sample is

NLM's sample is a few rows of two UMLS Metathesaurus files, `MRCONSO.RRF` (names) and `MRSTY.RRF` (semantic types). Its English rows hold **5 concepts**, all chemicals or enzymes, such as dipalmitoylphosphatidylcholine (C0000039) and 1,4-alpha-glucan branching enzyme (C0000052), with 41 distinct names in all.

**Use it only to see that the software works.** Ordinary clinical text matches almost nothing: "heart attack" and "pneumonia" aren't in it. To match real text, build an index from the full UMLS (see [Moving to the full UMLS](#moving-to-the-full-umls)).

**Shortcut:** the Python package already includes the cleaned files and the index this walkthrough builds. `mantis_extractor.samples.umls_index()` returns the index's path, for `Matcher.open` or a spaCy source's `"index"` setting, and `umls_rrf()` returns the paths of the two RRF files. Follow the steps below to see how they were made, or to practice with the command line.

## 1. Download the two files

Open NLM's [Metathesaurus Data Files](https://www.nlm.nih.gov/research/umls/new_users/online_learning/Meta_006.html) training page. In its table, click `MRCONSO.RRF` and then `MRSTY.RRF`. Each link downloads a file. Make a folder named `nlm` in this folder and move both files into it, keeping their names.

Mantis Extractor never downloads anything itself.

## 2. Clean them

The two files don't build as downloaded. `build` stops with "invalid or unreadable MRCONSO row at line 1" because:

- each file starts with a header line of column names, which real RRF files don't have;
- some of the non-English rows of `MRCONSO.RRF` aren't UTF-8, the only encoding Mantis Extractor reads.

`prepare_sample.py` drops the header lines and keeps only the English rows, which are plain ASCII. It also keeps only the `MRSTY.RRF` rows of concepts that remain, and writes both files into a new folder named `sample`:

```console
python prepare_sample.py nlm/MRCONSO.RRF nlm/MRSTY.RRF sample
```

```text
MRCONSO.RRF: 54 English rows for 5 concepts
MRSTY.RRF: 10 rows
```

The script stops with a message if a file isn't laid out like NLM's sample. It uses only Python's standard library:

```python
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
```

Mantis Extractor itself doesn't skip header lines or convert encodings: it reads RRF files as NLM ships them in a UMLS release, so a quirk of one sample file is fixed here rather than in the library.

## 3. Build an index and match from the command line

The [`mantis-extractor` command](../../../README.md#command-line-tool) builds an index from the cleaned files with its built-in RRF support. No mapping file is needed:

```console
mantis-extractor build --mrconso sample/MRCONSO.RRF --mrsty sample/MRSTY.RRF --output umls_sample.mantis --lowercase --source-name umls_sample
mantis-extractor info umls_sample.mantis
```

`--lowercase` lowercases terms and text, so case doesn't matter. `build` and `info` both print the index header:

```json
{"format_version":0,"library_version":"0.1.0","language":"ENG","lowercase":true,"normalize_unicode":false,"source_name":"umls_sample","term_count":41,"concept_count":5,"prefix_filter":true,"file_size":48544,"data_file":".\\umls_sample.mantis.18f3b5cf7ceaa854.mantisdata"}
```

The index is two files: the pointer `umls_sample.mantis`, which you give to every command, and the data file it names, whose name changes with each build.

Create a folder named `texts` and put a UTF-8 file named `lung.txt` in it with the sentence `Decreased dipalmitoyllecithin content found in lung specimens`. Then match it:

```console
mantis-extractor match --index umls_sample.mantis --input texts
```

```json
{"file":"lung.txt","group":0,"start":10,"end":29,"text":"dipalmitoyllecithin","term":"dipalmitoyllecithin","concept_id":"C0000039","similarity":1.0,"preferred":false,"categories":["T119","T121"]}
```

The categories are the concept's semantic types from `MRSTY.RRF`: T119 is Lipid and T121 is Pharmacologic Substance.

## 4. Match from Python

`example.py`:

```python
"""Build an index from the cleaned UMLS sample, open it and match one sentence.

Run prepare_sample.py first, so that sample/MRCONSO.RRF and sample/MRSTY.RRF exist next to
this script.
"""

import sys
from pathlib import Path

from mantis_extractor import Matcher, build_index

here = Path(__file__).resolve().parent
build_index(
    here / "sample/MRCONSO.RRF",
    here / "sample/MRSTY.RRF",
    here / "umls_sample.mantis",
    lowercase=True,
    source_name="umls_sample",
)

matcher = Matcher.open(here / "umls_sample.mantis")
default = "Decreased dipalmitoyllecithin content found in lung specimens"
sentence = sys.argv[1] if len(sys.argv) > 1 else default
for group in matcher.match(sentence):
    for match in group:
        print(match.concept_id, match.text, match.similarity, ", ".join(match.semtypes))
```

```console
python example.py
python example.py "No branching enzyme or gamma-carboxyglutamic acid was found."
```

```text
C0000039 dipalmitoyllecithin 1.0 T119, T121
C0000084 gamma-carboxyglutamic acid 1.0 T116, T123
C0000052 branching enzyme 1.0 T116, T126
```

`Matcher.from_rrf("sample/MRCONSO.RRF", "sample/MRSTY.RRF", lowercase=True)` builds the vocabulary in memory instead, without an index file.

## 5. Match in a spaCy pipeline

Install the spaCy extra first: `pip install "mantis-extractor[spacy]"`. The component opens the index that `example.py` built. `spacy_example.py`:

```python
"""Match one sentence in a spaCy pipeline, with the index that example.py built.

Needs the spaCy extra: pip install "mantis-extractor[spacy]".
"""

import sys
from pathlib import Path

import spacy

here = Path(__file__).resolve().parent
nlp = spacy.blank("en")
nlp.add_pipe(
    "mantis_extractor",
    config={
        "sources": {"umls_sample": {"index": str(here / "umls_sample.mantis")}},
        "result_type": "ents",
    },
)

default = "Decreased dipalmitoyllecithin content found in lung specimens"
doc = nlp(sys.argv[1] if len(sys.argv) > 1 else default)
for ent in doc.ents:
    print(ent.label_, ent.text, ent._.similarity, ", ".join(ent._.semtypes))
```

```console
python spacy_example.py
```

```text
C0000039 dipalmitoyllecithin 1.0 T119, T121
```

The [spaCy migration guide](../../guides/migrating-from-medspacy-quickumls.md) covers the component's other settings.

## Moving to the full UMLS

The full UMLS needs a license from NLM. It is free, but you must agree to the [UMLS license agreement](https://www.nlm.nih.gov/research/umls/knowledge_sources/metathesaurus/release/license_agreement.html), which has terms on redistributing the data. Request it by signing up for a [UMLS Terminology Services account](https://uts.nlm.nih.gov/uts/signup-login).

Once your license is approved, download a release from the [UMLS Knowledge Sources](https://www.nlm.nih.gov/research/umls/licensedcontent/umlsknowledgesources.html) page. The precomputed subsets, the Metathesaurus Full Subset or the Level 0 Subset, are ready to use and need no installation. Unzip one, then run the same `build` command on its `MRCONSO.RRF` and `MRSTY.RRF`:

```
mantis-extractor build --mrconso path/to/MRCONSO.RRF --mrsty path/to/MRSTY.RRF --output umls.mantis --lowercase
```

Real RRF files need no cleaning: `prepare_sample.py` is only for the training sample. `build` reads English rows by default; `--language` picks another. An English index of the full UMLS holds about 8.5 million terms, and its build time and file size are in [Choose between speed and size](../../guides/index-lifecycle.md#choose-between-speed-and-size).

Contains data from NLM's UMLS training sample, published at <https://www.nlm.nih.gov/research/umls/new_users/online_learning/Meta_006.html>.
