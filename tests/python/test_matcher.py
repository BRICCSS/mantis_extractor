"""Exercise the public Python API against the shared synthetic RRF vocabulary."""

import inspect
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from math import sqrt
from pathlib import Path
from typing import Literal

import pytest

from speed_metal_oxide import (
    ConceptMatch,
    Matcher,
    Source,
    Vocabulary,
    _core,
    build_index,
    build_index_from_mapping,
)

FIXTURES = Path(__file__).resolve().parents[2] / "crates/core/tests/fixtures/synthetic"
CONSO = FIXTURES / "MRCONSO.RRF"
STY = FIXTURES / "MRSTY.RRF"
DEFAULT_THRESHOLD = 0.9


@pytest.fixture(scope="module")
def matcher() -> Matcher:
    return Matcher.from_rrf(CONSO, STY)


def ids(groups: list[list[ConceptMatch]]) -> list[list[str]]:
    return [[entry.concept_id for entry in group] for group in groups]


def test_groups_and_quickumls_dict(matcher: Matcher) -> None:
    # §§1,6-7: first preference wins, and the preferred concept leads the group.
    groups = matcher.match("Unfurl amber spindle.")
    assert ids(groups) == [["C9000002", "C9000001"]]
    first, second = groups[0]
    assert first.preferred is True
    assert second.preferred is False
    assert first.categories == ("T902", "T920")
    assert second.semtypes == second.categories == ("T901", "T920")
    for entry in groups[0]:
        result = entry.to_dict()
        assert result == {
            "start": 7,
            "end": 20,
            "ngram": "amber spindle",
            "term": "amber spindle",
            "cui": entry.concept_id,
            "similarity": 1.0,
            "semtypes": set(entry.categories),
            "preferred": int(entry.preferred),
        }
        assert {key: type(value) for key, value in result.items()} == {
            "start": int,
            "end": int,
            "ngram": str,
            "term": str,
            "cui": str,
            "similarity": float,
            "semtypes": set,
            "preferred": int,
        }
    with pytest.raises(AttributeError):
        first.start = 0  # pyright: ignore[reportAttributeAccessIssue]
    with pytest.raises(AttributeError):
        matcher.extra = 0  # pyright: ignore[reportAttributeAccessIssue]


def test_categories_synonyms_and_language(matcher: Matcher) -> None:
    # §§1,6: language at build time, any accepted category at match time.
    text = "amber spindle"
    assert ids(matcher.match(text, accepted_categories=iter(["T901"]))) == [["C9000001"]]
    assert ids(matcher.match(text, accepted_semtypes={"T901"})) == [["C9000001"]]
    assert matcher.match(text, accepted_categories=[]) == []
    with pytest.raises(ValueError, match="accepted_categories"):
        matcher.match(text, accepted_categories=[], accepted_semtypes=[])
    assert ids(matcher.match("cinder whorl", threshold=1)) == [["C9000001"]]
    assert matcher.match("voile nacré", threshold=1) == []
    french = Matcher.from_rrf(str(CONSO), str(STY), language="FRA")
    assert ids(french.match("voile nacré", threshold=1)) == [["C9000010"]]


@pytest.mark.parametrize(
    ("measure", "threshold", "score"),
    [
        ("jaccard", 0.75, 1.0),
        ("dice", 6 / 7, 1.0),
        ("cosine", 3 / sqrt(12), 1.0),
        ("overlap", 1.0, 2.0),
    ],
)
def test_retrieval_and_rescoring(
    matcher: Matcher,
    measure: Literal["jaccard", "dice", "cosine", "overlap"],
    threshold: float,
    score: float,
) -> None:
    # §§2-3,6: retrieval counts repeats, reporting uses sets and raw overlap.
    [group] = matcher.match(
        "zzzzy", similarity_name=measure, threshold=threshold, accepted_categories=["T909"]
    )
    [entry] = group
    assert (entry.concept_id, entry.term, entry.similarity) == ("C9000009", "zzzzzy", score)
    if threshold < 1:
        assert (
            matcher.match(
                "zzzzy",
                similarity_name=measure,
                threshold=threshold + 1e-8,
                accepted_categories=["T909"],
            )
            == []
        )


def test_reported_score_below_threshold(matcher: Matcher) -> None:
    # §§2-3,6: only retrieval applies the threshold. Zero rescored results drop out.
    [[entry]] = matcher.match("zzzzzx", threshold=0.6, accepted_categories=["T909"])
    assert entry.similarity == 1 / 3
    assert matcher.match("QQQQ", threshold=0) == []


def test_candidates_exactly_at_the_threshold_are_kept(matcher: Matcher) -> None:
    # D12 item 4: Jaccard exactly 0.9 (18 shared trigrams, union 20). QuickUMLS's SimString
    # drops such candidates through floating-point rounding; this matcher keeps them.
    text = "amber (whorl) spindlx"

    def found(threshold: float) -> list[tuple[int, int, str, float]]:
        groups = matcher.match(
            text, threshold=threshold, best_match=False, accepted_categories=["T918"]
        )
        return [(e.start, e.end, e.concept_id, e.similarity) for g in groups for e in g]

    assert found(0.9) == [(0, 21, "C9000018", 0.9)]
    assert found(0.9 + 1e-9) == []


def test_character_offsets_and_window(matcher: Matcher) -> None:
    # §§4-5: window counts tokens, minimum length and reported offsets count characters.
    assert matcher.match("éé", threshold=1) == []
    assert matcher.match("amber spindle", threshold=1, window=1, accepted_categories=["T920"]) == []
    text = "é猫😀 éé"
    [[entry]] = matcher.match(text, threshold=1, min_match_length=2, accepted_categories=["T907"])
    assert (entry.start, entry.end) == (4, 6)
    assert text[entry.start : entry.end] == entry.text == "éé"
    assert entry.term == "e\u0301e\u0301"


def test_normalization(matcher: Matcher) -> None:
    # §§1,4: preserve uppercase only on a case-sensitive index, normalize both sides.
    assert matcher.match("ZVK", threshold=1) == []
    assert ids(matcher.match("ZVK", threshold=1, keep_uppercase=True)) == [["C9000008"]]
    folded = Matcher.from_rrf(CONSO, STY, lowercase=True, normalize_unicode=True)
    groups = folded.match("ÉÉ ZVK", threshold=1, min_match_length=2)
    assert [(e.term, e.text) for group in groups for e in group] == [("zvk", "ZVK"), ("ee", "ÉÉ")]
    with pytest.raises(ValueError, match="keep_uppercase"):
        folded.match("", keep_uppercase=True)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("no spindle", [["C9000004"]]),
        ("the spindle", [["C9000015"]]),
        ("spindle of", []),
    ],
)
def test_stopwords(matcher: Matcher, text: str, expected: list[list[str]]) -> None:
    # §5a: compensate for ordinary stopword starts and exclude stopword ends.
    assert (
        ids(
            matcher.match(
                text,
                threshold=1,
                stopwords=iter(["no", "the", "of"]),
                accepted_categories=["T904", "T905", "T915"],
            )
        )
        == expected
    )


def test_empty_stopwords_preserve_tokens(matcher: Matcher) -> None:
    # §5a: only an exact stopword can exclude the final token of a span.
    text = "spindle of"
    assert ids(matcher.match(text, threshold=1, stopwords=[""])) == [["C9000005"]]
    assert ids(matcher.match(text, threshold=1, stopwords=["", "of"])) == [["C9000003"]]


@pytest.mark.parametrize(
    ("text", "ignore_syntax", "expected"),
    [
        ("spindle of", True, [["C9000005"]]),
        ("amber-spindle", False, [["C9000006"]]),
        ("amber (whorl) spindle", False, [["C9000018"]]),
        ("spindle, whorl", False, []),
        ("(whorl)", False, []),
        ("(whorl)", True, [["C9000017"]]),
    ],
)
def test_syntax_rules(
    matcher: Matcher, text: str, ignore_syntax: bool, expected: list[list[str]]
) -> None:
    # §5a-b: dash/brackets may be internal. Bypassing syntax admits otherwise excluded spans.
    assert (
        ids(
            matcher.match(
                text,
                threshold=1,
                stopwords=["of"],
                ignore_syntax=ignore_syntax,
                accepted_categories=["T905", "T906", "T916", "T917", "T918"],
            )
        )
        == expected
    )


def test_synonym_and_group_priorities(matcher: Matcher) -> None:
    # §6, QuickUMLS order (rank_by_similarity off): preference breaks synonym ties and adds to
    # score for ordering concepts.
    [group] = matcher.match("drovex", threshold=0.6, rank_by_similarity=False)
    assert [(e.concept_id, e.term) for e in group] == [
        ("C9000012", "drovec"),
        ("C9000014", "drovex"),
        ("C9000013", "drovea"),
    ]
    [group] = matcher.match("droveb", threshold=0.6, rank_by_similarity=False)
    assert ids([group]) == [["C9000012", "C9000013", "C9000014"]]
    assert (group[0].term, group[0].preferred) == ("droveb", False)


def test_similarity_first_order_is_the_default(matcher: Matcher) -> None:
    # D12 item 5: by default the exact term leads; preference only breaks equal similarities.
    expected = [("C9000014", "drovex"), ("C9000012", "drovec"), ("C9000013", "drovea")]
    for [group] in (
        matcher.match("drovex", threshold=0.6),
        matcher.match("drovex", threshold=0.6, rank_by_similarity=True),
    ):
        assert [(e.concept_id, e.term) for e in group] == expected


def test_overlap_resolution(matcher: Matcher) -> None:
    # §§6-7: score favors the short exact match, length the longer fuzzy match.
    text = "amber spindlx"
    categories = ["T920", "T911"]
    groups = matcher.match(text, threshold=0.8, best_match=False, accepted_categories=categories)
    assert ids(groups) == [["C9000011"], ["C9000002", "C9000001"]]
    assert groups[1][0].similarity == 10 / 12
    assert ids(matcher.match(text, threshold=0.8, accepted_categories=categories)) == ids(
        groups[:1]
    )
    assert ids(
        matcher.match(
            text, threshold=0.8, accepted_categories=categories, overlapping_criteria="length"
        )
    ) == ids(groups[1:])


def test_invalid_options_hide_values(matcher: Matcher) -> None:
    secret = "private-value"

    def bad_filter() -> Iterator[str]:
        yield "T901"
        raise ValueError(secret)

    with pytest.raises(ValueError, match="iterables of strings") as exc:
        matcher.match(secret, accepted_categories=bad_filter())
    assert secret not in str(exc.value)
    with pytest.raises(ValueError, match="similarity") as exc:
        matcher.match(secret, similarity_name=secret)  # pyright: ignore[reportArgumentType]
    assert secret not in str(exc.value)
    with pytest.raises(ValueError, match="overlapping_criteria") as exc:
        matcher.match(secret, overlapping_criteria=secret)  # pyright: ignore[reportArgumentType]
    assert secret not in str(exc.value)
    for threshold in (-0.1, 1.1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="threshold"):
            matcher.match(secret, threshold=threshold)
    with pytest.raises(ValueError, match="nonnegative"):
        matcher.match(secret, window=-1)
    with pytest.raises(ValueError, match="nonnegative"):
        matcher.match(secret, min_match_length=1 << 100)


def test_rrf_errors_name_file_and_line(tmp_path: Path) -> None:
    # §1 and R12.2: row diagnostics identify the location and keep vocabulary data private.
    path = tmp_path / "sample.rrf"
    with pytest.raises(OSError, match=path.name):
        Matcher.from_rrf(path, STY)
    with pytest.raises(OSError, match=tmp_path.name):
        Matcher.from_rrf(CONSO, tmp_path)
    for row in (b"private-term", b"private-term\xff"):
        path.write_bytes(b"C9000001|T901|||||\n" + row)
        with pytest.raises(ValueError, match=r"sample\.rrf.*MRSTY.*line 2") as exc:
            Matcher.from_rrf(CONSO, path)
        assert "private-term" not in str(exc.value)
    path.write_text("private-term", encoding="utf-8")
    with pytest.raises(ValueError, match=r"sample\.rrf.*MRCONSO.*line 1") as exc:
        Matcher.from_rrf(path, STY)
    assert "private-term" not in str(exc.value)


def test_shared_matcher_across_threads(matcher: Matcher) -> None:
    # §§6-7 and R8.6: thread scheduling preserves entries, ordering and offsets.
    def match(text: str) -> list[list[dict[str, object]]]:
        return [[entry.to_dict() for entry in group] for group in matcher.match(text)]

    texts = ["😀 amber spindle", "drovex", "é猫 cinder whorl", "no hits"] * 12
    expected = [match(text) for text in texts]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(match, texts)) == expected


INVISIBLE = [
    "\u200b",
    "\u200c",
    "\u200d",
    "\u200e",
    "\u200f",
    "\u2060",
    "\ufeff",
    "\u00ad",
    "\u061c",
]


@pytest.mark.parametrize("mark", INVISIBLE)
@pytest.mark.parametrize("best_match", [True, False])
def test_offsets_slice_to_text_after_invisible_characters(
    matcher: Matcher, mark: str, best_match: bool
) -> None:
    # Offsets are Python string indices and must give back each entry's text, also when a
    # span starts with an invisible format character after a space (found in MedMentions, M7).
    for text in (
        f"a {mark}spindle b",
        f"a  {mark}spindle b",
        f"{mark}spindle b",
        f"a,{mark}spindle b",
        f"a {mark}amber spindle b",
        f"a spindle{mark} b",
    ):
        for group in matcher.match(text, threshold=0.7, best_match=best_match):
            for entry in group:
                assert text[entry.start : entry.end] == entry.text, (text, entry.start)


def test_span_after_space_and_mark_starts_at_the_mark(matcher: Matcher) -> None:
    text = "a \u200espindle b"
    groups = matcher.match(text, threshold=0.7, best_match=False, accepted_categories=["T903"])
    spans = sorted((g[0].start, g[0].end, g[0].text) for g in groups)
    assert spans == [(2, 10, "\u200espindle"), (3, 10, "spindle"), (3, 12, "spindle b")]


def test_default_threshold_is_the_cores_in_every_python_interface() -> None:
    # D12 item 6: the default is 0.9, not QuickUMLS's 0.7. The signatures repeat the core's
    # value, so this fails if one of them drifts.
    core = _core._DEFAULT_THRESHOLD  # pyright: ignore[reportPrivateUsage]
    assert core == DEFAULT_THRESHOLD
    for signature in (inspect.signature(Matcher.match), inspect.signature(Source)):
        assert signature.parameters["threshold"].default == core


def test_default_prefix_filter_is_the_cores_in_every_python_interface() -> None:
    # M11: the signatures repeat the core's value, so this fails if one of them drifts.
    core = _core._DEFAULT_PREFIX_FILTER  # pyright: ignore[reportPrivateUsage]
    assert core is True
    for function in (
        Matcher.from_rrf,
        Matcher.from_mapping,
        Vocabulary.from_rrf,
        Vocabulary.from_mapping,
        build_index,
        build_index_from_mapping,
    ):
        assert inspect.signature(function).parameters["prefix_filter"].default is core


def test_default_threshold_drops_a_match_that_07_keeps(matcher: Matcher) -> None:
    # D12 item 6: "spindles" against "spindle" scores 0.833, kept at QuickUMLS's 0.7 only.
    text = "Unfurl amber spindles."
    assert "C9000003" in [e.concept_id for g in matcher.match(text, threshold=0.7) for e in g]
    assert "C9000003" not in [e.concept_id for g in matcher.match(text) for e in g]
