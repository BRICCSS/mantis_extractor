"""Tests for synthtext.py on the synthetic GeoNames fixture (made-up names, IDs 9000001-9000014).

Expected behavior comes from step 3 of docs/tasks/M9-geonames.md.
"""

import json
import sys
from pathlib import Path
from random import Random

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import synthtext

FIXTURE = Path(__file__).resolve().parents[3] / "crates/core/tests/fixtures/synthetic/geonames.txt"
# Worked out by hand from the fixture: 14 rows, 3 with an asciiname that differs from name, and 2
# that repeat an earlier row's names.
FIXTURE_NAMES = 15
FILLER_RANGE = range(180, 221)  # step 3: about 200 words
MIN_SENTENCE, MAX_SENTENCE = 8, 20  # step 3: sentences of 8-20 words


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}


def _edit_distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        previous, row[0] = row[0], i
        for j, y in enumerate(b, start=1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (x != y))
    return row[-1]


def test_names_are_distinct_name_and_asciiname_in_file_order() -> None:
    # Step 3, Names: the distinct `name` and `asciiname` values, in file order.
    names = synthtext.read_names(FIXTURE)
    assert names[:4] == ["Zélbrook", "Zelbrook", "Amber Haven", "Quorvale"]
    assert names[-2:] == ["Dûnmarrow", "Dunmarrow"]
    assert len(names) == FIXTURE_NAMES
    assert len(set(names)) == len(names)


def test_filler_is_about_two_hundred_common_words() -> None:
    # Step 3, Filler: a fixed list of about 200 words, written in the script.
    assert len(synthtext.FILLER) in FILLER_RANGE
    assert len(set(synthtext.FILLER)) == len(synthtext.FILLER)
    assert all(w.isalpha() and w.islower() for w in synthtext.FILLER)


def test_same_seed_gives_identical_bytes(tmp_path: Path) -> None:
    # Step 3, Determinism: the same file, seed and sizes give byte-identical output.
    docs = 20
    first = synthtext.write(FIXTURE, tmp_path / "a", seed=7, docs=docs, words=150)
    second = synthtext.write(FIXTURE, tmp_path / "b", seed=7, docs=docs, words=150)
    assert first.name == second.name == "geonames-7"
    assert _files(first) == _files(second)
    assert len(_files(first)) == docs + 1  # and manifest.json


def test_another_seed_gives_different_text(tmp_path: Path) -> None:
    # Step 3, Determinism: the seed changes the text.
    one = _files(synthtext.write(FIXTURE, tmp_path, seed=1, docs=5, words=100))
    two = _files(synthtext.write(FIXTURE, tmp_path, seed=2, docs=5, words=100))
    assert one["0000.txt"] != two["0000.txt"]


def test_manifest_records_inputs_and_document_hashes(tmp_path: Path) -> None:
    # Step 3: the manifest holds the inputs, the GeoNames file's SHA-256 and each document's.
    folder = synthtext.write(FIXTURE, tmp_path, seed=3, docs=4, words=50)
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    assert manifest["source"] == "geonames.txt"
    assert manifest["source_sha256"] == synthtext.sha256_file(FIXTURE)
    assert (manifest["seed"], manifest["docs"], manifest["words"]) == (3, 4, 50)
    assert sorted(manifest["documents"]) == ["0000.txt", "0001.txt", "0002.txt", "0003.txt"]
    for name, digest in manifest["documents"].items():
        assert synthtext.hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest


def test_rewriting_removes_documents_from_a_larger_run(tmp_path: Path) -> None:
    # Step 3: the folder holds exactly the documents its manifest lists.
    synthtext.write(FIXTURE, tmp_path, seed=1, docs=6, words=20)
    folder = synthtext.write(FIXTURE, tmp_path, seed=1, docs=2, words=20)
    assert sorted(p.name for p in folder.glob("*.txt")) == ["0000.txt", "0001.txt"]


def test_place_names_are_about_one_word_in_five() -> None:
    # Step 3, Text: about one word in five starts a place name; 70% exact, 30% with a typo.
    names = synthtext.read_names(FIXTURE)
    _, counts = synthtext.generate(names, seed=1, docs=1000, words=200)
    assert counts.place_share == pytest.approx(0.2, abs=0.01)
    places = counts.exact + counts.typo
    assert counts.exact / places == pytest.approx(0.7, abs=0.02)


def test_sentences_are_capitalized_and_end_with_a_period() -> None:
    # Step 3, Text: sentences of 8-20 words, the first word capitalized, ending in a period.
    names = synthtext.read_names(FIXTURE)
    size = 200
    texts, _ = synthtext.generate(names, seed=5, docs=50, words=size)
    for text in texts:
        assert text.endswith(".\n")
        words = text.split()
        assert len(words) >= size
        sentence = 0
        for i, word in enumerate(words):
            if i == 0 or words[i - 1].endswith("."):
                assert word[0].isupper()
            sentence += 1
            if word.endswith("."):
                # The fixture's names have at most two words, so a name that ends a sentence
                # can run it one word past 20. The last sentence of a document can be shorter.
                assert sentence <= MAX_SENTENCE + 1
                assert sentence >= MIN_SENTENCE or i == len(words) - 1
                sentence = 0


def test_typo_changes_one_character() -> None:
    # Step 3, Text: one character changed, inserted or deleted.
    rng = Random(11)
    for name in ["Zelbrook", "Amber Haven", "Ø", "Quorvale Springs"] * 50:
        changed = synthtext.typo(name, rng)
        assert changed != name
        assert _edit_distance(name, changed) == 1


def test_draws_use_random_only() -> None:
    # Step 3, Determinism: every choice comes from Random.random(), so a fixed sequence of
    # random() values gives fixed output on every Python version.
    class Fixed(Random):
        def __init__(self) -> None:
            super().__init__(0)
            self.calls = 0

        def random(self) -> float:
            self.calls += 1
            return 0.5

        def _forbidden(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("only random() may be used")

        choice = randint = shuffle = randrange = sample = _forbidden  # type: ignore[assignment]

    rng = Fixed()
    counts = synthtext.Counts()
    text = synthtext.document(["Zelbrook"], 30, rng, counts)
    assert rng.calls > 0
    assert text.endswith(".\n")


def test_wrong_column_count_is_refused(tmp_path: Path) -> None:
    # Step 3: input is a GeoNames main file (19 fields per row).
    bad = tmp_path / "bad.txt"
    bad.write_text("9000001\tZelbrook\tZelbrook\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="line 1: expected 19 fields"):
        synthtext.read_names(bad)
