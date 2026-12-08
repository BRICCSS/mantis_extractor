"""Tests for the M3.5 metrics on tiny hand-made tokenizations (no spaCy, no Rust)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from analyze import (
    agreement,
    classify,
    compare_groups,
    disagreements,
    gold_alignment,
    gold_recall,
    groups,
)

TEXT = "IL-6 rose (3.5 mg/dL)."
# spaCy-like: keeps IL-6 and 3.5, splits brackets, slash kept, final period split.
REF = [(0, 4), (5, 9), (10, 11), (11, 14), (15, 20), (20, 21), (21, 22)]
# Candidate: splits the hyphen and the slash, otherwise the same.
CAND = [
    (0, 2),
    (2, 3),
    (3, 4),
    (5, 9),
    (10, 11),
    (11, 14),
    (15, 17),
    (17, 18),
    (18, 20),
    (20, 21),
    (21, 22),
]


def test_agreement_counts_tokens_and_boundaries() -> None:
    a = agreement({"d": TEXT}, {"d": REF}, {"d": CAND})
    assert a["exact_tokens"] == len(REF) - 2
    assert a["exact_token_recall"] == pytest.approx(5 / 7)
    # Four extra internal cuts (2, 3, 17, 18); every spaCy boundary is kept.
    assert a["boundary_recall"] == 1
    assert a["cand_internal"] - a["common_internal"] == len([2, 3, 17, 18])
    assert a["internal_recall"] == 1


def test_gold_alignment_needs_both_ends() -> None:
    gold = {"d": [[0, 4], [15, 20], [0, 2]]}
    assert gold_alignment(gold, {"d": REF})["aligned"] == len([[0, 4], [15, 20]])
    cand = gold_alignment(gold, {"d": CAND})
    assert cand["aligned"] == len([[0, 4], [15, 20], [0, 2]])
    assert cand["start_share"] == 1


@pytest.mark.parametrize(
    ("chunk", "cut", "label"),
    [
        ("IL-6", 2, "hyphen or dash, between letter and digit"),
        ("mg/dL", 2, "slash, between letters"),
        ("(3.5", 1, "parenthesis or bracket, at chunk edge"),
        ("3.5", 1, "decimal point"),
        ("e.g.", 3, "abbreviation with periods"),
        ("rose.", 4, "final period"),
        ("1,000", 1, "comma between digits"),
        ("5%", 1, "percent, degree or unit sign"),
        ("IL6", 2, "letter-digit transition"),
        ("TNF\u03b1", 3, "Greek letter"),
        ("Crohn's", 5, "apostrophe, between letters"),
        ("a+b", 1, "math or comparison symbol, between letters"),
        ("Na+]", 2, "math or comparison symbol, next to punctuation"),
        ("(-)-x", 2, "hyphen or dash, next to punctuation"),
        ("-making", 1, "hyphen or dash, at chunk edge"),
        ("1:1", 1, "colon or semicolon, between digits"),
        ("x\u00aey", 1, "other symbol (So)"),
    ],
)
def test_classify_labels_the_characters_around_a_cut(chunk: str, cut: int, label: str) -> None:
    assert classify(chunk, cut) == label


def test_disagreements_count_each_differing_boundary() -> None:
    d = disagreements({"d": TEXT}, {"d": REF}, {"d": CAND})
    assert d["chunks"] == len(TEXT.split())
    assert d["chunks_differing"] == len(["IL-6", "mg/dL)."])
    by_label = {c["category"]: c["boundaries"] for c in d["categories"]}
    assert by_label == {
        "hyphen or dash, between letter and digit: candidate splits": 2,
        "slash, between letters: candidate splits": 2,
    }
    assert d["categories"][0]["examples"] == ["`IL-6`: spaCy `IL-6`, candidate `IL|-|6`"]


def test_groups_compare_on_span_and_concept_set() -> None:
    entry = {"start": 0, "end": 4, "cui": "C9000001"}
    ref = groups({"d": [[entry, entry | {"cui": "C9000002"}], [entry | {"start": 5, "end": 9}]]})
    cand = groups({"d": [[entry], [entry | {"start": 10, "end": 14}]]})
    assert compare_groups(ref, cand) == {
        "reference_groups": 2,
        "candidate_groups": 2,
        "equal_groups": 0,
        "shared_spans_different_concepts": 1,
        "spans_only_reference": 1,
        "spans_only_candidate": 1,
    }
    recall = gold_recall({"d": [[0, 4, "C9000002"], [10, 14, "C9000001"]]}, ref)
    assert (recall["recalled"], recall["mentions"]) == (1, 2)
