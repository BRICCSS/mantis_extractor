"""Tests for bench.py's exclude filter and count check, on synthetic data only.

Expected values come from steps 4 and 5 of docs/tasks/M9-geonames.md and are worked out by hand
from the synthetic fixture crates/core/tests/fixtures/synthetic/geonames.txt (14 rows, IDs
9000001-9000014, made-up names).
"""

import json
import os
import statistics
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bench

FIXTURE = Path(__file__).resolve().parents[3] / "crates/core/tests/fixtures/synthetic/geonames.txt"
EXAMPLE_TABLE = """
[[file]]
path = "{path}"
delimiter = "\\t"
header = false
quoting = false
columns = 19
id = 0
terms = [{{ column = 1, preferred = true }}, {{ column = 2 }}]
categories = [6, {{ column = 7, prefix = "code:" }}, 8]
"""
EXCLUDE_LIMIT = 200  # step 5: under 200 entries
PA_FILTER = 'keep_if = [{ column = 6, in = ["P", "A"] }]\n'


@dataclass(frozen=True)
class Entry:
    term: str


def _mapping(tmp_path: Path, data: Path, extra: str = "") -> Path:
    path = tmp_path / "mapping.toml"
    path.write_text(EXAMPLE_TABLE.format(path=data.as_posix()) + extra, encoding="utf-8")
    return path


def _row(geonameid: str, name: str, asciiname: str, feature_class: str = "P") -> str:
    fields = [geonameid, name, asciiname, "", "1.5", "2.5", feature_class, "PPL", "XX"]
    return "\t".join(fields + [""] * 10)


def test_tally_with_and_without_exclude() -> None:
    # Step 4, Reports: match counts with and without the exclude list. Step 5: names are
    # compared exactly with a match's term.
    groups = [
        [Entry("The"), Entry("Zelbrook")],
        [Entry("The")],
        [Entry("Amber Haven"), Entry("Amber Haven"), Entry("Amber Haven")],
        [Entry("the")],  # exact comparison: lowercase "the" isn't excluded
    ]
    tally = bench.Tally()
    tally.add(groups, frozenset({"The"}))
    tally.add([[Entry("The")]], frozenset({"The"}))
    assert tally == bench.Tally(
        groups=5,
        entries=8,
        largest_group=3,
        groups_after_exclude=3,
        entries_after_exclude=5,
    )


def test_read_exclude_skips_comments_and_blank_lines(tmp_path: Path) -> None:
    # Step 5: one name per line, compared exactly (no trimming or case folding).
    path = tmp_path / "exclude.txt"
    path.write_text("# group one\nThe\n\nThis \n#Not a name\nHere\n", encoding="utf-8")
    assert bench.read_exclude(path) == frozenset({"The", "This ", "Here"})


def test_exclude_list_is_under_200_entries() -> None:
    # Step 5: keep it under 200 entries, with the proposal's function words.
    names = bench.read_exclude(bench.EXCLUDE)
    lines = [
        line
        for line in bench.EXCLUDE.read_text("utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    assert len(lines) == len(names) < EXCLUDE_LIMIT
    assert {"The", "This", "Our", "Here", "All", "For", "Among", "Thus", "Both", "During"} <= names
    assert all(name == name.strip() for name in names)


def test_count_check_on_fixture_without_keep_if(tmp_path: Path) -> None:
    # Step 4, Count check: 14 rows of 19 fields, each with a nonempty name and its own ID.
    count = bench.count_kept(_mapping(tmp_path, FIXTURE))
    assert count == bench.KeptCount(rows=14, passed_filter=14, concepts=14)


def test_count_check_on_fixture_with_keep_if(tmp_path: Path) -> None:
    # Step 4, Count check with keep_if (classes P and A): rows 9000001-5, 7, 11, 13 and 14.
    # 9000006 (H), 9000008 (empty class), 9000009 (U), 9000010 (S) and 9000012 (T) are dropped.
    count = bench.count_kept(_mapping(tmp_path, FIXTURE, PA_FILTER))
    assert count == bench.KeptCount(rows=14, passed_filter=9, concepts=9)


def test_count_check_terms_ids_and_line_ends(tmp_path: Path) -> None:
    # Step 4, Count check: a kept row needs at least one term that isn't blank after Rust's
    # trim; rows sharing an ID are one concept; CRLF and blank lines are handled as the csv
    # crate does. Worked out by hand: 7 rows, 6 pass keep_if, 3 concepts.
    rows = [
        _row("9000001", "Zelbrook", "Zelbrook"),  # kept
        _row("9000001", "", "Zelbrook North"),  # same ID: no new concept
        _row("9000002", "", ""),  # no term: left out
        _row("9000003", " " + chr(0x3000), chr(0x2003)),  # whitespace only: left out
        _row("9000004", chr(0x1C), ""),  # U+001C isn't Rust whitespace: kept
        _row("9000005", "", "Quorvale", feature_class="H"),  # fails keep_if
        _row("9000006", chr(0xA0), " Brennoch "),  # kept
    ]
    data = tmp_path / "rows.txt"
    data.write_bytes(("\r\n".join(rows[:4]) + "\r\n\r\n" + "\n".join(rows[4:])).encode("utf-8"))
    count = bench.count_kept(_mapping(tmp_path, data, PA_FILTER))
    assert count == bench.KeptCount(rows=7, passed_filter=6, concepts=3)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ('comment = "#"\n', "doesn't support \\['comment'\\]"),
        ("required = [1]\n", "doesn't support \\['required'\\]"),
    ],
)
def test_count_check_refuses_keys_it_does_not_model(
    tmp_path: Path, change: str, message: str
) -> None:
    # Step 4, Count check: a key the check doesn't model must not be silently ignored.
    with pytest.raises(ValueError, match=message):
        bench.count_kept(_mapping(tmp_path, FIXTURE, change))


def test_count_check_refuses_malformed_rows(tmp_path: Path) -> None:
    # Step 4, Count check: 19 fields per row, as the mapping's `columns` says.
    data = tmp_path / "short.txt"
    data.write_text(_row("9000001", "Zelbrook", "") + "\n9000002\tShort\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 2 is malformed"):
        bench.count_kept(_mapping(tmp_path, data))


def test_percentile_nearest_rank() -> None:
    # Step 4, Reports: p50 and p99 per document.
    values = [float(v) for v in range(1, 101)]
    assert [bench.percentile(values, q) for q in (0.5, 0.99)] == [50.0, 99.0]
    assert bench.percentile([3.0], 0.99) == bench.percentile([3.0], 0.5)


# ---------------------------------------------------------------------------------------------
# Task X4b, Part A: repeats, round orders, affinity, the JSON and --previous.
# Steps are those of docs/tasks/X4b-geonames-pinned-repeats.md.

FIGURE_BUILD_KEYS = {"returncode", "seconds"}
FIGURE_INFO_KEYS = {"term_count", "concept_count"}
FIGURE_CELL_KEYS = {
    "text",
    "vocabulary",
    "threshold",
    "docs_per_second",
    "documents",
    "timed_documents",
    "stopped_by_budget",
}
NEW_CELL_KEYS = {"repeats", "docs_per_second_min", "docs_per_second_max", "passes"}
PASS_KEYS = {
    "round",
    "position",
    "seconds",
    "docs_per_second",
    "mb_per_second",
    "p50_ms",
    "p99_ms",
    "timed_documents",
    "stopped_by_budget",
    "tally_equal",
}
SEED = 20261222
REPEATS = 5
CELLS = 12


class LoggingMatcher:
    """Returns one group with one entry named after itself, and logs every call."""

    def __init__(self, name: str, log: list[str]) -> None:
        self.name = name
        self.log = log

    def match(self, text: str) -> list[list[Entry]]:
        self.log.append(self.name)
        return [[Entry(self.name)]]


class ChangingMatcher:
    """Returns no match until its third call (warm-up, round 1, round 2), then one."""

    def __init__(self) -> None:
        self.calls = 0

    def match(self, text: str) -> list[list[Entry]]:
        self.calls += 1
        return [[Entry("Zelbrook")]] if self.calls >= 3 else []  # noqa: PLR2004


def _settings() -> bench.Settings:
    return bench.Settings(frozenset(), budget=600.0)


def _texts(documents: list[str], name: str = "synthetic") -> bench.TextSet:
    return bench.TextSet(name, documents, f"{name} documents")


def _job(vocabulary: str, matcher: bench.Matches, texts: bench.TextSet, threshold: float = 1.0):
    cell = bench.Cell(vocabulary, texts.name, threshold, len(texts.documents))
    return bench.Job(cell, matcher, texts)


def _env() -> dict[str, object]:
    return {
        "date": "2026-12-22",
        "cpu": "test CPU",
        "ram_gib": 1.0,
        "os": "test OS",
        "affinity": {"mask": "0x4", "cpus": [2], "pinned": True},
        "tool": {
            "file": "tools/geonames/bench.py",
            "sha256": "0" * 64,
            "uncommitted_changes": True,
        },
        "commit": "0" * 40,
        "code_changes": False,
        "rustc": "rustc test",
        "cli": {"build": "cargo build", "version": "mantis-extractor test"},
        "python": "3.13",
        "extension": {"version": "test", "file": "_core.pyd", "build": "test"},
    }


def _results(cells: list[bench.Cell], terms: dict[str, int], repeats: int) -> bench.Results:
    results = bench.Results(_env(), {}, "0" * 64, [_texts(["doc"])])
    for vocabulary, count in terms.items():
        results.builds[vocabulary] = {
            "measured": {"returncode": 0, "seconds": 1.5},
            "info": {"term_count": count, "concept_count": count, "file_size": 2**20},
        }
        results.counts[vocabulary] = bench.KeptCount(count, count, count)
    results.cells = cells
    results.repeats = repeats
    results.seed = SEED
    results.rounds = [[cell.key for cell in cells]]
    return results


def _cell(vocabulary: str, rate: float, tally: bench.Tally, threshold: float = 1.0) -> bench.Cell:
    cell = bench.Cell(vocabulary, "synthetic", threshold, 1)
    run = bench.TimedRun(1, 0, [1.0 / rate], stopped=False, tally=tally)
    bench.summarize(cell, [run], ["doc"])
    return cell


def test_one_repeat_keeps_the_cells_own_order() -> None:
    # A3: --repeats 1 keeps today's order, one round.
    assert bench.round_orders(4, 1, SEED) == [[0, 1, 2, 3]]


def test_round_orders_follow_the_seed() -> None:
    # A3: each round is shuffled with random.Random(seed + round); the same seed gives the
    # same orders and another seed other orders.
    orders = bench.round_orders(CELLS, REPEATS, SEED)
    assert len(orders) == REPEATS
    assert all(sorted(order) == list(range(CELLS)) for order in orders)
    assert len({tuple(order) for order in orders}) == REPEATS
    assert orders == bench.round_orders(CELLS, REPEATS, SEED)
    assert orders != bench.round_orders(CELLS, REPEATS, SEED + 1)
    with pytest.raises(ValueError, match="at least 1"):
        bench.round_orders(CELLS, 0, SEED)


def test_one_repeat_times_each_cell_after_its_own_warm_up() -> None:
    # A3: with N = 1, each cell gets its untimed pass and then its timed pass, as before.
    log: list[str] = []
    texts = _texts(["one document"])
    jobs = [_job(name, LoggingMatcher(name, log), texts) for name in ("a", "b", "c")]
    bench.time_jobs(jobs, _settings(), 1, SEED)
    assert log == ["a", "a", "b", "b", "c", "c"]
    assert [len(job.cell.passes) for job in jobs] == [1, 1, 1]


def test_repeats_warm_every_cell_first_then_time_each_once_per_round() -> None:
    # A3: with N > 1, every cell's untimed pass comes first, then N rounds in the seed's order.
    log: list[str] = []
    texts = _texts(["one document"])
    names = [f"v{i}" for i in range(CELLS)]
    jobs = [_job(name, LoggingMatcher(name, log), texts) for name in names]
    orders = bench.time_jobs(jobs, _settings(), REPEATS, SEED)
    assert orders == bench.round_orders(CELLS, REPEATS, SEED)
    assert log == names + [names[i] for order in orders for i in order]
    for i, job in enumerate(jobs):
        assert [p.round for p in job.cell.passes] == list(range(1, REPEATS + 1))
        assert [p.position for p in job.cell.passes] == [order.index(i) for order in orders]
        assert job.cell.repeats == REPEATS
        assert job.cell.same_matches_every_pass


def test_summary_is_median_range_and_pooled_percentiles() -> None:
    # A4: docs/s, s and MB/s are medians over the passes; min and max are kept; p50 and p99
    # are over every timed document of every pass; the first pass's tally is the cell's.
    documents = ["ab", "cd"]  # 4 bytes
    first, other = bench.Tally(groups=1), bench.Tally(groups=2)
    runs = [  # given out of order: summarize sorts by round
        bench.TimedRun(2, 0, [0.2, 0.2], stopped=False, tally=other),  # 5 docs/s
        bench.TimedRun(1, 1, [0.1, 0.1], stopped=False, tally=first),  # 10 docs/s
        bench.TimedRun(3, 2, [0.05, 0.05], stopped=True, tally=first),  # 20 docs/s
    ]
    cell = bench.Cell("cities500", "synthetic", 1.0, 2)
    bench.summarize(cell, runs, documents)
    assert [p.round for p in cell.passes] == [1, 2, 3]
    assert cell.docs_per_second == pytest.approx(10.0)
    assert (cell.docs_per_second_min, cell.docs_per_second_max) == pytest.approx((5.0, 20.0))
    assert cell.seconds == pytest.approx(0.2)
    assert cell.mb_per_second == pytest.approx(4 / 1e6 / 0.2)
    # Pooled, sorted: 0.05, 0.05, 0.1, 0.1, 0.2, 0.2. Nearest rank: 3rd and 6th.
    assert (cell.p50_ms, cell.p99_ms) == pytest.approx((100.0, 200.0))
    assert cell.timed_documents == len(documents)
    assert cell.stopped_by_budget
    assert cell.tally == first
    assert [p.tally_equal for p in cell.passes] == [True, False, True]
    assert not cell.same_matches_every_pass


def test_one_pass_summary_equals_the_old_figures() -> None:
    # A3: with one pass the figures are the ones the script always wrote.
    cell = bench.Cell("cities500", "synthetic", 1.0, 2)
    bench.summarize(cell, [bench.TimedRun(1, 0, [0.25, 0.75], False, bench.Tally())], ["ab", "c"])
    assert cell.seconds == pytest.approx(1.0)
    assert cell.docs_per_second == pytest.approx(2.0)
    assert cell.mb_per_second == pytest.approx(3 / 1e6)
    assert (cell.p50_ms, cell.p99_ms) == pytest.approx((250.0, 750.0))
    assert cell.docs_per_second_min == cell.docs_per_second_max == cell.docs_per_second


def test_a_pass_with_other_matches_is_reported() -> None:
    # A3: every pass is tallied; a pass whose matches differ is recorded and reported.
    job = _job("cities500", ChangingMatcher(), _texts(["Zelbrook"]))
    bench.time_jobs([job], _settings(), 2, SEED)
    assert [p.tally_equal for p in job.cell.passes] == [True, False]
    results = _results([job.cell], {"cities500": 10}, repeats=2)
    assert results.tally_mismatches == [("cities500", "synthetic", 1.0)]
    assert "**Passes with different matches:** cities500 synthetic 1.0" in bench.report(
        results, _settings()
    )
    assert bench.raw_results(results)["tally_mismatches"] == [["cities500", "synthetic", 1.0]]


class ClockMatcher:
    """One match per document. Each call moves a fake clock on by the next duration in turn,
    so the time limit stops passes at chosen documents."""

    def __init__(self, durations: list[float]) -> None:
        self.durations = durations
        self.now = 0.0

    def clock(self) -> float:
        return self.now

    def match(self, text: str) -> list[list[Entry]]:
        self.now += self.durations.pop(0)
        return [[Entry(text)]]


def test_passes_stopped_at_different_documents_have_the_same_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A3, A4: the time limit stops round 1 after 2 documents and round 2 after 3. Matching is
    # deterministic, so this must not be reported as passes with other matches, and the cell's
    # counts and figures must cover the 2 documents both passes finished (code review).
    documents = ["Zelbrook", "Quorvale", "Amber Haven", "Zelbrook"]
    # Powers of two, so the fake clock adds up exactly.
    warm, round_1, round_2 = [0.125] * 4, [0.5, 0.5], [0.25, 0.25, 0.5]
    matcher = ClockMatcher(warm + round_1 + round_2)
    monkeypatch.setattr(bench.time, "perf_counter", matcher.clock)
    job = _job("cities500", matcher, _texts(documents))
    settings = bench.Settings(frozenset(), budget=1.0)
    bench.time_jobs([job], settings, 2, SEED)
    cell = job.cell
    assert [p.timed_documents for p in cell.passes] == [2, 3]
    assert [p.stopped_by_budget for p in cell.passes] == [True, True]
    assert cell.same_matches_every_pass
    assert cell.timed_documents == 2  # noqa: PLR2004
    assert (cell.tally.groups, cell.tally.entries) == (2, 2)
    # Over the 2 shared documents: round 1 took 1.0 s (2 docs/s), round 2 0.5 s (4 docs/s).
    assert sorted([cell.docs_per_second_min, cell.docs_per_second_max]) == pytest.approx([2, 4])
    assert cell.docs_per_second == pytest.approx(3.0)
    assert cell.seconds == pytest.approx(0.75)
    shared_mb = len("ZelbrookQuorvale") / 1e6
    assert cell.mb_per_second == pytest.approx(
        statistics.median([shared_mb / 1.0, shared_mb / 0.5])
    )
    # Each pass keeps what it timed: round 2 timed 3 documents in 1.0 s.
    assert (cell.passes[1].seconds, cell.passes[1].docs_per_second) == pytest.approx((1.0, 3.0))
    results = _results([cell], {"cities500": 10}, repeats=2)
    assert results.tally_mismatches == []
    text = bench.report(results, _settings())
    assert "Every pass of every cell gave the same matches." in text
    assert "The time limit stopped the passes of cities500 synthetic 1.0 at different" in text


def test_passes_with_other_matches_over_the_shared_documents_are_still_reported() -> None:
    # A3: the comparison over the documents every pass finished still finds other matches.
    one, two = bench.Tally(groups=1), bench.Tally(groups=2)
    runs = [
        bench.TimedRun(1, 0, [0.1, 0.1], True, two, tallies=[one, two]),
        bench.TimedRun(2, 0, [0.1], True, two, tallies=[two]),
    ]
    cell = bench.Cell("cities500", "synthetic", 1.0, 3)
    bench.summarize(cell, runs, ["a", "b", "c"])
    assert cell.tally == one
    assert [p.tally_equal for p in cell.passes] == [True, False]


def test_a_timed_pass_keeps_its_running_tally() -> None:
    # A3: the running tally after each document, ending at the pass's own tally.
    job = _job("cities500", LoggingMatcher("Zelbrook", []), _texts(["a", "b", "c"]))
    run = bench._timed_pass(job, _settings(), 1, 0)  # pyright: ignore[reportPrivateUsage]
    assert [t.groups for t in run.tallies] == [1, 2, 3]
    assert run.tally_over(3) == run.tally
    assert run.tally_over(1) == bench.Tally(1, 1, 1, 1, 1)
    assert run.tally_over(0) == bench.Tally()


def test_repeats_on_the_fixture_give_the_same_matches_every_pass(tmp_path: Path) -> None:
    # A3 and A7: on the synthetic GeoNames fixture, with the real matcher, every pass gives the
    # same matches (R8.6). Zelbrook (2 places), Amber Haven (2) and Quorvale (1) are exact names.
    from mantis_extractor import Extractor, Source, Vocabulary  # noqa: PLC0415

    places = Vocabulary.from_mapping(_mapping(tmp_path, FIXTURE))
    texts = _texts(["We drove from Zelbrook to Amber Haven.", "Quorvale is quiet."])
    jobs = [
        _job("fixture", Extractor([Source(places, threshold=t, name="geonames")]), texts, t)
        for t in (1.0, 0.8)
    ]
    bench.time_jobs(jobs, _settings(), 3, SEED)
    assert all(job.cell.same_matches_every_pass for job in jobs)
    exact = jobs[0].cell.tally
    assert (exact.groups, exact.entries) == (3, 5)


def test_json_keeps_the_figures_keys_and_adds_the_new_ones() -> None:
    # A4: every key the paper's figure reads, and every key the committed results have, is
    # still written; the new keys are present.
    cell = _cell("cities500", 100.0, bench.Tally(groups=1))
    raw = json.loads(json.dumps(bench.raw_results(_results([cell], {"cities500": 10}, 1))))
    build = raw["builds"]["cities500"]
    assert set(build["measured"]) >= FIGURE_BUILD_KEYS
    assert set(build["info"]) >= FIGURE_INFO_KEYS
    assert "concepts" in raw["counts"]["cities500"]
    written = raw["cells"][0]
    assert set(written) >= FIGURE_CELL_KEYS | NEW_CELL_KEYS
    assert set(written["passes"][0]) == PASS_KEYS
    assert {"repeats", "seed", "rounds", "tally_mismatches"} <= set(raw)
    assert raw["rounds"] == [[["cities500", "synthetic", 1.0]]]
    committed = json.loads((bench.HERE / "results" / "benchmark.json").read_text("utf-8"))
    assert set(raw) >= set(committed) - {"previous"}  # "previous" is written only with --previous
    assert set(written) >= set(committed["cells"][0])


def test_report_adds_range_and_repeats_only_with_repeats() -> None:
    # A5: a Range column and the repeats line only when N > 1; the affinity line always.
    cell = _cell("cities500", 100.0, bench.Tally(groups=1))
    one = bench.report(_results([cell], {"cities500": 10}, 1), _settings())
    five = bench.report(_results([cell], {"cities500": 10}, 5), _settings())
    assert "| Range |" not in one
    assert "**Repeats:**" not in one
    assert "| Range |" in five
    assert f"- **Repeats:** 5 timed passes per cell, in 5 rounds shuffled with seed {SEED}" in five
    assert "Every pass of every cell gave the same matches." in five
    for text in (one, five):
        assert "- **Affinity:** logical CPU 2 (mask 0x4)" in text
        assert "with uncommitted changes to the benchmark's tools" in text


def test_previous_run_comparison() -> None:
    # A6: ratios, equal and unequal matches, and both answers of the "falls steadily" line.
    same, more = bench.Tally(groups=1, entries=1), bench.Tally(groups=2, entries=2)
    cells = [
        _cell("small", 100.0, same),
        _cell("large", 80.0, more),
        _cell("small", 90.0, same, threshold=0.9),
        _cell("large", 95.0, more, threshold=0.9),
    ]
    results = _results(cells, {"large": 1000, "small": 10}, 1)
    previous = {
        "environment": {"commit": "2b5e9be01d94", "date": "2026-12-21", "cpu": "test CPU"},
        "cells": [
            {"vocabulary": "small", "text": "synthetic", "threshold": 1.0, "docs_per_second": 50.0,
             "tally": asdict(same)},
            {"vocabulary": "large", "text": "synthetic", "threshold": 1.0, "docs_per_second": 60.0,
             "tally": asdict(same)},
        ],
    }  # fmt: skip
    lines = bench.comparison(results, previous)
    text = "\n".join(lines)
    assert "Previous run: commit `2b5e9be`, 2026-12-21, test CPU, affinity not recorded" in text
    assert "1 timed pass per cell" in text
    assert f"| small | 1.0 | 50 | 100 | 100{bench.DASH}100 | 2.00 | yes |" in text
    assert (
        f"| large | 1.0 | 60 | 80 | 80{bench.DASH}80 | 1.33 | no: groups 1 → 2, entries 1 → 2 |"
        in text
    )
    assert "| small | 0.9 |" not in text  # no previous cell at 0.9
    assert (
        "- At 1.0: this run falls steadily as the term count grows; the previous run doesn't "
        "fall steadily: large (60) is not slower than small (50)."
    ) in lines
    assert (
        "- At 0.9: this run doesn't fall steadily: large (95) is not slower than small (90)."
    ) in lines
    results.previous = previous
    assert "## Compared with the previous run" in bench.report(results, _settings())
    assert bench.raw_results(results)["previous"] == {
        "commit": "2b5e9be01d94",
        "date": "2026-12-21",
    }


def test_affinity_masks_and_cpu_lists() -> None:
    # A2: the mask and the list of logical CPUs, both ways, and the short form in the report.
    assert bench.cpus_from_mask(0x4) == [2]
    assert bench.mask_from_cpus([0, 1, 5]) == 0b100011  # noqa: PLR2004
    assert bench.cpus_from_mask(bench.mask_from_cpus([3, 7, 8])) == [3, 7, 8]
    assert bench.describe_cpus([0, 1, 2, 3, 8]) == "0-3, 8"
    assert bench.describe_cpus([2]) == "2"


def test_affinity_of_this_process() -> None:
    # A2: read from the operating system; compared with os.sched_getaffinity where it exists.
    found = bench.affinity()
    cpus = found["cpus"]
    assert found["mask"] == hex(bench.mask_from_cpus(cpus))
    assert cpus
    assert all(0 <= cpu < (os.cpu_count() or 1) for cpu in cpus)
    if hasattr(os, "sched_getaffinity") and sys.platform != "win32":
        assert cpus == sorted(os.sched_getaffinity(0))


@pytest.mark.skipif(sys.platform != "win32", reason="start /affinity is Windows only")
def test_affinity_of_a_process_started_pinned() -> None:
    # A2 and Part B: a process started with `start /affinity 4` reads logical CPU 2, pinned.
    if (os.cpu_count() or 1) < 3:  # noqa: PLR2004
        pytest.skip("needs at least 3 logical CPUs")
    code = (
        f"import sys, json; sys.path.insert(0, {str(Path(bench.__file__).parent)!r}); "
        "import bench; print(json.dumps(bench.affinity()))"
    )
    command = [
        "cmd",
        "/c",
        "start",
        "",
        "/b",
        "/wait",
        "/affinity",
        "4",
        sys.executable,
        "-c",
        code,
    ]
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    assert json.loads(result.stdout) == {"mask": "0x4", "cpus": [2], "pinned": True}
