"""Offline tests for tools/mimic/matches.py (task M10b, Part A), on synthetic data only.

Made-up notes and the synthetic RRF fixture (concepts C9000001-C9000020), as test_run.py.

    uv run pytest tools/mimic/tests
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

import mantis_extractor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matches
import run

FIXTURES = run.ROOT / "crates/core/tests/fixtures/synthetic"
SECRET = "Zyxwvut"  # context only: never next to a concept, so only review.md may show it
NOTES = {
    "discharge": [
        f"{SECRET} said nothing. amber spindles seen.",
        "cinder whorls and amber spindle.",
        "spindle only.",
    ],
    "radiology": [f"amber spindles again. {SECRET}.", "no findings."],
}
LOW = 0.7
HIGH = 1.0


@pytest.fixture(scope="module")
def setup(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    folder = tmp_path_factory.mktemp("m10b")
    index = folder / "synthetic.mantis"
    mantis_extractor.build_index(
        FIXTURES / "MRCONSO.RRF", FIXTURES / "MRSTY.RRF", index, lowercase=True
    )
    work = folder / "work"
    for file, texts in NOTES.items():
        run.write_json(
            work / "samples" / f"{matches.SAMPLE}-{file}.json.gz",
            [[row, text] for row, text in enumerate(texts)],
            compress=True,
        )
    out = folder / "out"
    config: dict[str, Any] = {
        "engine": "mantis",
        "base": "blank",
        "index": str(index),
        "stopwords": [],
        "affinity": None,
        "compat": False,
    }
    for threshold in (LOW, HIGH):
        matches.collect(work, out, config | {"threshold": threshold})
    return {"work": work, "out": out}


def test_collect_saves_every_match_with_its_attributes(setup: dict[str, Any]) -> None:
    data = run.read_json(matches.matches_path(setup["out"], LOW))
    assert data["notes"] == {file: len(texts) for file, texts in NOTES.items()}
    found = data["files"]["discharge"]
    assert found, "the synthetic notes should match something"
    for pos, start, end, cui, similarity, term, _, string in found:
        assert NOTES["discharge"][pos][start:end] == string
        assert cui.startswith("C9")
        assert LOW <= similarity <= 1.0
        assert term


def test_a_higher_threshold_keeps_no_more_matches(setup: dict[str, Any]) -> None:
    runs = matches.load(setup["out"])
    for file in run.FILES:
        assert len(runs[HIGH]["files"][file]) <= len(runs[LOW]["files"][file])
        assert all(m[4] == 1.0 for m in runs[HIGH]["files"][file])


def test_rank_end_to_end_keeps_context_out_of_the_agent_files(setup: dict[str, Any]) -> None:
    summary = matches.rank_all(setup["work"], setup["out"], None)
    assert summary["thresholds"] == [LOW, HIGH]
    for name in ("candidates.md", "candidates.json", "shares.json"):
        assert SECRET not in (setup["out"] / name).read_text(encoding="utf-8")
    candidates = run.read_json(setup["out"] / "candidates.json")
    review = (setup["out"] / "review.md").read_text(encoding="utf-8")
    if any(c["count"] for c in candidates):
        assert "[[" in review


def synthetic_runs() -> dict[float, dict[str, Any]]:
    """Two runs: 'abc' at 0.75 three times (one kept at 0.9), 'xyz' at 0.95 once, one exact."""
    low = [
        (0, 0, 3, "C9000001", 0.75, "abcd", ["T001"], "abc"),
        (1, 0, 3, "C9000001", 0.75, "abcd", ["T001"], "abc"),
        (2, 5, 8, "C9000001", 0.75, "abcd", ["T001"], "abd"),
        (2, 10, 13, "C9000002", 0.95, "xyz term", ["T002"], "xyz"),
        (3, 0, 4, "C9000003", 1.0, "same", ["T003"], "same"),
    ]
    high = [low[1], low[3], low[4]]
    empty: dict[str, list[Any]] = {"radiology": []}
    return {
        0.7: {
            "threshold": 0.7,
            "notes": {"discharge": 4, "radiology": 0},
            "files": {"discharge": low} | empty,
        },
        0.9: {
            "threshold": 0.9,
            "notes": {"discharge": 4, "radiology": 0},
            "files": {"discharge": high} | empty,
        },
    }


def test_rank_orders_by_count_and_counts_kept_spans() -> None:
    candidates = matches.rank(synthetic_runs(), names={"C9000001": "Made-up name"})
    assert [(c["cui"], c["count"]) for c in candidates] == [("C9000001", 3), ("C9000002", 1)]
    first = candidates[0]
    assert first["preferred_name"] == "Made-up name"
    assert first["kept_at"] == {"0.9": 1}
    assert first["strings"] == [("abc", 2), ("abd", 1)]
    assert first["similarity_quartiles"] == [0.75, 0.75, 0.75]
    assert "median similarity under 0.8" in first["flags"]
    assert "under half kept at 0.9" in first["flags"]
    assert "short term" in first["flags"]
    assert candidates[1]["flags"] == []


def test_shares_by_similarity_band() -> None:
    summary = matches.shares(synthetic_runs())
    discharge = summary["files"]["discharge"]
    assert discharge["matches"] == {"0.7": 5, "0.9": 3}
    assert discharge["share_below_1"] == pytest.approx(0.8)
    assert discharge["share_below_0.9"] == pytest.approx(0.6)
    assert discharge["share_below_0.8"] == pytest.approx(0.6)
    assert summary["files"]["radiology"]["share_below_1"] == 0.0


def test_context_flattens_whitespace_and_marks_the_span() -> None:
    text = "a\nb  c TARGET d\te"
    start = text.index("TARGET")
    assert matches.context(text, start, start + 6) == "…a b c [[TARGET]] d e…"
