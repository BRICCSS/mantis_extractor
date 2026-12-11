"""Run the published match trace against the synthetic vocabulary."""

import doctest
from pathlib import Path

import pytest


def test_match_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    # Reference §§2-7 and D12: retrieval, entry ranking and greedy overlap resolution.
    root = Path(__file__).resolve().parents[2]
    monkeypatch.chdir(root)
    result = doctest.testfile(
        str(root / "docs/guides/match-trace.md"), module_relative=False, encoding="utf-8"
    )
    assert result.attempted > 0
    assert result.failed == 0
