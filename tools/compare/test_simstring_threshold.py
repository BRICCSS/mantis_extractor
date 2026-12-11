"""D12 item 4: QuickUMLS's SimString drops candidates exactly at the Jaccard threshold.

Run in the comparison environment (it needs pysimstring):

    python -m pytest tools/compare/test_simstring_threshold.py

SimString bounds the trigram overlap a candidate needs as ceil(a * (|X| + |Y|) / (1 + a)).
In floating point, a = 0.9 with 19 and 19 trigrams gives 18.000000000000004, which rounds up to
19, though 18 shared trigrams give Jaccard 18 / 20 = 0.9 exactly. Speed Metal Oxide keeps such
candidates; the matching test is in tests/python/test_matcher.py.
"""

import math
from pathlib import Path

import pytest

simstring = pytest.importorskip("pysimstring.simstring")

TERM = "amber (whorl) spindle"  # from the synthetic fixture (C9000018)
QUERY = "amber (whorl) spindlx"  # 18 of 19 trigrams shared, Jaccard exactly 0.9


def trigrams(s: str) -> set[str]:
    return {s[i : i + 3] for i in range(len(s) - 2)}


def test_the_pair_is_exactly_at_the_threshold() -> None:
    x, y = trigrams(QUERY), trigrams(TERM)
    assert (len(x), len(y), len(x & y), len(x | y)) == (19, 19, 18, 20)
    exact, rounded = 18, math.ceil(0.9 * (19 + 19) / (1 + 0.9))
    assert (exact, rounded) == (18, 19)  # one more shared trigram than the pair has


def test_simstring_drops_the_candidate_at_the_threshold(tmp_path: Path) -> None:
    # Built as QuickUMLS builds its database: trigrams, no begin/end marks, unicode.
    path = str(tmp_path / "terms.simstring")
    writer = simstring.writer(path, 3, False, True)
    writer.insert(TERM)
    writer.close()
    reader = simstring.reader(path)
    try:
        reader.measure = simstring.jaccard
        reader.threshold = 0.9
        assert reader.retrieve(QUERY) == ()
        reader.threshold = 0.89999
        assert reader.retrieve(QUERY) == (TERM,)
    finally:
        reader.close()
