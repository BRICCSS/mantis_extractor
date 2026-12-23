"""Offline tests for tools/gudid/ids_report.py and split_device.py on made-up data (task X11).

The shards are written by hand in run.py's format for a run with three sources, with the
made-up devices of the fixtures in tests/fixtures (PrimaryDIs starting 99 and H999). Nothing
here needs MIMIC or GUDID.

    uv run pytest tools/gudid/tests
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ids_report
import run
import split_device

import mantis_extractor

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
MAPPINGS = HERE.parent / "mappings"
GS1 = "ids:99000000000017"
HIBCC = "ids:H999HXH2201"
# Fixture values of more than 5 tokens, which can't match whole at window 5 (section 4).
LONG = {"AA-1-BB-2-CC-3-DD", "Mark 7 Rev 2 Series B"}


def record(file: str, per_note: list[dict[str, int]], sty: dict[str, list[str]]) -> dict[str, Any]:
    """One file's record as run.load_shards returns it for several sources."""
    value = run.new_shard(file, 0)
    value["labels"] = []
    for pos, keys in enumerate(per_note):
        value["pos"].append(pos)
        value["rows"].append(pos)
        value["tokens"].append(10)
        value["chars"].append(50)
        value["tok_ns"].append(1_000)
        value["comp_ns"].append(3_000)
        value["mentions"].append(sum(keys.values()))
        value["distinct"].append(len(keys))
        value["digests"].append("0" * 32)
        value["labels"].append(sorted(keys))
        value["cui_mentions"].update(keys)
        value["cui_notes"].update(keys.keys())
    value["cui_sty"] = {key: found for key, found in sty.items() if key in value["cui_mentions"]}
    return value


STY = {
    GS1: ["agency:GS1", "type:Package", "type:Primary"],
    HIBCC: ["agency:HIBCC", "type:Primary"],
    "models:VX-5076-52": ["company:Velmora Devices"],
    "models:AND": ["company:Orrin Care"],
    "models:1000": ["company:Halvex Labs"],
    "models:2-1": ["company:Orrin Care"],
    "catalog:1000": ["company:Quillon Medical"],
    "catalog:N/A": ["company:Tarnel Surgical"],
    "catalog:12345": ["company:Halvex Labs", "company:Orrin Care"],
    "catalog:QX.4417": ["company:Velmora Devices"],
}


def records() -> dict[str, dict[str, Any]]:
    # models:1000 and catalog:1000 are the same span, matched by two sources: both count.
    discharge = (
        [{GS1: 1, "models:VX-5076-52": 2}] * 6
        + [{"models:VX-5076-52": 2, "models:1000": 1, "catalog:1000": 1}] * 4
        + [{"models:1000": 1, "catalog:1000": 1, "catalog:N/A": 1}] * 10
        + [{HIBCC: 1}] * 3
        + [{"models:2-1": 1}] * 5
        + [{}] * 2
    )
    radiology = (
        [{GS1: 1, "models:AND": 1}] * 6  # a word registered as a model number
        + [{"catalog:12345": 2}] * 11
        + [{"catalog:N/A": 1}] * 2
        + [{"models:1000": 1, "catalog:1000": 1}] * 6
        + [{"catalog:QX.4417": 1}] * 4
        + [{}] * 1
    )
    return {
        "discharge": record("discharge", discharge, STY),
        "radiology": record("radiology", radiology, STY),
    }


@pytest.mark.parametrize(
    ("value", "short", "held"),
    [
        ("1000", True, False),
        ("1.0", True, False),
        ("2-1", True, False),
        ("-", True, False),
        ("12345", False, False),
        ("5076-52", False, False),
        ("A12", False, False),
        ("N/A", False, True),
        ("NA", False, True),
        ("n.a.", False, True),
        ("NAB", False, False),
        ("AND", False, False),
    ],
)
def test_filters(value: str, short: bool, held: bool) -> None:
    # Task X11 decision 4 and question 1: digits and punctuation with at most 4 digits, and
    # placeholders by a second, named filter.
    assert ids_report.short_number(value) is short
    assert ids_report.placeholder(value) is held
    # Part B: then a value with no digit at all is dropped as a word.
    worded = not any(c.isdigit() for c in value)
    assert ids_report.no_digit(value) is worded
    expected = (
        "short_number" if short else "placeholder" if held else "no_digit" if worded else None
    )
    assert ids_report.dropped_by(value) == expected


def test_split_key_keeps_colons_in_concepts() -> None:
    assert ids_report.split_key("models:AB:12") == ("models", "AB:12")
    assert ids_report.split_key(GS1) == ("ids", "99000000000017")


def test_raw_totals_split_by_source() -> None:
    # Section 5: counts split by source from the source:concept keys; every match counts.
    found = records()
    ids = ids_report.totals(found, "ids")
    assert ids["discharge"] == {
        "notes": 30,
        "notes_with_a_match": 9,
        "mentions": 9,
        "distinct_concepts": 2,
    }
    assert ids["radiology"]["notes_with_a_match"] == 6  # noqa: PLR2004
    assert ids["all"] == {
        "notes": 60,
        "notes_with_a_match": 15,
        "mentions": 15,
        "distinct_concepts": 2,
    }
    models = ids_report.totals(found, "models")["all"]
    assert models == {"notes": 60, "notes_with_a_match": 37, "mentions": 51, "distinct_concepts": 4}
    catalog = ids_report.totals(found, "catalog")["all"]
    assert catalog == {
        "notes": 60,
        "notes_with_a_match": 37,
        "mentions": 58,
        "distinct_concepts": 4,
    }


def test_filtered_totals_and_what_was_dropped() -> None:
    # Decision 4: the same totals after the filters, and what each filter dropped.
    after = ids_report.filtered(records())
    models = after["models"]
    assert models["stages"]["number_filters"]["all"] == {
        "notes": 60,
        "notes_with_a_match": 16,
        "mentions": 26,
        "distinct_concepts": 2,
    }
    assert models["stages"]["all_filters"]["all"] == {
        "notes": 60,
        "notes_with_a_match": 10,
        "mentions": 20,
        "distinct_concepts": 1,
    }
    assert models["dropped"] == {
        "short_number": {"concepts": 2, "mentions": 25},
        "placeholder": {"concepts": 0, "mentions": 0},
        "no_digit": {"concepts": 1, "mentions": 6},
    }
    catalog = after["catalog"]
    assert catalog["stages"]["number_filters"] == catalog["stages"]["all_filters"]
    assert catalog["stages"]["all_filters"]["all"] == {
        "notes": 60,
        "notes_with_a_match": 15,
        "mentions": 26,
        "distinct_concepts": 2,
    }
    assert catalog["dropped"] == {
        "short_number": {"concepts": 1, "mentions": 20},
        "placeholder": {"concepts": 1, "mentions": 12},
        "no_digit": {"concepts": 0, "mentions": 0},
    }
    assert after["seconds"] >= 0


def test_tables_keep_ten_notes_after_the_filter() -> None:
    # Section 5: at least 10 notes over both files, after the filter; sorted by notes.
    names = {"99000000000017": ("Velmora Port", "Velmora Devices")}
    ids = ids_report.table(records(), "ids", names)
    assert ids["table"] == [
        {
            "primary_di": "99000000000017",
            "brand_name": "Velmora Port",
            "company": "Velmora Devices",
            "id_types": "Package,Primary",
            "agency": "GS1",
            "notes": 12,
            "mentions": 12,
            "notes_discharge": 6,
            "notes_radiology": 6,
        }
    ]
    assert ids["left_out"] == {"concepts": 1, "mentions": 3}
    models = ids_report.table(records(), "models", {})
    # models:1000 has 20 notes but is a short number; VX-5076-52 is at the minimum exactly.
    assert [row["value"] for row in models["table"]] == ["VX-5076-52"]
    assert models["table"][0]["notes"] == ids_report.MIN_NOTES
    assert models["left_out"] == {"concepts": 0, "mentions": 0}
    catalog = ids_report.table(records(), "catalog", {})
    assert catalog["table"] == [
        {
            "value": "12345",
            "companies": 2,
            "company_names": ["Halvex Labs", "Orrin Care"],
            "notes": 11,
            "mentions": 22,
            "notes_discharge": 0,
            "notes_radiology": 11,
        }
    ]
    assert catalog["left_out"] == {"concepts": 1, "mentions": 4}


def test_notes_by_agency() -> None:
    assert ids_report.notes_by_agency(records()) == {
        "discharge": {"GS1": 6, "HIBCC": 3},
        "radiology": {"GS1": 6},
        "all": {"GS1": 12, "HIBCC": 3},
    }


def test_device_names_reads_brand_and_company() -> None:
    names = ids_report.device_names(FIXTURES / "device.txt", ["99000000000017", "H999HXH2201"])
    assert names == {
        "99000000000017": ("Velmora Port", "Velmora Devices"),
        "H999HXH2201": ("Halvex Hood Pro", "Halvex Labs"),
    }


# ---------------------------------------------------------------- the mappings


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The three mappings, beside the fixtures and split_device.py's files, as in tools/gudid."""
    folder = tmp_path_factory.mktemp("gudid")
    shutil.copytree(MAPPINGS, folder / "mappings")
    data = folder / "data"
    data.mkdir()
    shutil.copy(FIXTURES / "identifiers.txt", data)
    counts = split_device.split(FIXTURES / "device.txt", data)
    matchers = {
        name: mantis_extractor.Matcher.from_mapping(
            folder / f"mappings/{name}.toml", lowercase=True
        )
        for name in ("identifiers", "models", "catalog")
    }
    return {"counts": counts, "data": data, "matchers": matchers}


def test_split_device_writes_one_row_per_value(built: dict[str, Any]) -> None:
    # Values are written as published; a device without one is left out of that file only.
    assert built["counts"] == {"models.txt": 8, "catalog.txt": 7, "devices": 8}
    catalog = (built["data"] / "catalog.txt").read_text(encoding="utf-8").splitlines()
    assert catalog[0] == "PrimaryDI|catalogNumber|companyName"
    assert "99000000000048|N/A|Tarnel Surgical" in catalog
    assert not any(line.startswith("99000000000024|") for line in catalog)
    models = (built["data"] / "models.txt").read_text(encoding="utf-8").splitlines()
    assert "99000000000079|Mark 7 Rev 2 Series B|Pellis Instruments" in models


def test_split_device_rejects_a_short_row(tmp_path: Path) -> None:
    device = tmp_path / "device.txt"
    lines = (FIXTURES / "device.txt").read_text(encoding="utf-8").splitlines()
    device.write_text(f"{lines[0]}\n99000000000017|x|y\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        split_device.split(device, tmp_path / "out")


def first(matcher: Any, text: str) -> tuple[str, tuple[str, ...]]:
    groups = matcher.match(text, threshold=1.0, ignore_syntax=True)
    assert len(groups) == 1, text
    return groups[0][0].concept_id, tuple(sorted(groups[0][0].categories))


@pytest.mark.parametrize(
    ("mapping", "text", "concept", "found"),
    [
        # A package ID is a term of its primary device; categories are the device's.
        (
            "identifiers",
            "99000000000918",
            "99000000000017",
            ("agency:GS1", "type:Package", "type:Primary"),
        ),
        (
            "identifiers",
            "h999hxh2205",
            "H999HXH2201",
            ("agency:HIBCC", "type:Package", "type:Primary"),
        ),
        # The number is the concept and the term; a shared number has both companies.
        ("models", "zk-300", "ZK-300", ("company:Quillon Medical", "company:Tarnel Surgical")),
        ("models", "1000", "1000", ("company:Halvex Labs",)),
        ("catalog", "1000", "1000", ("company:Quillon Medical",)),
        ("catalog", "N/A", "N/A", ("company:Tarnel Surgical",)),
        ("catalog", "hx/12b", "HX/12b", ("company:Halvex Labs",)),
    ],
)
def test_mappings_build_from_the_fixtures(
    built: dict[str, Any], mapping: str, text: str, concept: str, found: tuple[str, ...]
) -> None:
    # Task X11 section 3: id and term may be the same column; categories carry their prefixes.
    assert first(built["matchers"][mapping], text) == (concept, found)


def test_every_fixture_value_is_a_concept(built: dict[str, Any]) -> None:
    # Section 6: concepts as the CLI counts them (identifiers 8, models 7, catalog 7).
    for mapping, column in (("models", 1), ("catalog", 1)):
        lines = (built["data"] / f"{mapping}.txt").read_text(encoding="utf-8").splitlines()[1:]
        values = {line.split("|")[column] for line in lines}
        short = values - LONG
        assert {first(built["matchers"][mapping], v)[0] for v in short} == short
    ids = (FIXTURES / "identifiers.txt").read_text(encoding="utf-8").splitlines()[1:]
    devices = {first(built["matchers"]["identifiers"], line.split("|")[1])[0] for line in ids}
    assert len(devices) == 8  # noqa: PLR2004


# ---------------------------------------------------------------- writing and checking


def fake_work(tmp_path: Path) -> argparse.Namespace:
    work = tmp_path / "work"
    run_dir = work / "runs/full-mantis-ids-models-catalog-j1"
    for file, value in records().items():
        run.write_json(run.shard_path(run_dir, file, 0), value, compress=True)
    session = {
        "started_utc": "2026-12-22T00:00:00Z",
        "workers": 24,
        "logical_cpus": 24,
        "complete": True,
        "wall_seconds": 12.0,
        "first_result_seconds": 1.0,
        "read_seconds": 2.0,
        "worker_cpu_seconds": 100.0,
        "memory_mib": {"max_total_private_sampled": 4321.5},
    }
    run.write_json(run_dir / "sessions.json", [session])
    sources = {name: f"{name}.mantis" for name in ids_report.SOURCES}
    run.write_json(
        run_dir / "config.json",
        {"threshold": 1.0, "sources": sources, "stopword_count": 180},
    )
    # A one-source run in the same folder is ignored.
    run.write_json(work / "runs/full-mantis/config.json", {"threshold": 0.9})
    inputs = {file: {"rows": 30, "sha256": "ab" * 32} for file in run.FILES}
    run.write_json(work / "inputs.json", inputs)
    build = tmp_path / "build"
    build.mkdir()
    for source in ids_report.SOURCES:
        (build / f"build-{source}.json").write_text(
            json.dumps({"seconds": 30.5, "peak_private_mib": 3000, "peak_working_set_mib": 3100}),
            encoding="utf-8",
        )
        (build / f"build-{source}.log").write_text(
            json.dumps(
                {
                    "file_size": 1 << 20,
                    "concept_count": 8,
                    "term_count": 10,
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
        gudid=FIXTURES,
        wheel=wheel,
        release="AccessGUDID_Delimited_Full_Release_20991231",
        downloaded="2099-12-31",
        machine="a test machine",
        out=tmp_path / "results",
        commit=None,
    )


def test_write_produces_results_that_pass_the_check(tmp_path: Path) -> None:
    # Section 5: JSON and Markdown, aggregate only, per source, and the check passes.
    args = fake_work(tmp_path)
    result = ids_report.write(args)
    assert ids_report.check(args.out) == []
    assert result["sources"]["ids"]["table"][0]["brand_name"] == "Velmora Port"
    assert result["timing"]["run"]["notes_per_second"] == 5.0  # noqa: PLR2004 - 60 notes in 12 s
    text = (args.out / "x11-mimic.md").read_text(encoding="utf-8")
    assert (
        "| 99000000000017 | Velmora Port | Velmora Devices | Package,Primary | GS1 | 12 |" in text
    )
    assert "| `12345` | 2 | Halvex Labs; Orrin Care | 11 | 22 | 0 | 11 |" in text
    assert "`1000`" in text  # in the explanation of the filter, never as a row
    assert "| `1000` |" not in text
    assert "QX.4417" not in text.split("## What a match means")[0]
    assert "## For the paper" in text
    assert "A worked example of several sources" in text
    assert "30 terms together" in text
    assert "15 of 60 notes contain a GUDID device identifier" in text
    assert "models 60.8% of 51" in text
    assert "doesn't identify a device" in text
    assert "| models | after_number_filters | all |" in text
    assert "All 1 concepts" in text
    assert ids_report.listed_part(50, 2102) == "The first 50 of 2,102"
    assert ids_report.listed_part(50, 0) == "No"
    assert "can't start at a number token" in text  # the default span rules


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda d: d["sources"]["models"]["table"][0].__setitem__("notes", 9), "under the minimum"),
        (lambda d: d["sources"]["ids"]["table"][0].update(note_id="1"), "note_id"),
        (lambda d: d["sources"]["catalog"].__setitem__("labels", [["a"]]), "labels"),
        (lambda d: d.__setitem__("machine", "C:\\Users\\someone"), "local path"),
        (lambda d: d["sources"]["ids"].__setitem__("minimum_notes", 5), "minimum_notes"),
        (lambda d: d["sources"]["catalog"]["table"][0].__setitem__("value", "N/A"), "filtered"),
        (lambda d: d["sources"].pop("catalog"), "sources"),
    ],
)
def test_check_finds_problems(tmp_path: Path, change: Any, problem: str) -> None:
    args = fake_work(tmp_path)
    ids_report.write(args)
    path = args.out / "x11-mimic.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    problems = ids_report.check(args.out)
    assert any(problem in found for found in problems), problems


def test_find_run_needs_one_run_with_several_sources(tmp_path: Path) -> None:
    args = fake_work(tmp_path)
    assert ids_report.find_run(args.work).name == "full-mantis-ids-models-catalog-j1"
    with pytest.raises(SystemExit):
        ids_report.find_run(tmp_path / "nothing")


def test_what_a_match_means_follows_the_span_rules() -> None:
    # Question 3: the results say which forms the run could find.
    assert any("can't start at a number token" in p for p in ids_report.what_a_match_means(False))
    free = ids_report.what_a_match_means(True)
    assert any("ignore_syntax" in p for p in free)
    assert not any("can't start at a number token" in p for p in free)


def test_tables_list_the_first_rows_only() -> None:
    # Maintainer, Part B: the top 50 per source; the rest at the minimum is counted, not listed.
    catalog = ids_report.table(records(), "catalog", {}, minimum=1, limit=1)
    assert [row["value"] for row in catalog["table"]] == ["12345"]
    assert catalog["at_minimum"] == 2  # noqa: PLR2004
    assert catalog["not_listed"] == {"concepts": 1, "mentions": 4}
    assert ids_report.table(records(), "catalog", {})["table_rows"] == ids_report.TABLE_ROWS


def test_check_finds_too_many_rows(tmp_path: Path) -> None:
    args = fake_work(tmp_path)
    ids_report.write(args)
    path = args.out / "x11-mimic.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["sources"]["catalog"]["table"] *= ids_report.TABLE_ROWS + 1
    path.write_text(json.dumps(data), encoding="utf-8")
    assert any("more than" in found for found in ids_report.check(args.out))
