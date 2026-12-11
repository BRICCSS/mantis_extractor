"""Scoring (M7 step 4) on hand-built gold and predictions with made-up IDs."""

import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from score import exact_tp, overlap_tp, prf, remove_set_aside, score

A, B, C = "C9000001", "C9000002", "C9000003"


def test_prf() -> None:
    assert prf(2, 4, 8) == {
        "tp": 2,
        "predicted": 4,
        "gold": 8,
        "precision": 0.5,
        "recall": 0.25,
        "f1": pytest.approx(1 / 3),
    }
    assert prf(0, 0, 0)["f1"] == pytest.approx(0.0)


def test_exact() -> None:
    gold = [(0, 5, A), (6, 10, B), (6, 10, B)]
    pred = [(0, 5, A), (6, 10, B), (6, 11, B), (0, 5, B)]
    # (6, 10, B) twice in gold but once predicted: one match. Different end or CUI: none.
    assert exact_tp(gold, pred) == len([(0, 5, A), (6, 10, B)])


def test_overlap_matches_each_side_at_most_once() -> None:
    cases = [
        # Two gold mentions overlap one prediction: only the first gold mention (by start) gets it.
        ([(0, 5, A), (3, 8, A)], [(2, 6, A)], 1),
        # One gold mention overlaps two predictions: it takes one; the other stays unmatched.
        ([(0, 10, A)], [(0, 3, A), (5, 9, A)], 1),
        # Touching spans don't overlap ([0, 5) and [5, 9)); the CUI must match.
        ([(0, 5, A)], [(5, 9, A), (0, 5, B)], 0),
        # Greedy by start, then end: gold (0, 4) takes pred (2, 6); gold (5, 9) takes (6, 9).
        ([(5, 9, A), (0, 4, A)], [(6, 9, A), (2, 6, A)], 2),
        # Identical predictions are distinct: two gold mentions match two copies.
        ([(0, 5, A), (1, 4, A)], [(0, 5, A), (0, 5, A)], 2),
    ]
    assert [overlap_tp(gold, pred) for gold, pred, _ in cases] == [tp for _, _, tp in cases]


def test_set_aside_gold_and_predictions_at_its_span() -> None:
    gold = [[0, 5, A, None], [6, 10, None, "deleted"], [11, 15, B, None]]
    pred = [(0, 5, A), (6, 10, C), (6, 10, A), (7, 10, C)]
    kept, left, dropped = remove_set_aside(gold, pred)
    assert kept == [(0, 5, A), (11, 15, B)]
    # Only exactly the set-aside span is dropped, whatever the predicted CUI.
    assert (left, dropped) == ([(0, 5, A), (7, 10, C)], 2)


def test_score_three_ways() -> None:
    gold = {
        "1": [[0, 5, A, None], [10, 20, B, None], [30, 35, None, "split"]],
        "2": [[0, 5, C, None]],
    }
    pred = {
        "1": [(0, 5, A), (12, 18, B), (30, 35, C), (40, 45, C)],
        "2": [(0, 4, A)],
    }
    result = score(gold, pred, ["1", "2"])
    # (30, 35, C) is at the set-aside span.
    assert (result["documents"], result["dropped"]) == (2, 1)
    # Predictions left: (0,5,A), (12,18,B), (40,45,C), (0,4,A). Gold: 3 mentions.
    assert (result["exact"]["tp"], result["exact"]["predicted"], result["exact"]["gold"]) == (
        1,
        4,
        3,
    )
    assert (result["overlap"]["tp"], result["overlap"]["predicted"]) == (2, 4)
    # Documents: {A, B} vs {A, B, C}; {C} vs {A}.
    doc = result["document"]
    assert (doc["tp"], doc["predicted"], doc["gold"]) == (2, 4, 3)
    # A document with no predictions still counts its gold.
    assert score(gold, {}, ["2"])["exact"]["gold"] == 1


def test_score_ignores_prediction_order() -> None:
    gold = {"1": [[0, 5, A, None], [3, 9, A, None], [10, 20, B, None], [21, 25, None, "deleted"]]}
    pred = [(0, 4, A), (2, 8, A), (4, 9, A), (10, 20, B), (21, 25, B), (0, 5, C)]
    expected = score(gold, {"1": pred}, ["1"])
    rng = random.Random(7)
    for _ in range(20):
        shuffled = pred[:]
        rng.shuffle(shuffled)
        assert score(gold, {"1": shuffled}, ["1"]) == expected
