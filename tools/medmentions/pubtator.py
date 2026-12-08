"""Parse MedMentions PubTator files (``full`` and ``st21pv``).

Each document is a title line ``PMID|t|text``, an abstract line ``PMID|a|text``,
then one tab-separated line per mention: ``PMID, start, end, text, types, CUI``.
MedMentions defines the document text as the title and abstract joined by one
space, and mention offsets are character offsets into that text. Documents are
separated by blank lines.
"""

import gzip
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

MENTION_FIELDS = 6


@dataclass(frozen=True)
class Mention:
    """One gold mention. Offsets are Python string indices into ``Document.text``."""

    start: int
    end: int
    text: str
    types: tuple[str, ...]
    cui: str


@dataclass
class Document:
    pmid: str
    title: str
    abstract: str
    mentions: list[Mention] = field(default_factory=list[Mention])

    @property
    def text(self) -> str:
        return f"{self.title} {self.abstract}"


class PubTatorError(ValueError):
    """Malformed input. The message names the line number, never the line text."""


def _check(doc: Document, line_number: int) -> Document:
    text = doc.text
    for mention in doc.mentions:
        if not 0 <= mention.start < mention.end <= len(text):
            raise PubTatorError(f"line {line_number}: mention offsets out of range")
        if text[mention.start : mention.end] != mention.text:
            raise PubTatorError(f"line {line_number}: mention text differs from its offsets")
    return doc


def parse(lines: TextIO) -> Iterator[Document]:
    """Yield documents in file order, checking every mention against its offsets."""
    doc: Document | None = None
    last = 0
    for number, raw in enumerate(lines, start=1):
        line = raw.rstrip("\r\n")
        last = number
        if not line:
            if doc is not None:
                yield _check(doc, number)
                doc = None
            continue
        if "\t" not in line:
            pmid, _, rest = line.partition("|")
            kind, bar, text = rest.partition("|")
            if not bar:
                raise PubTatorError(f"line {number}: unexpected text line")
            if kind == "t":
                if doc is not None:
                    yield _check(doc, number)
                doc = Document(pmid, text, "")
            elif kind == "a" and doc is not None and doc.pmid == pmid and not doc.abstract:
                doc.abstract = text
            else:
                raise PubTatorError(f"line {number}: unexpected text line")
            continue
        fields = line.split("\t")
        if len(fields) != MENTION_FIELDS or doc is None or fields[0] != doc.pmid:
            raise PubTatorError(f"line {number}: malformed mention")
        try:
            start, end = int(fields[1]), int(fields[2])
        except ValueError:
            raise PubTatorError(f"line {number}: malformed offsets") from None
        types = tuple(t for t in fields[4].split(",") if t)
        doc.mentions.append(Mention(start, end, fields[3], types, fields[5]))
    if doc is not None:
        yield _check(doc, last)


def read(path: Path) -> list[Document]:
    """Read a PubTator file, gzip-compressed if its name ends in ``.gz``."""
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
            return list(parse(f))
    with path.open(encoding="utf-8", newline="") as f:
        return list(parse(f))
