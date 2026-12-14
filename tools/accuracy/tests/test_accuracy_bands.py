"""bands.py (task M10b, Part A): precision by similarity band, on hand-written runs."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bands import band_of, by_band


def test_band_edges() -> None:
    assert band_of(0.7) == "[0.7, 0.8)"
    assert band_of(0.79999) == "[0.7, 0.8)"
    assert band_of(0.8) == "[0.8, 0.9)"
    assert band_of(0.95) == "[0.9, 1)"
    assert band_of(1.0) == "1.0"
    assert band_of(0.5) is None


def test_by_band_counts_exact_matches_once_and_drops_set_aside_spans() -> None:
    run = {
        "documents": [
            {
                "pmid": "1",
                "groups": [
                    [0, 5, [["C9000001", 1.0, 1]]],  # exact
                    [10, 15, [["C9000002", 0.75, 0], ["C9000003", 0.7, 1]]],  # wrong concept
                    [20, 25, [["C9000004", 0.85, 0]]],  # exact
                    [30, 35, [["C9000005", 0.75, 0]]],  # at a set-aside span: dropped
                ],
            },
            {"pmid": "2", "groups": [[0, 5, [["C9000001", 1.0, 1]]]]},  # not in the split
        ]
    }
    gold = {
        "1": [
            [0, 5, "C9000001", None],
            [10, 15, "C9000003", None],
            [20, 25, "C9000004", None],
            [30, 35, None, "deleted"],
        ]
    }
    counts = by_band(run, gold, ["1"])
    assert counts["1.0"] == {"predicted": 1, "exact": 1}
    assert counts["[0.7, 0.8)"] == {"predicted": 1}
    assert counts["[0.8, 0.9)"] == {"predicted": 1, "exact": 1}
    assert counts["[0.9, 1)"] == {}
