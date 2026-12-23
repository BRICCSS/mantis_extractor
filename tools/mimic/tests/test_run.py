"""Offline tests for tools/mimic on synthetic data only (task X1, "Tests").

The notes are made up and the index is built from the synthetic RRF fixture
(crates/core/tests/fixtures/synthetic, concepts C9000001-C9000020), so nothing here needs MIMIC
or UMLS. Pipelines use spacy.blank("en") instead of medspacy.load(), which the uv environment
doesn't have; everything after the tokenizer is the same code.

    uv run pytest tools/mimic/tests
"""

from __future__ import annotations

import csv
import gzip
import json
import random
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

import mantis_extractor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_results
import report
import run

FIXTURES = run.ROOT / "crates/core/tests/fixtures/synthetic"
HEADER = [
    "note_id",
    "subject_id",
    "hadm_id",
    "note_type",
    "note_seq",
    "charttime",
    "storetime",
    "text",
]
DISCHARGE_ROWS = 23  # rows in the made-up discharge file
RADIOLOGY_ROWS = 31
ALL_ROWS = DISCHARGE_ROWS + RADIOLOGY_ROWS
PROBE_ROWS = 5
SHARD_ROWS = 4
X2_THRESHOLDS = (0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0)
X2_LOW = 0.7
X2_SIZES = (4, 3)  # discharge, radiology notes in the threshold sample
PHRASES = ["amber spindle", "cinder whorl", "amber (whorl) spindle", "nothing to see", "spindle"]


def write_csv(path: Path, count: int, seed: int) -> list[str]:
    chooser = random.Random(seed)
    texts = []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        for i in range(count):
            words = [chooser.choice(PHRASES) for _ in range(chooser.randint(0, 6))]
            text = 'Line one, "quoted".\n' + " and ".join(words) + ".\nEnd"
            texts.append(text)
            writer.writerow([f"9-{i}", "9", "9", "DS", i, "", "", text])
    return texts


@pytest.fixture(scope="module")
def setup(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    folder = tmp_path_factory.mktemp("mimic")
    notes = folder / "note"
    notes.mkdir()
    write_csv(notes / "discharge.csv", DISCHARGE_ROWS, 1)
    write_csv(notes / "radiology.csv", RADIOLOGY_ROWS, 2)
    index = folder / "synthetic.mantis"
    mantis_extractor.build_index(
        FIXTURES / "MRCONSO.RRF", FIXTURES / "MRSTY.RRF", index, lowercase=True
    )
    work = folder / "work"
    sizes = {
        "probe": {"discharge": PROBE_ROWS, "radiology": PROBE_ROWS},
        "scaling": {"discharge": DISCHARGE_ROWS, "radiology": RADIOLOGY_ROWS},
    }
    run.prepare(notes, work, sizes)
    config = {
        "engine": "mantis",
        "base": "blank",
        "index": str(index),
        "threshold": 0.7,
        "stopwords": [],
        "affinity": None,
    }
    return {"notes": notes, "work": work, "config": config}


def full_sources(notes: Path) -> list[run.Source]:
    return [(f, lambda f=f: run.read_notes(notes / f"{f}.csv")) for f in run.FILES]


def test_read_notes_keeps_quoted_newlines(setup: dict[str, Any]) -> None:
    notes = list(run.read_notes(setup["notes"] / "discharge.csv"))
    assert len(notes) == DISCHARGE_ROWS
    assert [row for row, _ in notes] == list(range(DISCHARGE_ROWS))
    assert all("\n" in text and '"quoted"' in text for _, text in notes)


def test_read_notes_rejects_a_short_row_without_its_text(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text(",".join(HEADER) + "\n1,2,secret words\n", encoding="utf-8")
    with pytest.raises(ValueError, match="data row 0 has 3 fields") as error:
        list(run.read_notes(path))
    assert "secret" not in str(error.value)


def test_samples_are_fixed_by_the_seed() -> None:
    first = run.draw(1000, 10, "probe", "discharge")
    assert first == run.draw(1000, 10, "probe", "discharge")
    assert first != run.draw(1000, 10, "probe", "radiology")
    assert first == sorted(set(first))


def test_prepare_counts_and_samples(setup: dict[str, Any]) -> None:
    inputs = run.read_json(setup["work"] / "inputs.json")
    assert inputs["discharge"]["rows"] == DISCHARGE_ROWS
    assert inputs["radiology"]["rows"] == RADIOLOGY_ROWS
    assert len(run.sample_notes(setup["work"], "probe", "radiology")) == PROBE_ROWS


@pytest.mark.parametrize("seed", range(20))
def test_median_from_hist_matches_statistics(seed: int) -> None:
    chooser = random.Random(seed)
    values = [chooser.choice([0, 0, 0, 1, 2, 3, 7]) for _ in range(chooser.randint(1, 40))]
    hist: dict[int, int] = {}
    for value in values:
        if value:
            hist[value] = hist.get(value, 0) + 1
    assert run.median_from_hist(hist, len(values)) == statistics.median(values)


def test_percentile_is_nearest_rank() -> None:
    values = list(range(1, 101))  # the value at rank k is k
    for q in (1, 50, 90, 99, 100):
        assert run.percentile(values, q) == q
    assert run.percentile([7], 90) == run.percentile([7], 10)


def test_note_digest_ignores_order() -> None:
    assert run.note_digest([(5, 9, "C9000002"), (0, 4, "C9000001")]) == run.note_digest(
        [(0, 4, "C9000001"), (5, 9, "C9000002")]
    )
    assert run.note_digest([]) != run.note_digest([(0, 4, "C9000001")])


def job(setup: dict[str, Any], name: str, workers: int, **options: Any) -> dict[str, Any]:
    folder = setup["work"] / "runs" / name
    run.run_job(
        folder,
        full_sources(setup["notes"]),
        setup["config"],
        workers=workers,
        shard_rows=options.pop("shard_rows", SHARD_ROWS),
        total_notes=ALL_ROWS,
        time_limit=600,
        **options,
    )
    return run.summarize_run(folder)


def test_digest_and_counts_are_the_same_at_any_worker_count(setup: dict[str, Any]) -> None:
    one = job(setup, "w1", 1)
    two = job(setup, "w2", 2, shard_rows=7)
    assert one["scopes"]["all"]["notes"] == ALL_ROWS
    assert one["scopes"]["all"]["totals"]["mentions"] > 0
    for scope in run.SCOPES:
        a, b = one["scopes"][scope], two["scopes"][scope]
        assert a["digest"] == b["digest"]
        assert a["totals"] == b["totals"]
        assert a["semtypes"] == b["semtypes"]
        assert a["mentions_per_note"] == b["mentions_per_note"]


def test_resume_skips_finished_shards(setup: dict[str, Any]) -> None:
    whole = job(setup, "whole", 1)
    folder = setup["work"] / "runs" / "resumed"
    job(setup, "resumed", 1)
    shards = sorted((folder / "shards").glob("*.json.gz"))
    assert len(shards) == -(-DISCHARGE_ROWS // SHARD_ROWS) + -(-RADIOLOGY_ROWS // SHARD_ROWS)
    for path in shards[2:5]:
        path.unlink()
    resumed = job(setup, "resumed", 1, resume=True)
    assert resumed["scopes"]["all"]["digest"] == whole["scopes"]["all"]["digest"]
    sessions = resumed["sessions"]
    assert [s["complete"] for s in sessions] == [True, True]
    assert sessions[1]["notes_skipped_as_done"] == ALL_ROWS - 3 * SHARD_ROWS


def test_aggregates_match_a_direct_count(setup: dict[str, Any]) -> None:
    summary = job(setup, "direct", 1)
    nlp = run.build_pipeline(setup["config"])
    mentions = 0
    per_note = []
    for file in run.FILES:
        for _, text in run.read_notes(setup["notes"] / f"{file}.csv"):
            found = len(nlp(text).ents)
            mentions += found
            per_note.append(found)
    assert summary["scopes"]["all"]["totals"]["mentions"] == mentions
    assert summary["scopes"]["all"]["mentions_per_note"]["median"] == statistics.median(per_note)
    sty = summary["scopes"]["all"]["semtypes"]
    assert sum(v["mentions"] for v in sty.values()) >= mentions


def test_concept_rows_sum_the_files(setup: dict[str, Any]) -> None:
    job(setup, "rows", 1)
    records = run.load_shards(setup["work"] / "runs" / "rows")
    rows, _ = report.concept_rows(records)
    assert rows == sorted(rows, key=lambda r: (-r["all_mentions"], r["cui"]))
    for row in rows:
        assert row["all_mentions"] == row["discharge_mentions"] + row["radiology_mentions"]
        assert row["cui"].startswith("C9")


def write_tables(folder: Path, mentions: int) -> None:
    folder.mkdir()
    row = {c: 0 for c in report.CONCEPT_COLUMNS} | {
        "cui": "C9000001",
        "preferred_name": "amber spindle",
        "semantic_types": "T999",
        "all_mentions": mentions,
    }
    report.write_tsv(folder / "concepts.tsv.gz", report.CONCEPT_COLUMNS, [row])
    sty = {c: 0 for c in report.SEMTYPE_COLUMNS} | {"tui": "T999", "all_mentions": mentions}
    report.write_tsv(folder / "semtypes.tsv", report.SEMTYPE_COLUMNS, [sty])
    (folder / "manifest.json").write_text(json.dumps({"notes": 1}), encoding="utf-8")


def test_check_results_accepts_clean_results(tmp_path: Path) -> None:
    write_tables(tmp_path / "ok", run.MIN_COUNT)
    assert check_results.check(tmp_path / "ok") == []


def test_check_results_rejects_small_counts(tmp_path: Path) -> None:
    write_tables(tmp_path / "low", run.MIN_COUNT - 1)
    problems = check_results.check(tmp_path / "low")
    assert any("under 10 mentions" in p for p in problems)


def test_check_results_rejects_identifiers_and_paths(tmp_path: Path) -> None:
    folder = tmp_path / "ids"
    write_tables(folder, run.MIN_COUNT)
    (folder / "manifest.json").write_text(
        json.dumps({"slowest": [{"note_id": "1"}], "where": "D:\\data"}), encoding="utf-8"
    )
    problems = check_results.check(folder)
    assert any("forbidden keys" in p for p in problems)
    assert any("local path" in p for p in problems)


def test_check_results_rejects_extra_columns(tmp_path: Path) -> None:
    folder = tmp_path / "extra"
    write_tables(folder, run.MIN_COUNT)
    with gzip.open(folder / "concepts.tsv.gz", "wt", encoding="utf-8") as handle:
        handle.write("cui\ttext\nC9000001\tx\n")
    assert any("unexpected columns" in p for p in check_results.check(folder))


def test_check_results_allows_urls(tmp_path: Path) -> None:
    folder = tmp_path / "url"
    write_tables(folder, run.MIN_COUNT)
    (folder / "summary.md").write_text("See https://doi.org/10.13026/1n74-ne17\n", encoding="utf-8")
    assert check_results.check(folder) == []


def test_index_copies_must_cover_every_worker(setup: dict[str, Any], tmp_path: Path) -> None:
    (tmp_path / "copy-00").mkdir()
    config = setup["config"] | {"index_copies": str(tmp_path)}
    with pytest.raises(SystemExit, match="2 workers need 2 index copies; found 1"):
        run.run_job(
            tmp_path / "job",
            full_sources(setup["notes"]),
            config,
            workers=2,
            shard_rows=SHARD_ROWS,
            total_notes=ALL_ROWS,
            time_limit=60,
        )


# ---- task X2: threshold in run names, the threshold sample, pinned runs at any threshold


def test_run_names_carry_the_threshold_except_x1s_default() -> None:
    config = {"engine": "mantis", "base": "medspacy", "threshold": 0.9}
    assert run.tag(config) == "mantis"  # X1's names (probe-mantis, scaling-mantis-w08) are kept
    assert run.tag(config | {"base": "blank"}) == "mantis-blank"
    assert run.tag(config | {"threshold": 0.7}) == "mantis-j0.7"
    assert run.tag(config | {"compat": True}, always_threshold=True) == "mantis-compat-j0.9"
    assert run.tag(config, always_threshold=True) == "mantis-j0.9"
    names = {
        run.threshold_run_name(config | {"engine": e, "threshold": t})
        for e in ("mantis", "quickumls")
        for t in X2_THRESHOLDS
    }
    assert len(names) == 2 * len(X2_THRESHOLDS)
    assert run.threshold_run_name(config | {"threshold": 0.85}) == "threshold-mantis-j0.85"
    assert run.threshold_run_name(config | {"threshold": 1.0}, 2) == "threshold-mantis-j1-r2"
    assert (
        run.threshold_run_name(config | {"threshold": 0.7}, 1, "discharge")
        == "threshold-discharge-mantis-j0.7"
    )


def copy_work_without_csv(setup: dict[str, Any], tmp_path: Path) -> Path:
    """A work folder with the probe samples only: no CSV files anywhere near it."""
    work = tmp_path / "work"
    (work / "samples").mkdir(parents=True)
    for file in run.FILES:
        name = f"probe-{file}.json.gz"
        (work / "samples" / name).write_bytes((setup["work"] / "samples" / name).read_bytes())
    return work


def test_threshold_sample_is_a_seeded_subset_of_the_probe(
    setup: dict[str, Any], tmp_path: Path
) -> None:
    work = copy_work_without_csv(setup, tmp_path)
    sizes = {"discharge": 3, "radiology": 2}
    drawn = run.draw_threshold_sample(work, sizes)
    assert drawn == {"seed": run.THRESHOLD_SEED, "from": "probe", "sizes": sizes}
    first = {f: run.sample_notes(work, "threshold", f) for f in run.FILES}
    for file in run.FILES:
        probe = run.sample_notes(work, "probe", file)
        assert len(first[file]) == sizes[file]
        assert all(note in probe for note in first[file])
        assert [r for r, _ in first[file]] == sorted(r for r, _ in first[file])
    run.draw_threshold_sample(work, sizes)
    assert {f: run.sample_notes(work, "threshold", f) for f in run.FILES} == first
    with pytest.raises(SystemExit, match="the probe has 5"):
        run.draw_threshold_sample(work, {"discharge": 6, "radiology": 1})


def test_threshold_runs_pinned_at_any_threshold_without_overwriting(
    setup: dict[str, Any], tmp_path: Path
) -> None:
    work = copy_work_without_csv(setup, tmp_path)
    common = ["--work", str(work), "--base", "blank", "--stopwords", "none"]
    run.main(["threshold-sample", *common, "--sizes", *map(str, X2_SIZES)])
    index = ["--mantis-index", setup["config"]["index"]]
    for value in ("0.7", "1.0"):
        run.main(["threshold", *common, *index, "--threshold", value])
    run.main(["threshold", *common, *index, "--threshold", "0.7", "--repeat", "2"])
    run.main(["threshold", *common, *index, "--threshold", "0.7", "--file", "radiology"])
    one_file = run.summarize_run(work / "runs" / "threshold-radiology-mantis-blank-j0.7")
    assert sorted(one_file["scopes"]) == ["all", "radiology"]
    assert one_file["scopes"]["all"]["notes"] == X2_SIZES[1]
    (work / "runs" / "threshold-radiology-mantis-blank-j0.7").rename(tmp_path / "moved")
    names = sorted(p.name for p in (work / "runs").iterdir())
    assert names == [
        "threshold-mantis-blank-j0.7",
        "threshold-mantis-blank-j0.7-r2",
        "threshold-mantis-blank-j1",
    ]
    low, again, high = (run.summarize_run(work / "runs" / n) for n in names)
    for summary in (low, again, high):
        assert summary["config"]["affinity"] == run.P_CORE_MASK
        assert summary["scopes"]["all"]["notes"] == sum(X2_SIZES)
    assert low["config"]["threshold"] == X2_LOW
    assert high["config"]["threshold"] == 1.0
    assert low["scopes"]["all"]["digest"] == again["scopes"]["all"]["digest"]
    assert low["scopes"]["all"]["totals"]["mentions"] >= high["scopes"]["all"]["totals"]["mentions"]


def test_compat_turns_off_both_options_and_names_the_run(
    setup: dict[str, Any], tmp_path: Path
) -> None:
    work = copy_work_without_csv(setup, tmp_path)
    common = ["--work", str(work), "--base", "blank", "--stopwords", "none"]
    run.main(["threshold-sample", *common, "--sizes", *map(str, X2_SIZES)])
    index = ["--mantis-index", setup["config"]["index"], "--threshold", "0.7"]
    run.main(["threshold", *common, *index, "--compat"])
    folder = work / "runs" / "threshold-mantis-compat-blank-j0.7"
    assert run.read_json(folder / "config.json")["compat"] is True
    nlp = run.build_pipeline(setup["config"] | {"compat": True})
    component = nlp.get_pipe("mantis_extractor")
    settings = component._settings  # what the factory received, after validation
    assert settings.stop_at_invalid_middle is False
    assert settings.sources["umls"]["rank_by_similarity"] is False
    with pytest.raises(SystemExit, match="--compat applies to --engine mantis only"):
        run.main(["threshold", *common, "--engine", "quickumls", "--compat"])


# ---- task X11: several indexes in one run, each source counted as if alone


def job_with(setup: dict[str, Any], name: str, config: dict[str, Any]) -> dict[str, Any]:
    folder = setup["work"] / "runs" / name
    run.run_job(
        folder,
        full_sources(setup["notes"]),
        config,
        workers=1,
        shard_rows=SHARD_ROWS,
        total_notes=ALL_ROWS,
        time_limit=600,
    )
    return run.load_shards(folder)


@pytest.fixture(scope="module")
def local_index(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A second, made-up vocabulary whose terms are also fixture phrases, so it matches the
    same spans as the RRF fixture's index."""
    folder = tmp_path_factory.mktemp("local")
    (folder / "terms.tsv").write_text(
        "id\tterm\nL1\tamber spindle\nL2\tcinder whorl\n", encoding="utf-8"
    )
    (folder / "terms.toml").write_text(
        '[[file]]\npath = "terms.tsv"\ndelimiter = "\\t"\nheader = true\nquoting = false\n'
        'id = "id"\nterms = [{ column = "term", preferred = true }]\n',
        encoding="utf-8",
    )
    index = folder / "local.mantis"
    mantis_extractor.build_index_from_mapping(folder / "terms.toml", index, lowercase=True)
    return str(index)


def test_one_source_counts_doc_ents_as_before(setup: dict[str, Any]) -> None:
    # Task X11 Part A section 2: with one index, entities() is doc.ents, labelled by the bare
    # concept ID, exactly as process_batch counted before the change.
    nlp = run.build_pipeline(setup["config"])
    for file in run.FILES:
        for _, text in run.read_notes(setup["notes"] / f"{file}.csv"):
            doc = nlp(text)
            before = [(e.start_char, e.end_char, e.label_, run.categories(e)) for e in doc.ents]
            assert run.entities(doc) == before
            assert run.SPAN_GROUP not in doc.spans


def test_three_sources_equal_three_single_runs(setup: dict[str, Any], local_index: str) -> None:
    # Task X11 Part A section 2, and M5's P2: one run with three sources counts, per source,
    # what each source counts alone. Sources a and c share an index, and b's terms are fixture
    # phrases, so all three match some of the same spans; each must still count them.
    indexes = {"a": setup["config"]["index"], "b": local_index, "c": setup["config"]["index"]}
    base = setup["config"] | {"index": None}
    together = job_with(setup, "x11-together", base | {"sources": indexes})
    shared = 0
    for name, index in indexes.items():
        alone = job_with(setup, f"x11-alone-{name}", setup["config"] | {"index": index})
        for file in run.FILES:
            mine = {
                key.split(":", 1)[1]: count
                for key, count in together[file]["cui_mentions"].items()
                if key.startswith(f"{name}:")
            }
            assert mine == dict(alone[file]["cui_mentions"]), (name, file)
            notes = {
                key.split(":", 1)[1]: count
                for key, count in together[file]["cui_notes"].items()
                if key.startswith(f"{name}:")
            }
            assert notes == dict(alone[file]["cui_notes"]), (name, file)
            shared += sum(alone[file]["cui_mentions"].values())
    assert shared > 0
    a = sum(v for k, v in together["discharge"]["cui_mentions"].items() if k.startswith("a:"))
    c = sum(v for k, v in together["discharge"]["cui_mentions"].items() if k.startswith("c:"))
    assert a == c > 0  # the same spans, counted for both sources
    b = sum(v for k, v in together["discharge"]["cui_mentions"].items() if k.startswith("b:"))
    assert b > 0
    # Each note's distinct keys, in position order, add up to the per-key note counts; a run
    # with one source keeps its shards as before, without them.
    for file in run.FILES:
        record = together[file]
        assert len(record["labels"]) == len(record["pos"])
        assert record["labels"] == [sorted(set(labels)) for labels in record["labels"]]
        per_key = Counter(key for labels in record["labels"] for key in labels)
        assert per_key == record["cui_notes"]
        assert "labels" not in alone[file]


def test_mantis_index_arguments() -> None:
    # Task X11 Part A section 2: a bare path keeps today's single source; NAME=PATH, given
    # more than once, names several; mixing the forms, two bare paths and duplicate names fail.
    assert run.parse_mantis_indexes(None) == (None, None)
    assert run.parse_mantis_indexes(["x.mantis"]) == (Path("x.mantis"), None)
    assert run.parse_mantis_indexes(["ids=a.mantis", "models=b.mantis"]) == (
        None,
        {"ids": "a.mantis", "models": "b.mantis"},
    )
    assert run.parse_mantis_indexes(["only=a.mantis"]) == (None, {"only": "a.mantis"})
    for bad in (
        ["a.mantis", "b.mantis"],
        ["ids=a.mantis", "b.mantis"],
        ["ids=a.mantis", "IDS=b.mantis"],
        ["bad name=a.mantis"],
        ["ids="],
    ):
        with pytest.raises(SystemExit):
            run.parse_mantis_indexes(bad)


def test_several_sources_name_the_run() -> None:
    config = {"engine": "mantis", "base": "medspacy", "threshold": 1.0}
    sources = {"ids": "a", "models": "b", "catalog": "c"}
    assert run.tag(config | {"sources": sources}) == "mantis-ids-models-catalog-j1"
    assert run.tag(config) == "mantis-j1"


def test_ignore_syntax_lets_a_lone_number_match(tmp_path: Path) -> None:
    # Task X11 question 3: with the span rules (reference §5a), a window can't start at a
    # number token unless it has more than one token, so a 14-digit ID never matches mid-note.
    # --ignore-syntax turns the rules off for the whole component.
    (tmp_path / "ids.tsv").write_text("id\tterm\nD1\t99000000000017\n", encoding="utf-8")
    (tmp_path / "ids.toml").write_text(
        '[[file]]\npath = "ids.tsv"\ndelimiter = "\\t"\nheader = true\nquoting = false\n'
        'id = "id"\nterms = [{ column = "term", preferred = true }]\n',
        encoding="utf-8",
    )
    index = tmp_path / "ids.mantis"
    mantis_extractor.build_index_from_mapping(tmp_path / "ids.toml", index, lowercase=True)
    config = {
        "engine": "mantis",
        "base": "blank",
        "index": None,
        "sources": {"ids": str(index)},
        "threshold": 1.0,
        "stopwords": [],
    }
    text = "device 99000000000017 placed"
    with_rules = run.build_pipeline(config)
    assert run.entities(with_rules(text)) == []
    without = run.build_pipeline(config | {"ignore_syntax": True})
    assert [label for _, _, label, _ in run.entities(without(text))] == ["ids:D1"]


def test_ignore_syntax_flag_names_the_run() -> None:
    config = {"engine": "mantis", "base": "medspacy", "threshold": 1.0}
    sources = {"ids": "a", "models": "b", "catalog": "c"}
    named = config | {"sources": sources, "ignore_syntax": True}
    assert run.tag(named) == "mantis-syntaxfree-ids-models-catalog-j1"
    assert run.tag(config | {"ignore_syntax": False}) == "mantis-j1"
