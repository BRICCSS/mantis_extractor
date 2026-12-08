"""Tests for the PubTator parser on a hand-written sample with made-up IDs."""

import gzip
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pubtator import Mention, PubTatorError, parse, read

SAMPLE = Path(__file__).with_name("sample_pubtator.txt")


def test_sample_documents_and_offsets() -> None:
    docs = read(SAMPLE)
    assert [d.pmid for d in docs] == ["90000001", "90000002", "90000003"]
    first = docs[0]
    assert first.text == (
        "Amber spindle in cinder whorls "
        "The amber-spindle (AS) score rose to 3.5 mg/dL after zéphyr exposure."
    )
    assert first.mentions[1] == Mention(24, 30, "whorls", ("T901", "T902"), "C9000002")
    for doc in docs:
        for m in doc.mentions:
            assert doc.text[m.start : m.end] == m.text
    # Abstract offsets continue after the title and its joining space.
    assert first.mentions[2].start == len(first.title) + 1 + first.abstract.index("amber")
    # Offsets count code points, not UTF-8 bytes.
    assert first.mentions[4].text == "zéphyr"
    assert docs[1].abstract == ""
    assert docs[1].mentions == []
    assert docs[2].mentions[1].start == len(docs[2].title) + 1


def test_gzip_and_plain_read_the_same(tmp_path: Path) -> None:
    packed = tmp_path / "corpus_pubtator.txt.gz"
    packed.write_bytes(gzip.compress(SAMPLE.read_bytes()))
    assert read(packed) == read(SAMPLE)


def test_crlf_and_missing_final_blank_line() -> None:
    text = SAMPLE.read_text("utf-8").replace("\n", "\r\n").rstrip()
    assert list(parse(io.StringIO(text, newline=""))) == read(SAMPLE)


@pytest.mark.parametrize(
    "bad",
    [
        "1|t|abc\n1|a|def\n1\t0\t3\tabd\tT1\tC9000001\n",
        "1|t|abc\n1|a|def\n1\t0\t99\tabc\tT1\tC9000001\n",
        "1|t|abc\n1|a|def\n2\t0\t3\tabc\tT1\tC9000001\n",
        "1|t|abc\n1|a|def\n1\tx\t3\tabc\tT1\tC9000001\n",
        "1|t|abc\n1|a|def\n1\t0\t3\tabc\tT1\n",
        "1|a|def\n",
    ],
)
def test_malformed_input_names_only_the_line(bad: str) -> None:
    with pytest.raises(PubTatorError, match=r"^line \d+: ") as error:
        list(parse(io.StringIO(bad)))
    assert "abc" not in str(error.value)
    assert "def" not in str(error.value)
