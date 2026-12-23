"""Offline tests for tools/gudid/gmdn_report.py on made-up counts (task X10, Part B).

The shards are written by hand in run.py's format, with made-up codes (9000001 onward) from the
synthetic gmdnTerms fixture. Nothing here needs MIMIC or GUDID.

    uv run pytest tools/gudid/tests
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gmdn_report
import run

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "crates/core/tests/fixtures/synthetic/gmdnTerms.txt"


def record(file: str, per_note: list[dict[str, int]], sty: dict[str, list[str]]) -> dict[str, Any]:
    """One file's record as run.load_shards returns it, from each note's code counts."""
    value = run.new_shard(file, 0)
    for pos, codes in enumerate(per_note):
        value["pos"].append(pos)
        value["rows"].append(pos)
        value["tokens"].append(10)
        value["chars"].append(50)
        value["tok_ns"].append(1_000)
        value["comp_ns"].append(3_000)
        value["mentions"].append(sum(codes.values()))
        value["distinct"].append(len(codes))
        value["digests"].append("0" * 32)
        value["cui_mentions"].update(codes)
        value["cui_notes"].update(codes.keys())
    value["cui_sty"] = sty
    return value


STY = {
    "9000001": ["status:Active"],
    "9000002": ["implantable:true", "status:Active"],
    "9000005": ["status:Active"],
    "9000006": ["status:Obsolete"],
}


def records() -> dict[str, dict[str, Any]]:
    # 9000001: 8 discharge + 4 radiology notes = 12, kept. 9000002: 10 radiology notes, kept,
    # at the minimum exactly. 9000005: 9 notes, 30 mentions, left out. 9000006: 12 notes, tied
    # with 9000001, so ordered after it by code.
    discharge = [{"9000001": 2}] * 8 + [{"9000005": 10}] * 3 + [{}] * 4
    radiology = (
        [{"9000001": 1, "9000002": 1}] * 4
        + [{"9000002": 3}] * 6
        + [{"9000005": 3}] * 6
        + [{"9000006": 1}] * 12
        + [{}] * 2
    )
    return {
        "discharge": record("discharge", discharge, STY),
        "radiology": record("radiology", radiology, STY),
    }


def test_summarize_keeps_codes_with_at_least_ten_notes() -> None:
    # Task X10 decision 5: kept by distinct notes over both files, mentions shown beside.
    result = gmdn_report.summarize(records(), gmdn_report.gmdn_names(FIXTURE))
    assert [row["gmdn_code"] for row in result["codes"]] == ["9000001", "9000006", "9000002"]
    first = result["codes"][0]
    assert first == {
        "gmdn_code": "9000001",
        "preferred_term": "Velmora drainage sleeve",
        "status": "Active",
        "implantable": False,
        "notes": 12,
        "mentions": 20,
        "notes_discharge": 8,
        "notes_radiology": 4,
    }
    assert result["codes"][2]["implantable"] is True
    assert result["codes"][2]["notes"] == gmdn_report.MIN_NOTES
    assert result["left_out"] == {"codes": 1, "mentions": 48}


def test_totals_count_every_match() -> None:
    # Task X10 decision 5: totals and distinct counts include codes under the minimum.
    totals = gmdn_report.summarize(records(), {})["totals"]
    assert totals["discharge"] == {
        "notes": 15,
        "notes_with_a_match": 11,
        "mentions": 46,
        "distinct_codes": 2,
        "errors": 0,
    }
    assert totals["all"]["notes"] == 15 + 30
    assert totals["all"]["notes_with_a_match"] == 11 + 28
    assert totals["all"]["distinct_codes"] == 4  # noqa: PLR2004
    assert totals["all"]["mentions"] == 46 + (4 * 2 + 6 * 3 + 6 * 3 + 12)


def test_gmdn_names_reads_codes_and_names_from_the_fixture() -> None:
    names = gmdn_report.gmdn_names(FIXTURE)
    assert len(names) == 8  # noqa: PLR2004
    assert names["9000005"] == names["9000006"] == "Orrin pressure collar"
    assert names["9000004"] == "Tarnel suction wand, single-use"


def fake_work(tmp_path: Path) -> argparse.Namespace:
    work = tmp_path / "work"
    run_dir = work / "runs/full-mantis"
    for file, value in records().items():
        run.write_json(run.shard_path(run_dir, file, 0), value, compress=True)
    session = {
        "started_utc": "2026-12-22T00:00:00Z",
        "workers": 24,
        "logical_cpus": 24,
        "complete": True,
        "wall_seconds": 9.0,
        "first_result_seconds": 1.0,
        "read_seconds": 2.0,
        "worker_cpu_seconds": 100.0,
        "memory_mib": {"max_total_private_sampled": 1234.5},
    }
    run.write_json(run_dir / "sessions.json", [session])
    run.write_json(run_dir / "config.json", {"threshold": 0.9, "stopword_count": 180})
    inputs = {
        file: {"rows": 15 if file == "discharge" else 30, "sha256": "ab" * 32} for file in run.FILES
    }
    run.write_json(work / "inputs.json", inputs)
    build = tmp_path / "build"
    build.mkdir()
    (build / "build.json").write_text(
        json.dumps({"seconds": 6.4, "peak_private_mib": 31, "peak_working_set_mib": 33}),
        encoding="utf-8",
    )
    (build / "build.log").write_text(
        json.dumps(
            {
                "file_size": 1024,
                "concept_count": 8,
                "term_count": 7,
                "lowercase": True,
                "prefix_filter": True,
            }
        ),
        encoding="utf-8",
    )
    wheel = tmp_path / "mantis_extractor-0.0.0-cp311-abi3-win_amd64.whl"
    wheel.write_bytes(b"not a wheel")
    return argparse.Namespace(
        work=work,
        build=build,
        gmdn_terms=FIXTURE,
        wheel=wheel,
        release="AccessGUDID_Delimited_Full_Release_20991231",
        downloaded="2099-12-31",
        machine="a test machine",
        out=tmp_path / "results",
        commit=None,
    )


def test_write_produces_results_that_pass_the_check(tmp_path: Path) -> None:
    # Task X10 Part B "Report": JSON and Markdown, aggregate only, and the check passes.
    args = fake_work(tmp_path)
    result = gmdn_report.write(args)
    assert gmdn_report.check(args.out) == []
    assert [row["gmdn_code"] for row in result["codes"]] == ["9000001", "9000006", "9000002"]
    assert result["timing"]["run"]["notes_per_second"] == 5.0  # noqa: PLR2004 - 45 notes in 9 s
    text = (args.out / "x10-mimic.md").read_text(encoding="utf-8")
    assert "| 9000001 | Velmora drainage sleeve | Active |  | 12 | 20 | 8 | 4 |" in text
    assert "9000005" not in text
    assert "GMDN®" in text
    # Maintainer, 2026-12-22: the paper points, including variant forms as future work and the
    # Veterans Affairs follow-up with device identifiers.
    assert "## For the paper" in text
    assert "Variant forms were not handled" in text
    assert "Dental appliance fabrication material, ceramic" in text
    assert "Veterans Affairs" in text
    assert "x11-mimic.md" in text  # X11 Part B: the identifier result over every note


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda d: d["codes"][0].__setitem__("notes", 9), "under the minimum"),
        (lambda d: d["codes"][0].update(note_id="1"), "note_id"),
        (lambda d: d.__setitem__("machine", "C:\\Users\\someone"), "local path"),
        (lambda d: d.__setitem__("minimum_notes", 5), "minimum_notes"),
    ],
)
def test_check_finds_problems(tmp_path: Path, change: Any, problem: str) -> None:
    args = fake_work(tmp_path)
    gmdn_report.write(args)
    path = args.out / "x10-mimic.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    problems = gmdn_report.check(args.out)
    assert any(problem in found for found in problems), problems


def test_counter_types_survive_the_shard_round_trip(tmp_path: Path) -> None:
    # run.write_json and run.load_shards turn Counters into dicts and back; summarize works on
    # either.
    args = fake_work(tmp_path)
    loaded = run.load_shards(args.work / "runs/full-mantis")
    assert isinstance(loaded["discharge"]["cui_notes"], Counter)
    assert gmdn_report.summarize(loaded, {})["left_out"]["codes"] == 1
