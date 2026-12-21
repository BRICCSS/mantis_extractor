"""run.py's saved-output parser and prediction rule (M7 step 3), on synthetic data.

Engine runs on UMLS aren't tested here. The offset test matches the hand-written PubTator sample
with Mantis Extractor's own tokenizer against a made-up vocabulary, to check that predicted and
gold offsets use the same unit (Python string indices) after non-ASCII text.
"""

import gzip
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/medmentions"))

from pubtator import read
from run import builtin_groups, load_run, predictions, rank, run_name, speed, tied
from score import score

HERE = Path(__file__).resolve().parents[1]

A, B, C = "C9000001", "C9000002", "C9000003"
SAMPLE = HERE.parents[1] / "tools/medmentions/tests/sample_pubtator.txt"


def saved_run(tmp_path: Path, documents: list[dict[str, Any]], wall: float = 2.0) -> Path:
    path = tmp_path / "run.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump({"meta": {"wall_seconds": wall, "complete": True}, "documents": documents}, f)
    return path


def test_parser_and_prediction_rule(tmp_path: Path) -> None:
    groups = [
        [0, 5, [[A, 1.0, 0], [B, 0.8, 1]]],  # B ranks 1.8 and A 1.0, but saved order is kept
        [6, 9, [[B, 0.9, 0], [C, 0.9, 0]]],  # a tie: the top entry is the engine's tie-break
        [10, 14, [[C, 0.75, 1]]],
    ]
    path = saved_run(tmp_path, [{"pmid": "90000001", "seconds": 0.5, "groups": groups}])
    run = load_run(path)
    loaded = run["documents"][0]["groups"]
    # Top entry only, as saved: the engines already sort by rank.
    assert predictions(loaded) == [(0, 5, A), (6, 9, B), (10, 14, C)]
    assert tied(loaded) == 1
    assert rank([A, 0.75, 1]) == pytest.approx(1.75)


def test_parser_rejects_malformed_groups(tmp_path: Path) -> None:
    bad = [{"pmid": "90000001", "seconds": 0.1, "groups": [[5, 5, [[A, 1.0, 0]]]]}]
    with pytest.raises(ValueError, match="malformed group"):
        load_run(saved_run(tmp_path, bad))
    empty = [{"pmid": "90000001", "seconds": 0.1, "groups": [[0, 5, []]]}]
    with pytest.raises(ValueError, match="malformed group"):
        load_run(saved_run(tmp_path, empty))


def test_speed(tmp_path: Path) -> None:
    docs = [{"pmid": str(i), "seconds": i / 1000, "groups": []} for i in range(1, 101)]
    result = speed(load_run(saved_run(tmp_path, docs, wall=6.0)))
    assert (result["documents"], result["wall_seconds"]) == (100, 6.0)
    # Documents per second comes from the timed match calls (5.05 s in all), not the wall time.
    assert result["match_seconds"] == pytest.approx(5.05)
    assert result["documents_per_second"] == pytest.approx(100 / 5.05)
    assert result["median_ms"] == pytest.approx(50.5)
    assert result["p99_ms"] == pytest.approx(99.0)  # nearest rank: the 99th of 100


def test_run_name() -> None:
    assert run_name("mantis", True, "all", "st21pv", 0.7) == "mantis-compat-all-st21pv-j0.7"
    assert run_name("quickumls", False, "sources", "none", 1.0) == "quickumls-sources-none-j1"


def test_builtin_offsets_match_gold_units(tmp_path: Path) -> None:
    mantis = pytest.importorskip("mantis_extractor")
    conso = "".join(
        f"{cui}|ENG|P|L0|PF|S0|Y|A0||||SRC|PT|1|{term}|0|N||\n"
        for cui, term in [
            ("C9000001", "amber spindle"),
            ("C9000003", "zéphyr"),
            ("C9000004", "kinase"),
        ]
    )
    sty = "".join(f"{cui}|T900|A1|Made-up|AT{i}||\n" for i, cui in enumerate((A, C, "C9000004")))
    (tmp_path / "MRCONSO.RRF").write_text(conso, encoding="utf-8")
    (tmp_path / "MRSTY.RRF").write_text(sty, encoding="utf-8")
    matcher = mantis.Matcher.from_rrf(
        tmp_path / "MRCONSO.RRF", tmp_path / "MRSTY.RRF", lowercase=True
    )
    docs = read(SAMPLE)
    check = {"checked": 0, "mismatched": 0, "after_non_ascii": 0}
    pred = {}
    for doc in docs:
        found = matcher.match(doc.text, threshold=1.0)
        pred[doc.pmid] = predictions(builtin_groups(doc.text, found, check))
    assert check["mismatched"] == 0
    assert check["after_non_ascii"] > 0
    # "zéphyr" holds a two-byte character, and both "kinase" matches in the third document come
    # after one or two "Ω" (two bytes each). UTF-8 byte offsets would be 3 and 13, not 2 and 11.
    assert (84, 90, "C9000003") in pred["90000001"]
    assert (0, 13, "C9000001") in pred["90000001"]
    assert (2, 8, "C9000004") in pred["90000003"]
    assert (11, 17, "C9000004") in pred["90000003"]
    gold = {
        d.pmid: [[m.start, m.end, m.cui, None] for m in d.mentions if m.cui == "C9000003"]
        for d in docs
    }
    assert score(gold, pred, [d.pmid for d in docs])["exact"]["tp"] == 1
