"""The spaCy component (M6). Sections refer to docs/notes/M6-design-proposal.md ("§") and
docs/reference/quickumls-behavior.md ("reference §")."""

import json
import os
import pickle
import random
import shutil
import subprocess
import sys
import threading
import warnings
from collections.abc import Iterable, Iterator
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
import spacy
from spacy.language import Language
from spacy.tokens import Doc, DocBin, Span
from spacy.util import registry

from mantis_extractor import ConceptMatch, Extractor, Source, Vocabulary, _core, build_index
from mantis_extractor.spacy_component import MantisExtractorComponent

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "crates/core/tests/fixtures/synthetic"
CONSO = FIXTURES / "MRCONSO.RRF"
STY = FIXTURES / "MRSTY.RRF"

POS_COLUMNS = ("ADP", "DET", "CONJ")
NEGATIONS = ("none", "non", "neither", "nor", "no", "not")
ATTRIBUTES = (
    "similarity",
    "concept_id",
    "source",
    "qualified_id",
    "categories",
    "semtypes",
    "term",
    "preferred",
)

# A second vocabulary with made-up IDs (D5) that overlaps the fixture's words.
OTHER_ROWS = [
    ("C9100001", "oakridge"),
    ("C9100002", "ferrous bramble"),
    ("C9100003", "spindle"),
    ("C9100004", "amber spindles"),
    ("C9100005", "cinder whorl"),
]

Group = tuple[int, int, list[ConceptMatch]]


def ext(span: Span) -> Any:
    """span._, typed: spaCy leaves extension attributes untyped."""
    return cast(Any, span)._


def group(doc: Doc, name: str) -> list[Span]:
    """The spans of doc.spans[name], typed."""
    return list(cast(Iterable[Span], cast(Any, doc).spans[name]))


def group_names(doc: Doc) -> list[str]:
    return sorted(cast(Iterable[str], cast(Any, doc).spans))


def write_rrf(folder: Path, rows: list[tuple[str, str]]) -> tuple[Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    conso = folder / "MRCONSO.RRF"
    sty = folder / "MRSTY.RRF"
    conso.write_text(
        "".join(
            "|".join([cui, "ENG", "", "", "", "", "Y", *[""] * 7, text, "", "", ""]) + "|\n"
            for cui, text in rows
        ),
        encoding="utf-8",
    )
    sty.write_text(
        "".join("|".join([cui, "T951", "", "", "", ""]) + "|\n" for cui, _ in rows),
        encoding="utf-8",
    )
    return conso, sty


@pytest.fixture(scope="module")
def other(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    return write_rrf(tmp_path_factory.mktemp("other"), OTHER_ROWS)


@pytest.fixture(scope="module")
def synthetic_index(tmp_path_factory: pytest.TempPathFactory) -> Path:
    pointer = tmp_path_factory.mktemp("index") / "synthetic.mantis"
    build_index(CONSO, STY, pointer)
    return pointer


@pytest.fixture(scope="module")
def other_index(tmp_path_factory: pytest.TempPathFactory, other: tuple[Path, Path]) -> Path:
    pointer = tmp_path_factory.mktemp("other-index") / "other.mantis"
    build_index(*other, pointer)
    return pointer


def rrf(conso: Path = CONSO, sty: Path = STY, **settings: object) -> dict[str, object]:
    return {"mrconso": str(conso), "mrsty": str(sty), **settings}


def pipeline(config: dict[str, Any], nlp: Language | None = None) -> Language:
    nlp = nlp if nlp is not None else spacy.blank("en")
    nlp.add_pipe("mantis_extractor", config=config)
    return nlp


def component(nlp: Language) -> MantisExtractorComponent:
    return cast(MantisExtractorComponent, nlp.get_pipe("mantis_extractor"))


def attributes(span: Span) -> tuple[object, ...]:
    return tuple(getattr(ext(span), name) for name in ATTRIBUTES)


def span_rows(spans: Iterator[Span] | list[Span]) -> list[tuple[object, ...]]:
    return [(s.start, s.end, s.label_, s.id_, *attributes(s)) for s in spans]


def entry_row(start: int, end: int, entry: ConceptMatch) -> tuple[object, ...]:
    return (
        start,
        end,
        entry.concept_id,
        entry.source,
        entry.similarity,
        entry.concept_id,
        entry.source,
        entry.qualified_id,
        entry.categories,
        entry.semtypes,
        entry.term,
        entry.preferred,
    )


def raw_groups(nlp: Language, doc: Doc) -> list[Group]:
    """What the component's private call returns for doc, called directly."""
    c = component(nlp)
    settings = c._settings  # pyright: ignore[reportPrivateUsage]
    return c.extractor._match_token_array(  # pyright: ignore[reportPrivateUsage]
        doc.text,
        doc.to_array(COLUMNS),
        pos_ids(),
        negation_hashes(),
        use_is_stop=settings.use_spacy_stopwords,
        best_match=settings.best_match,
        ignore_syntax=settings.ignore_syntax,
    )


COLUMNS: list[int | str] = [
    "IDX",
    "LENGTH",
    "IS_PUNCT",
    "IS_SPACE",
    "IS_BRACKET",
    "LIKE_NUM",
    "IS_STOP",
    "POS",
    "LEMMA",
]


@cache
def pos_ids() -> tuple[int, int, int]:
    nlp = spacy.blank("en")
    # POS symbols are small IDs, not string hashes; read them from a tagged Doc.
    doc = Doc(nlp.vocab, words=list(POS_COLUMNS), pos=list(POS_COLUMNS))
    ids = [int(v) for v in doc.to_array("POS")]
    return (ids[0], ids[1], ids[2])


@cache
def negation_hashes() -> list[tuple[int, str]]:
    strings = spacy.blank("en").vocab.strings
    return [(strings[word], word) for word in NEGATIONS]


# ---------------------------------------------------------------------------------------------
# Random Docs, for handoff equivalence (§8).

WORDS = [
    "amber",
    "Amber",
    "AMBER",
    "spindle",
    "spindles",
    "spindlx",
    "cinder",
    "whorl",
    "no",
    "not",
    "none",
    "the",
    "The",
    "of",
    "and",
    "or",
    "a",
    "éé",
    "ZVK",
    "zzzzzy",
    "drovex",
    "droveb",
    "drovea",
    "drovec",
    "(",
    ")",
    ",",
    ";",
    "-",
    "amber-spindle",
    "12",
    "3.5",
    "猫",
    "😀",
    "voile",
    "nacré",
    "oakridge",
    "ferrous",
    "bramble",
    "  ",
]
TAGS = ["NOUN", "ADP", "DET", "CONJ", "CCONJ", "VERB", "PUNCT", "ADJ", "NUM", "SPACE"]


SPACE_RATE = 0.7
TAGGED_RATE = 0.8
LEMMA_RATE = 0.8
MIN_COMPARED_ENTRIES = 2000


def random_doc(nlp: Language, rng: random.Random) -> Doc:
    n = rng.randrange(0, 25)
    words = [rng.choice(WORDS) for _ in range(n)]
    spaces = [w != "  " and rng.random() < SPACE_RATE for w in words]
    tagged = rng.random() < TAGGED_RATE
    pos = [rng.choice(TAGS) for _ in words] if tagged else None
    lemmas = (
        [rng.choice([w, w.lower(), "", *NEGATIONS]) for w in words]
        if rng.random() < LEMMA_RATE
        else None
    )
    return Doc(nlp.vocab, words=words, spaces=spaces, pos=pos, lemmas=lemmas)


def saved_tokens(doc: Doc, use_is_stop: bool) -> dict[str, object]:
    """Tokens in the format crates/cli/examples/match_tokens.rs reads, as M3 saved them."""
    return {
        "text": doc.text,
        "tokens": [
            {
                "text": t.text,
                "start": t.idx,
                "end": t.idx + len(t),
                "whitespace_after": t.whitespace_,
                "is_punct": t.is_punct,
                "is_space": t.is_space,
                "is_bracket": t.is_bracket,
                "like_num": t.like_num,
                "is_stop": use_is_stop and t.is_stop,
                "pos": t.pos_,
                "lemma": t.lemma_,
            }
            for t in doc
        ],
    }


EQUIVALENCE_RUN: dict[str, Any] = {
    "threshold": 0.6,
    "similarity_name": "jaccard",
    "window": 5,
    "min_match_length": 3,
    "overlapping_criteria": "score",
    "accepted_categories": None,
    "keep_uppercase": False,
    "rank_by_similarity": True,
}


def run_example(
    vocabulary: Path,
    docs: dict[str, dict[str, object]],
    runs: dict[str, dict[str, Any]],
    tmp: Path,
) -> dict[str, dict[str, list[list[dict[str, Any]]]]]:
    cargo = shutil.which("cargo")
    if cargo is None:
        pytest.skip("cargo is not on PATH; the equivalence test replays tokens through the core")
    tmp.mkdir(parents=True, exist_ok=True)
    options = {
        "build": {"language": "ENG", "lowercase": False, "normalize_unicode": False},
        "stopwords": ["of", "or"],
        "runs": runs,
    }
    (tmp / "options.json").write_text(json.dumps(options), encoding="utf-8")
    (tmp / "tokens.json").write_text(json.dumps(docs), encoding="utf-8")
    subprocess.run(
        [
            cargo,
            "run",
            "-q",
            "-p",
            "mantis-extractor-cli",
            "--example",
            "match_tokens",
            "--",
            "--vocabulary",
            str(vocabulary),
            "--options",
            str(tmp / "options.json"),
            "--tokens",
            str(tmp / "tokens.json"),
            "--output",
            str(tmp / "out.json"),
        ],
        check=True,
        cwd=ROOT,
    )
    return json.loads((tmp / "out.json").read_text(encoding="utf-8"))


def core_rows(groups: list[list[dict[str, Any]]]) -> list[list[tuple[object, ...]]]:
    return [
        [
            (
                e["start"],
                e["end"],
                e["ngram"],
                e["term"],
                e["cui"],
                e["similarity"],
                tuple(e["semtypes"]),
                bool(e["preferred"]),
            )
            for e in group
        ]
        for group in groups
    ]


def array_rows(doc: Doc, groups: list[Group]) -> list[list[tuple[object, ...]]]:
    rows: list[list[tuple[object, ...]]] = []
    for start, end, entries in groups:
        span = doc[start:end]
        for entry in entries:
            # Token indices cover exactly the entry's characters.
            assert (span.start_char, span.end_char) == (entry.start, entry.end)
        rows.append(
            [
                (
                    e.start,
                    e.end,
                    e.text,
                    e.term,
                    e.concept_id,
                    e.similarity,
                    e.categories,
                    e.preferred,
                )
                for e in entries
            ]
        )
    return rows


def test_handoff_equals_core_match_tokens(tmp_path: Path, other: tuple[Path, Path]) -> None:
    # §1, §8: the token-array call gives the core's groups for the same tokens, replayed
    # through crates/cli/examples/match_tokens.rs as M3 replayed spaCy's tokens. With several
    # sources and no cross_source, the result is each source's groups in source order (M5).
    nlp = spacy.blank("en")
    rng = random.Random(6)
    docs = [random_doc(nlp, rng) for _ in range(300)]
    docs.append(nlp("Amber spindle, cinder whorl; no spindle of amber (whorl) spindle."))
    vocabularies = {"synthetic": FIXTURES, "other": other[0].parent}
    loaded = {
        "synthetic": Vocabulary.from_rrf(CONSO, STY),
        "other": Vocabulary.from_rrf(*other),
    }
    runs: dict[str, dict[str, Any]] = {
        f"{ignore}-{middle}-{best}-{rank}": EQUIVALENCE_RUN
        | {
            "ignore_syntax": ignore,
            "stop_at_invalid_middle": middle,
            "best_match": best,
            "rank_by_similarity": rank,
        }
        for ignore in (False, True)
        for middle in (False, True)
        for best in (False, True)
        for rank in (False, True)
    }
    compared = 0
    for use_is_stop in (False, True):
        saved = {f"d{i:03d}": saved_tokens(doc, use_is_stop) for i, doc in enumerate(docs)}
        core = {
            name: run_example(folder, saved, runs, tmp_path / f"{name}-{use_is_stop}")
            for name, folder in vocabularies.items()
        }
        for run_name, run in runs.items():
            settings = {k: v for k, v in run.items() if k in EQUIVALENCE_RUN and v is not None}
            for names in (["synthetic"], ["synthetic", "other"], ["other", "synthetic"]):
                extractor = Extractor(
                    [Source(loaded[name], name, **settings) for name in names],
                    stopwords=["of", "or"],
                    stop_at_invalid_middle=bool(run["stop_at_invalid_middle"]),
                )
                for i, doc in enumerate(docs):
                    groups = extractor._match_token_array(  # pyright: ignore[reportPrivateUsage]
                        doc.text,
                        doc.to_array(COLUMNS),
                        pos_ids(),
                        negation_hashes(),
                        use_is_stop=use_is_stop,
                        best_match=bool(run["best_match"]),
                        ignore_syntax=bool(run["ignore_syntax"]),
                    )
                    expected = [
                        row
                        for name in names
                        for row in core_rows(core[name][run_name][f"d{i:03d}"])
                    ]
                    assert array_rows(doc, groups) == expected
                    assert [e.source for _, _, g in groups for e in g] == [
                        name
                        for name in names
                        for group in core[name][run_name][f"d{i:03d}"]
                        for _ in group
                    ]
                    compared += len(expected)
    assert compared > MIN_COMPARED_ENTRIES


def test_batch_call_equals_single_calls() -> None:
    # §5: the batch form returns, per Doc, what one call per Doc returns.
    nlp = spacy.blank("en")
    rng = random.Random(7)
    docs = [random_doc(nlp, rng) for _ in range(50)]
    extractor = Extractor([Source(Vocabulary.from_rrf(CONSO, STY), "s", threshold=0.6)])
    arrays = [(doc.text, doc.to_array(COLUMNS)) for doc in docs]
    batch = extractor._match_token_arrays(  # pyright: ignore[reportPrivateUsage]
        arrays, pos_ids(), negation_hashes(), use_is_stop=True
    )
    single = [
        extractor._match_token_array(  # pyright: ignore[reportPrivateUsage]
            text, array, pos_ids(), negation_hashes(), use_is_stop=True
        )
        for text, array in arrays
    ]
    assert [array_rows(d, g) for d, g in zip(docs, batch, strict=True)] == [
        array_rows(d, g) for d, g in zip(docs, single, strict=True)
    ]


# ---------------------------------------------------------------------------------------------
# Handoff edge cases (§1, §8).


def matched(doc: Doc, groups: list[Group]) -> list[tuple[str, str]]:
    return [(doc[s:e].text, entry.concept_id) for s, e, entries in groups for entry in entries]


@pytest.fixture(scope="module")
def plain_nlp() -> Language:
    # No spaCy stopwords, so tests choose stopwords explicitly.
    return pipeline({"sources": {"synthetic": rrf()}, "use_spacy_stopwords": False})


def test_non_ascii_offsets(plain_nlp: Language) -> None:
    # §1: character offsets become byte offsets; spans come back as token indices.
    doc = plain_nlp("猫😀 éé zzzzzy then amber spindle")
    spans = list(group(doc, "medspacy_spans"))
    found = [(s.text, s.label_) for s in spans]
    assert ("zzzzzy", "C9000009") in found
    assert ("amber spindle", "C9000002") in found
    for span in spans:
        assert doc.text[span.start_char : span.end_char] == span.text


def test_whitespace_tokens(plain_nlp: Language) -> None:
    # Reference §5: whitespace tokens are invalid span tokens; spans skip past them.
    doc = Doc(plain_nlp.vocab, words=["amber", "  ", "spindle"], spaces=[False, False, False])
    assert doc[1].is_space
    plain_nlp.get_pipe("mantis_extractor")(doc)
    texts = [s.text for s in group(doc, "medspacy_spans")]
    assert "amber" in texts
    assert "spindle" in texts
    assert all("  " not in t for t in texts)


def test_empty_doc(plain_nlp: Language) -> None:
    doc = plain_nlp("")
    assert len(doc) == 0
    assert list(group(doc, "medspacy_spans")) == []
    assert list(plain_nlp.pipe(["", "amber", ""])) is not None


def labels(nlp: Language, text: str) -> list[str]:
    doc = nlp(text)
    return [s.label_ for s in group(doc, "medspacy_spans")]


def test_no_pos_and_no_lemmas(plain_nlp: Language) -> None:
    # §1: a Doc without POS tags or lemmas (spacy.blank) still matches; every lemma is empty
    # and POS 0 is no tag. Negation lemmas only change whether a lone stopword may start a
    # span, which the end rule hides (reference §5a): spans.rs tests that predicate, and the
    # equivalence test above passes random negation lemmas through the array.
    doc = Doc(plain_nlp.vocab, words=["no", "amber", "spindle"])
    assert doc[0].lemma_ == ""
    assert doc[0].pos == 0
    plain_nlp.get_pipe("mantis_extractor")(doc)
    found = [s.label_ for s in group(doc, "medspacy_spans")]
    assert "C9000002" in found


def test_pos_rules_use_spacy_tags(plain_nlp: Language) -> None:
    # Reference §5: a span can't end with ADP, DET or CONJ; CCONJ is not CONJ (§1, Q6).
    pipe = plain_nlp.get_pipe("mantis_extractor")
    for tag, blocked in (("ADP", True), ("DET", True), ("CONJ", True), ("CCONJ", False)):
        doc = Doc(plain_nlp.vocab, words=["spindle", "of"], pos=["NOUN", tag])
        pipe(doc)
        found = "C9000005" in [s.label_ for s in group(doc, "medspacy_spans")]
        assert found is not blocked, tag


def test_is_stop_on_and_off() -> None:
    # §1, Q4: spaCy's is_stop marks stopwords when use_spacy_stopwords is on. A span can't end
    # with a stopword (reference §5a), so "spindle of" (C9000005) isn't found then.
    on = pipeline({"sources": {"synthetic": rrf()}})
    off = pipeline({"sources": {"synthetic": rrf()}, "use_spacy_stopwords": False})
    listed = pipeline(
        {"sources": {"synthetic": rrf()}, "use_spacy_stopwords": False, "stopwords": ["of"]}
    )
    text = "spindle of"
    assert spacy.blank("en").vocab["of"].is_stop
    assert "C9000005" not in labels(on, text)
    assert "C9000005" in labels(off, text)
    assert "C9000005" not in labels(listed, text)


SECRET = "zqxsecretwordzqx"


def call(array: object, text: str = f"{SECRET} amber") -> None:
    extractor = Extractor([Source(Vocabulary.from_rrf(CONSO, STY), "s")])
    extractor._match_token_array(  # pyright: ignore[reportPrivateUsage]
        text, array, pos_ids(), negation_hashes(), use_is_stop=True
    )


@pytest.mark.parametrize(
    "array",
    [
        np.zeros((2, 9), dtype=np.int64),
        np.zeros((2, 9), dtype=np.uint32),
        np.zeros(18, dtype=np.uint64),
        np.zeros((2, 8), dtype=np.uint64),
        np.zeros((2, 10), dtype=np.uint64),
        np.zeros((2, 9), dtype=np.uint64, order="F"),
        np.zeros((2, 18), dtype=np.uint64)[:, ::2],
        [[0] * 9, [0] * 9],
        SECRET,
    ],
    ids=["int64", "uint32", "1-D", "8 columns", "10 columns", "fortran", "strided", "list", "str"],
)
def test_malformed_arrays_fail_without_text(array: object) -> None:
    # §1, R12.2: errors name the problem, never the text.
    with pytest.raises((ValueError, TypeError)) as info:
        call(array)
    assert SECRET not in str(info.value)


def test_offsets_outside_the_text_fail_without_text() -> None:
    rows = np.zeros((2, 9), dtype=np.uint64)
    rows[0, :2] = (0, len(SECRET))
    rows[1, :2] = (len(SECRET) + 1, 500)
    with pytest.raises(ValueError, match="row 1") as info:
        call(rows)
    assert SECRET not in str(info.value)
    # Offsets that go backwards.
    rows[1, :2] = (2, 3)
    with pytest.raises(ValueError, match="row 1") as info:
        call(rows)
    assert SECRET not in str(info.value)


def test_empty_array_of_any_shape() -> None:
    for array in (np.zeros((0, 9), dtype=np.uint64), np.zeros(0, dtype=np.uint64)):
        extractor = Extractor([Source(Vocabulary.from_rrf(CONSO, STY), "s")])
        groups = extractor._match_token_array(  # pyright: ignore[reportPrivateUsage]
            "", array, pos_ids(), negation_hashes(), use_is_stop=True
        )
        assert groups == []


# ---------------------------------------------------------------------------------------------
# Writing spans (§3).

TEXT = "amber spindle and cinder whorl. Oakridge near ferrous bramble, amber spindles."


def two_sources(other: tuple[Path, Path], **settings: object) -> dict[str, Any]:
    return {"sources": {"synthetic": rrf(), "other": rrf(*other)}, **settings}


def test_group_mode_is_default_and_equals_raw_groups(other: tuple[Path, Path]) -> None:
    # §3, Q20: one span per concept in result order, in group(doc, "medspacy_spans").
    nlp = pipeline(two_sources(other))
    doc = nlp(TEXT)
    assert len(doc.ents) == 0
    groups = raw_groups(nlp, nlp.make_doc(TEXT))
    expected = [entry_row(s, e, entry) for s, e, entries in groups for entry in entries]
    assert span_rows(list(group(doc, "medspacy_spans"))) == expected
    # Two concepts share "amber spindle", so some group has more than one entry.
    assert any(len(entries) > 1 for _, _, entries in groups)


def test_concepts_sharing_text_have_identical_offsets_and_own_values() -> None:
    # §3, Q21: C9000001 and C9000002 both match "amber spindle" with the same offsets, and
    # each span reads its own categories and preferred flag.
    nlp = pipeline({"sources": {"synthetic": rrf()}})
    doc = nlp("amber spindle")
    spans = [s for s in group(doc, "medspacy_spans") if s.text == "amber spindle"]
    by_label = {s.label_: s for s in spans}
    assert set(by_label) >= {"C9000001", "C9000002"}
    one, two = by_label["C9000001"], by_label["C9000002"]
    assert (one.start, one.end) == (two.start, two.end)
    assert ext(one).categories == ("T901", "T920")
    assert ext(two).categories == ("T902", "T920")
    assert (ext(one).preferred, ext(two).preferred) == (False, True)


def test_one_concept_from_two_sources_reads_its_own_values() -> None:
    # Q21: the same concept and offsets from two sources: span.id_ holds the source, and each
    # span reads its own similarity (overlap reports a raw count, D3).
    nlp = pipeline(
        {
            "sources": {
                "a": rrf(similarity_name="jaccard"),
                "b": rrf(similarity_name="overlap", threshold=1.0),
            }
        }
    )
    doc = nlp("amber spindle")
    spans = [
        s
        for s in group(doc, "medspacy_spans")
        if s.label_ == "C9000002" and s.text == "amber spindle"
    ]
    assert [s.id_ for s in spans] == ["a", "b"]
    assert [ext(s).source for s in spans] == ["a", "b"]
    assert [ext(s).qualified_id for s in spans] == ["a:C9000002", "b:C9000002"]
    assert ext(spans[0]).similarity == 1.0
    assert ext(spans[1]).similarity > 1.0


def test_labels_are_bare_concept_ids(other: tuple[Path, Path]) -> None:
    # Q9: labels are concept IDs, without the source, whatever the number of sources.
    doc = pipeline(two_sources(other))(TEXT)
    for span in group(doc, "medspacy_spans"):
        assert span.label_ == ext(span).concept_id
        assert ":" not in span.label_
        assert ext(span).qualified_id == f"{ext(span).source}:{span.label_}"


def test_source_placeholder_gives_one_group_per_source(other: tuple[Path, Path]) -> None:
    # §3, Q10: "{source}" in span_group_name is replaced by each source's name.
    nlp = pipeline(two_sources(other, span_group_name="concepts_{source}"))
    doc = nlp(TEXT)
    assert group_names(doc) == ["concepts_other", "concepts_synthetic"]
    for name in ("synthetic", "other"):
        assert {ext(s).source for s in group(doc, f"concepts_{name}")} == {name}
    everything = pipeline(two_sources(other))(TEXT)
    assert sorted(span_rows(list(group(everything, "medspacy_spans")))) == sorted(
        span_rows([*group(doc, "concepts_synthetic"), *group(doc, "concepts_other")])
    )


def test_existing_span_group_is_appended_to() -> None:
    nlp = pipeline({"sources": {"synthetic": rrf()}})
    doc = nlp.make_doc("amber spindle")
    cast(Any, doc).spans["medspacy_spans"] = [Span(doc, 0, 1, label="OTHER")]
    nlp.get_pipe("mantis_extractor")(doc)
    spans = group(doc, "medspacy_spans")
    assert spans[0].label_ == "OTHER"
    assert len(spans) > 1


def test_ents_mode_takes_first_entry_and_skips_overlaps(other: tuple[Path, Path]) -> None:
    # §3, reference §6: the first entry of each group; spans overlapping one already added are
    # skipped. cross_source defaults to source order in ents mode (Q8). At QuickUMLS's 0.7, not
    # the default 0.9 (D12 item 6): "Oakridge" scores 0.714 against the case-sensitive "oakridge".
    nlp = pipeline(
        {
            "sources": {"synthetic": rrf(threshold=0.7), "other": rrf(*other, threshold=0.7)},
            "result_type": "ents",
        }
    )
    doc = nlp(TEXT)
    assert "medspacy_spans" not in group_names(doc)
    ents = list(doc.ents)
    assert ents
    for a, b in pairwise(ents):
        assert a.end <= b.start
    by_text = {e.text: e for e in ents}
    # Both sources match "cinder whorl"; source order gives it to the first.
    assert ext(by_text["cinder whorl"]).source == "synthetic"
    assert ext(by_text["Oakridge"]).source == "other"
    first = pipeline({"sources": {"synthetic": rrf(), "other": rrf(*other)}, "result_type": "ents"})
    groups = raw_groups(first, first.make_doc("amber spindle"))
    assert [(e.label_, ext(e).similarity) for e in first("amber spindle").ents] == [
        (groups[0][2][0].concept_id, groups[0][2][0].similarity)
    ]
    swapped = pipeline(
        {"sources": {"other": rrf(*other), "synthetic": rrf()}, "result_type": "ents"}
    )
    assert {e.text: ext(e).source for e in swapped(TEXT).ents}["cinder whorl"] == "other"


def test_ents_mode_without_best_match_skips_overlaps_in_output_order() -> None:
    # §3: with best_match off, groups overlap; ents mode keeps each group that doesn't overlap
    # one already added, in output order, as medspaCy does.
    nlp = pipeline({"sources": {"synthetic": rrf()}, "result_type": "ents", "best_match": False})
    text = "amber spindle and cinder whorl"
    doc = nlp(text)
    groups = raw_groups(nlp, nlp.make_doc(text))
    taken: set[int] = set()
    expected: list[tuple[int, int, str]] = []
    for start, end, entries in groups:
        if taken.isdisjoint(range(start, end)):
            taken.update(range(start, end))
            expected.append((start, end, entries[0].concept_id))
    assert len(groups) > len(expected) > 1
    assert sorted((e.start, e.end, e.label_) for e in doc.ents) == sorted(expected)


def test_ents_mode_keeps_existing_entities_unless_overwrite() -> None:
    # §3: existing entities are kept; overwrite_ents removes the ones a new span overlaps.
    for overwrite in (False, True):
        nlp = pipeline(
            {"sources": {"synthetic": rrf()}, "result_type": "ents", "overwrite_ents": overwrite}
        )
        doc = nlp.make_doc("zebra amber spindle and cinder whorl")
        doc.ents = [Span(doc, 0, 1, label="KEEP"), Span(doc, 1, 2, label="OLD")]
        nlp.get_pipe("mantis_extractor")(doc)
        labels = [(e.text, e.label_) for e in doc.ents]
        assert ("zebra", "KEEP") in labels
        assert ("cinder whorl", "C9000001") in labels
        if overwrite:
            assert ("amber", "OLD") not in labels
            assert "amber spindle" in [e.text for e in doc.ents]
        else:
            assert ("amber", "OLD") in labels
            assert "amber spindle" not in [e.text for e in doc.ents]


def test_cross_source_setting_in_group_mode(other: tuple[Path, Path]) -> None:
    # Q8: null means none in group mode; an explicit value resolves overlaps across sources.
    loose = pipeline(two_sources(other))(TEXT)
    strict = pipeline(two_sources(other, cross_source="source_order"))(TEXT)
    assert len(group(strict, "medspacy_spans")) < len(group(loose, "medspacy_spans"))


# ---------------------------------------------------------------------------------------------
# Extensions (§3, Q18, Q19, Q21).


def test_extensions_registered_without_umls_matches() -> None:
    pipeline({"sources": {"synthetic": rrf()}})
    for name in ATTRIBUTES:
        assert Span.has_extension(name)
    assert not Span.has_extension("umls_matches")


def test_attributes_are_read_only() -> None:
    doc = pipeline({"sources": {"synthetic": rrf()}})("amber spindle")
    span = group(doc, "medspacy_spans")[0]
    for name in ATTRIBUTES:
        with pytest.raises(AttributeError, match="read-only"):
            setattr(ext(span), name, 0.5)


def test_semtypes_is_a_tuple_equal_to_categories() -> None:
    doc = pipeline({"sources": {"synthetic": rrf()}})("amber spindle")
    for span in group(doc, "medspacy_spans"):
        assert isinstance(ext(span).semtypes, tuple)
        assert ext(span).semtypes == ext(span).categories


def test_spans_from_elsewhere_read_defaults() -> None:
    # No shared mutable default: other spans read medspaCy's -1.0 similarity and None.
    nlp = pipeline({"sources": {"synthetic": rrf()}})
    doc = nlp("amber spindle")
    foreign = Span(doc, 0, 2, label="C9000002")
    assert ext(foreign).similarity == -1.0
    assert [getattr(ext(foreign), n) for n in ATTRIBUTES[1:]] == [None] * (len(ATTRIBUTES) - 1)
    for name in ATTRIBUTES:
        default, method, getter, setter = cast(
            tuple[object, object, object, object], Span.get_extension(name)
        )
        assert (default, method) == (None, None)
        assert getter is not None
        assert setter is not None


def test_values_survive_docbin_and_doc_bytes(other: tuple[Path, Path]) -> None:
    # Q21: the stored match data is plain, so DocBin and Doc.to_bytes keep every span's values.
    nlp = pipeline(two_sources(other))
    ents_nlp = pipeline(two_sources(other, result_type="ents"))
    docs = [nlp(TEXT), nlp("amber spindle"), ents_nlp(TEXT)]
    before = [
        (
            span_rows(group(d, "medspacy_spans") if "medspacy_spans" in group_names(d) else []),
            span_rows(list(d.ents)),
        )
        for d in docs
    ]
    data = DocBin(store_user_data=True, docs=docs).to_bytes()
    loaded = list(DocBin().from_bytes(data).get_docs(nlp.vocab))
    assert [
        (
            span_rows(group(d, "medspacy_spans") if "medspacy_spans" in group_names(d) else []),
            span_rows(list(d.ents)),
        )
        for d in loaded
    ] == before
    copies = [Doc(nlp.vocab).from_bytes(d.to_bytes()) for d in docs]
    assert [
        (
            span_rows(group(d, "medspacy_spans") if "medspacy_spans" in group_names(d) else []),
            span_rows(list(d.ents)),
        )
        for d in copies
    ] == before


def test_values_move_with_span_as_doc() -> None:
    doc = pipeline({"sources": {"synthetic": rrf()}})("zebra zebra amber spindle")
    sub = doc[2:4].as_doc(copy_user_data=True)
    span = Span(sub, 0, 2, label="C9000002", span_id="synthetic")
    assert ext(span).similarity == 1.0
    assert ext(span).categories == ("T902", "T920")


# ---------------------------------------------------------------------------------------------
# Config (§2).


def test_rank_by_similarity_is_a_source_setting() -> None:
    # D12 item 5: the source table passes rank_by_similarity to Source; it defaults to True.
    def order(source: dict[str, object]) -> list[str]:
        nlp = pipeline({"sources": {"synthetic": source}})
        return [s.label_ for s in group(nlp("drovex"), "medspacy_spans")]

    default = order(rrf(threshold=0.6))
    on = order(rrf(threshold=0.6, rank_by_similarity=True))
    off = order(rrf(threshold=0.6, rank_by_similarity=False))
    assert default == on == ["C9000014", "C9000012", "C9000013"]
    assert off == ["C9000012", "C9000014", "C9000013"]


def test_every_setting_reaches_the_extractor() -> None:
    nlp = pipeline(
        {
            "sources": {
                "synthetic": rrf(
                    threshold=0.9,
                    similarity_name="dice",
                    window=3,
                    min_match_length=2,
                    overlapping_criteria="length",
                    accepted_semtypes=["T901"],
                    keep_uppercase=True,
                    language="ENG",
                    lowercase=False,
                    normalize_unicode=False,
                )
            },
            "result_type": "group",
            "span_group_name": "found",
            "cross_source": "length",
            "best_match": False,
            "ignore_syntax": True,
            "use_spacy_stopwords": False,
            "stopwords": ["the"],
            "stop_at_invalid_middle": False,
            "overwrite_ents": False,
        }
    )
    doc = nlp("amber spindle and Amber spindle")
    vocabulary = Vocabulary.from_rrf(CONSO, STY)
    source = Source(
        vocabulary,
        "synthetic",
        threshold=0.9,
        similarity_name="dice",
        window=3,
        min_match_length=2,
        overlapping_criteria="length",
        accepted_semtypes=["T901"],
        keep_uppercase=True,
    )
    expected = Extractor(
        [source], stopwords=["the"], cross_source="length", stop_at_invalid_middle=False
    ).match(doc.text, best_match=False, ignore_syntax=True)
    found = list(group(doc, "found"))
    assert {s.label_ for s in found} == {"C9000001"}
    assert [(s.start_char, s.end_char, s.label_, ext(s).similarity) for s in found] == [
        (e.start, e.end, e.concept_id, e.similarity) for g in expected for e in g
    ]


def expect_error(config: dict[str, Any], match: str) -> None:
    with pytest.raises(Exception, match=match) as info:
        pipeline(config)
    assert SECRET not in str(info.value)


def test_invalid_configs_name_the_key(tmp_path: Path) -> None:
    index = str(tmp_path / "missing.mantis")
    expect_error({}, "exactly one of")
    expect_error(
        {
            "sources": {"s": rrf()},
            "extractor": {"@misc": "mantis_test.make_extractor.v1", "threshold": 0.7},
        },
        "exactly one of",
    )
    expect_error({"sources": {"s": rrf()}, "result_type": "spans"}, "result_type")
    expect_error({"sources": {"s": rrf()}, "cross_source": "best"}, "cross_source")
    expect_error({"sources": {"s": rrf()}, "span_group_name": ""}, "span_group_name")
    expect_error({"sources": {"s": rrf(colour="red")}}, "unknown setting 'colour'")
    expect_error({"sources": {"s": {"index": index, "mrconso": str(CONSO)}}}, "'mrconso'")
    expect_error({"sources": {"s": {"index": index, "prefix_filter": False}}}, "'prefix_filter'")
    expect_error({"sources": {"s": {"mrconso": str(CONSO)}}}, "go together")
    expect_error({"sources": {"s": rrf(validate=True)}}, "'validate'")
    expect_error({"sources": {"s": {"threshold": 0.5}}}, "give 'index'")
    expect_error({"sources": {"s": rrf()}, "colour": "red"}, "colour")
    expect_error({"sources": {"s": rrf(threshold=7.0)}}, "threshold")


def test_relative_index_paths_resolve_against_cwd(
    synthetic_index: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(synthetic_index.parent)
    nlp = pipeline({"sources": {"s": {"index": synthetic_index.name}}})
    assert labels(nlp, "amber spindle")


def test_prefix_filter_is_a_build_setting_of_rrf_sources() -> None:
    # M11: the core's default, the same matches either way, and no sharing between the two.
    nlp = pipeline({"sources": {"a": rrf(), "b": rrf(prefix_filter=False), "c": rrf()}})
    loaded = component(nlp)._loaded  # pyright: ignore[reportPrivateUsage]
    assert loaded is not None
    found = {
        name: vocabulary._prefix_filter()  # pyright: ignore[reportPrivateUsage]
        for name, vocabulary in loaded.by_source.items()
    }
    default = _core._DEFAULT_PREFIX_FILTER  # pyright: ignore[reportPrivateUsage]
    assert found == {"a": default, "b": False, "c": default}
    assert loaded.by_source["a"] is loaded.by_source["c"]
    text = "Unfurl amber spindle and cinder whorl."
    with_filter = labels(pipeline({"sources": {"s": rrf()}}), text)
    assert with_filter
    assert labels(pipeline({"sources": {"s": rrf(prefix_filter=False)}}), text) == with_filter


def test_sources_with_the_same_index_share_one_vocabulary(
    synthetic_index: Path, other_index: Path
) -> None:
    # §2: two sources with the same index path share one Vocabulary.
    nlp = pipeline(
        {
            "sources": {
                "a": {"index": str(synthetic_index)},
                "b": {"index": str(synthetic_index), "threshold": 0.9, "validate": True},
                "c": {"index": str(other_index)},
            }
        }
    )
    loaded = component(nlp)._loaded  # pyright: ignore[reportPrivateUsage]
    assert loaded is not None
    assert loaded.by_source["a"] is loaded.by_source["b"]
    assert loaded.by_source["a"] is not loaded.by_source["c"]
    assert component(nlp).source_names == ("a", "b", "c")


@registry.misc("mantis_test.make_extractor.v1")
def make_test_extractor(threshold: float) -> Extractor:
    return Extractor([Source(Vocabulary.from_rrf(CONSO, STY), "registered", threshold=threshold)])


def test_registry_function_extractor() -> None:
    # Q13: a ready-made Extractor through a registered function.
    nlp = pipeline({"extractor": {"@misc": "mantis_test.make_extractor.v1", "threshold": 0.7}})
    doc = nlp("amber spindle")
    assert {ext(s).source for s in group(doc, "medspacy_spans")} == {"registered"}
    # Settings the Extractor already has can't be given again.
    for key, value in (("cross_source", "length"), ("stopwords", ["a"])):
        expect_error(
            {"extractor": {"@misc": "mantis_test.make_extractor.v1", "threshold": 0.7}, key: value},
            f"'{key}' can't be set",
        )
    with pytest.raises(ValueError, match="reload"):
        component(nlp).reload()
    # Pickles through the registry function.
    copy = cast(MantisExtractorComponent, pickle.loads(pickle.dumps(component(nlp))))
    assert copy.source_names == ("registered",)


def test_registry_extractor_must_be_an_extractor() -> None:
    @registry.misc("mantis_test.not_an_extractor.v1")
    def not_an_extractor() -> object:  # pyright: ignore[reportUnusedFunction]
        return "nothing"

    expect_error({"extractor": {"@misc": "mantis_test.not_an_extractor.v1"}}, "must resolve")


# ---------------------------------------------------------------------------------------------
# Pipelines (§5, §7).


def outputs(docs: list[Doc]) -> list[object]:
    return [
        (
            {name: span_rows(group(doc, name)) for name in group_names(doc)},
            span_rows(list(doc.ents)),
        )
        for doc in docs
    ]


def corpus() -> list[str]:
    rng = random.Random(9)
    words = [w for w in WORDS if w.strip()]
    texts = [" ".join(rng.choice(words) for _ in range(rng.randrange(0, 40))) for _ in range(60)]
    return [TEXT, "", *texts]


def order_config(synthetic_index: Path, other_index: Path) -> dict[str, Any]:
    return {
        "sources": {
            "zeta": {"index": str(other_index)},
            "alpha": {"index": str(synthetic_index), "threshold": 0.8},
            "mid": {"index": str(synthetic_index), "similarity_name": "dice"},
        },
        "result_type": "ents",
    }


def test_to_disk_round_trip_keeps_source_order(
    tmp_path: Path, synthetic_index: Path, other_index: Path
) -> None:
    # §2, §7: settings and paths live in config.cfg. Source order is the order of the sources
    # table. From spaCy 3.8.13 (confection 1.3.2) config files keep section order when written
    # and read (Q22); "zeta" is declared before "alpha", so sorting by name would show.
    nlp = pipeline(order_config(synthetic_index, other_index))
    assert component(nlp).source_names == ("zeta", "alpha", "mid")
    text = nlp.config.to_str()
    sections = [
        f"[components.mantis_extractor.sources.{name}]" for name in ("zeta", "alpha", "mid")
    ]
    assert [text.index(section) for section in sections] == sorted(
        text.index(section) for section in sections
    )
    nlp.to_disk(tmp_path / "pipeline")
    assert (tmp_path / "pipeline/mantis_extractor/component.json").exists()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        loaded = spacy.load(tmp_path / "pipeline")
    assert component(loaded).source_names == ("zeta", "alpha", "mid")
    assert outputs(list(loaded.pipe(corpus()))) == outputs(list(nlp.pipe(corpus())))


def test_to_bytes_round_trip(synthetic_index: Path) -> None:
    nlp = pipeline({"sources": {"s": {"index": str(synthetic_index)}, "t": rrf()}})
    state = json.loads(component(nlp).to_bytes())
    assert state["indexes"]["s"]["index"] == str(synthetic_index)
    assert "t" not in state["indexes"]
    assert set(state) == {"indexes"}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        component(nlp).from_bytes(component(nlp).to_bytes())
    nlp2 = pipeline({"sources": {"s": {"index": str(synthetic_index)}, "t": rrf()}})
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        nlp2.from_bytes(nlp.to_bytes())


def test_identity_warning_when_the_index_changed(tmp_path: Path, other: tuple[Path, Path]) -> None:
    # §7, Q15: from_disk warns if a path now holds a different index. Index files aren't copied.
    pointer = tmp_path / "index/v.mantis"
    pointer.parent.mkdir()
    build_index(CONSO, STY, pointer)
    nlp = pipeline({"sources": {"v": {"index": str(pointer)}}})
    nlp.to_disk(tmp_path / "pipeline")
    assert not list((tmp_path / "pipeline").rglob("*.mantis*"))
    build_index(*other, pointer)
    with pytest.warns(UserWarning, match="source 'v'"):
        spacy.load(tmp_path / "pipeline")


def test_pipe_equals_calling_per_doc(other: tuple[Path, Path]) -> None:
    # §5: nlp.pipe with any batch size gives what calling the component per Doc gives.
    for mode in ("group", "ents"):
        nlp = pipeline(two_sources(other, result_type=mode))
        per_doc = outputs([nlp(text) for text in corpus()])
        for batch_size in (1, 3, 1000):
            assert outputs(list(nlp.pipe(corpus(), batch_size=batch_size))) == per_doc


def test_n_process(synthetic_index: Path, other_index: Path) -> None:
    # §5: the component pickles its config, and workers reopen the indexes from their paths.
    nlp = pipeline(
        {"sources": {"s": {"index": str(synthetic_index)}, "o": {"index": str(other_index)}}}
    )
    expected = outputs([nlp(text) for text in corpus()])
    try:
        found = outputs(list(nlp.pipe(corpus(), n_process=2, batch_size=8)))
    except (OSError, PermissionError) as error:  # pragma: no cover - platform specific
        pytest.skip(f"worker processes unavailable: {type(error).__name__}")
    assert found == expected


def test_pickle_round_trip(other: tuple[Path, Path]) -> None:
    nlp = pipeline(two_sources(other, result_type="ents"))
    copy = cast(MantisExtractorComponent, pickle.loads(pickle.dumps(component(nlp))))
    assert copy.source_names == component(nlp).source_names
    doc_a = nlp.make_doc(TEXT)
    doc_b = nlp.make_doc(TEXT)
    assert outputs([component(nlp)(doc_a)]) == outputs([copy(doc_b)])


def test_reload(tmp_path: Path, other: tuple[Path, Path]) -> None:
    # §7: one reload per distinct vocabulary; returns the sources that changed.
    first = tmp_path / "a/first.mantis"
    second = tmp_path / "b/second.mantis"
    first.parent.mkdir()
    second.parent.mkdir()
    build_index(CONSO, STY, first)
    build_index(CONSO, STY, second)
    nlp = pipeline(
        {
            "sources": {
                "x": {"index": str(first)},
                "y": {"index": str(second)},
                "z": {"index": str(first), "threshold": 0.9},
            }
        }
    )
    assert component(nlp).reload() == []
    assert "C9100001" not in labels(nlp, "oakridge")
    build_index(*other, first)
    assert component(nlp).reload() == ["x", "z"]
    assert "C9100001" in labels(nlp, "oakridge")
    assert component(nlp).reload() == []


# ---------------------------------------------------------------------------------------------
# Determinism (R8.6).


def test_output_is_identical_across_runs_and_threads(other: tuple[Path, Path]) -> None:
    nlp = pipeline(two_sources(other))
    expected = outputs([nlp(text) for text in corpus()])
    assert outputs([nlp(text) for text in corpus()]) == expected
    results: list[list[object]] = []

    def work() -> None:
        results.append(outputs(list(nlp.pipe(corpus(), batch_size=7))))

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [expected] * 4


# ---------------------------------------------------------------------------------------------
# Packaging (§6).


def run_python(code: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    return subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, env=env
    )


def test_importing_the_package_does_not_import_spacy() -> None:
    result = run_python(
        "import sys, mantis_extractor; print('spacy' in sys.modules, "
        "'mantis_extractor.spacy_component' in sys.modules)"
    )
    assert result.stdout.split() == ["False", "False"]


def test_entry_point_finds_the_factory_without_an_import() -> None:
    code = (
        "import sys, spacy\n"
        "assert 'mantis_extractor.spacy_component' not in sys.modules\n"
        "nlp = spacy.blank('en')\n"
        f"nlp.add_pipe('mantis_extractor', config={{'sources': {{'s': {rrf()!r}}}}})\n"
        "doc = nlp('amber spindle')\n"
        "print(len(doc.spans['medspacy_spans']) > 0)\n"
    )
    assert run_python(code).stdout.strip() == "True"


# ---------------------------------------------------------------------------------------------
# medspaCy's own QuickUMLS tests, ported to synthetic vocabularies (§8).


def test_ported_typo_with_threshold_one_gives_nothing() -> None:
    # medspaCy: a misspelled term gives no entity at threshold 1.0, and does at a lower one.
    strict = pipeline({"sources": {"synthetic": rrf(threshold=1.0)}, "result_type": "ents"})
    loose = pipeline({"sources": {"synthetic": rrf(threshold=0.5)}, "result_type": "ents"})
    assert len(strict("cinder whorx").ents) == 0
    assert [e.label_ for e in loose("cinder whorx").ents] == ["C9000001"]


def test_ported_match_sets_similarity_and_concept_id() -> None:
    nlp = pipeline({"sources": {"synthetic": rrf(threshold=1.0)}, "result_type": "ents"})
    ents = list(nlp("Unfurl amber spindle.").ents)
    assert len(ents) == 1
    assert ext(ents[0]).similarity == 1.0
    assert ents[0].label_ == "C9000002" == ext(ents[0]).concept_id


def test_ported_span_group_output() -> None:
    nlp = pipeline({"sources": {"synthetic": rrf(threshold=1.0)}, "span_group_name": "my_group"})
    doc = nlp("Unfurl amber spindle.")
    assert len(doc.ents) == 0
    assert {s.label_ for s in group(doc, "my_group")} == {"C9000001", "C9000002"}


def test_error_messages_contain_no_text(synthetic_index: Path) -> None:
    # R12.2, as in M4: a recognizable word in the text never appears in errors or warnings.
    nlp = pipeline({"sources": {"s": {"index": str(synthetic_index)}}})
    pipe = nlp.get_pipe("mantis_extractor")
    doc = nlp.make_doc(f"{SECRET} amber spindle")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        pipe(doc)
    assert all(SECRET not in str(w.message) for w in caught)


def test_a_source_without_a_threshold_uses_the_default_09() -> None:
    # D12 item 6: "spindles" against "spindle" scores 0.833, kept at QuickUMLS's 0.7 only.
    def labels(settings: dict[str, object]) -> list[str]:
        nlp = pipeline({"sources": {"umls": rrf() | settings}, "result_type": "ents"})
        return [span.label_ for span in nlp("Unfurl amber spindles.").ents]

    assert "C9000003" in labels({"threshold": 0.7})
    assert "C9000003" not in labels({})
