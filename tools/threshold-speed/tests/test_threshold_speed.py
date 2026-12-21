"""Offline tests for tools/threshold-speed (task X2) on synthetic times only.

Every run file here is made up: positions instead of documents, made-up PMIDs and rows, no text.

    uv run pytest tools/threshold-speed/tests
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import os
import random
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import collect
import common
import measure
import pilot
import plot

HERE = Path(__file__).resolve().parents[1]
EXACT = 1e-9
MIMIC_POOL = 1_000
REPEAT = 2
LOW = 0.7


def docs(times: list[tuple[float, float]], tokens: list[int] | None = None) -> collect.Pairs:
    return [
        (
            common.Doc(str(i), q, tokens[i] if tokens else 100, 10),
            common.Doc(str(i), s, tokens[i] if tokens else 100, 10),
        )
        for i, (q, s) in enumerate(times)
    ]


# ---- pilot


def test_pilot_picks_the_smallest_n_at_constant_ratio() -> None:
    # Every document 4x faster with Mantis Extractor: any subset gives 4.0, so 50 is enough.
    chooser = random.Random(1)
    pairs = docs([(4 * t, t) for t in (chooser.uniform(0.001, 0.1) for _ in range(500))])
    table = pilot.half_widths(pairs, pilot.SIZES_A, "constant")
    assert all(row["half_width"] < EXACT for row in table)
    assert pilot.smallest(table, "half_width") == pilot.SIZES_A[0]


def test_pilot_half_width_shrinks_with_n_and_needs_more_documents_when_noisy() -> None:
    chooser = random.Random(2)
    pairs = docs([(chooser.choice((1.0, 9.0)) * t, t) for t in [0.01] * 2_000])
    table = pilot.half_widths(pairs, pilot.SIZES_A, "noisy")
    widths = [row["half_width"] for row in table]
    assert widths == sorted(widths, reverse=True)
    chosen = pilot.smallest(table, "half_width")
    assert chosen is not None
    assert chosen > pilot.SIZES_A[0]
    assert all(row["half_width"] > pilot.TARGET for row in table if row["n"] < chosen)
    # The finite-population correction only ever widens the interval.
    assert all(r["half_width_corrected"] >= r["half_width"] for r in table)


def test_pilot_scales_mimic_sizes_up_to_a_multiple_of_50() -> None:
    assert [pilot.scaled(n, MIMIC_POOL) for n in (200, 600, 800, MIMIC_POOL)] == [
        250, 750, MIMIC_POOL, MIMIC_POOL,
    ]  # fmt: skip


def test_cost_model_interpolates_between_measured_thresholds(tmp_path: Path) -> None:
    for engine in common.ENGINES:
        for t, seconds in ((0.7, 8.0), (0.8, 4.0), (0.9, 2.0), (1.0, 1.0)):
            write_accuracy(tmp_path / f"{engine}-all-none-j{t:g}.json.gz", [seconds] * 3)
    factors = pilot.cost_model(tmp_path)
    assert factors["mantis"]["0.9"] == 1.0
    assert factors["mantis"]["0.7"] == pytest.approx(4.0)
    assert factors["mantis"]["0.85"] == pytest.approx(math.sqrt(2.0))


# ---- pairing, bootstrap, slope, buckets


def test_pairing_follows_keys_not_order() -> None:
    quickumls = [common.Doc("a", 4.0, 1, 1), common.Doc("b", 6.0, 1, 1)]
    mantis = [common.Doc("b", 2.0, 1, 1), common.Doc("a", 1.0, 1, 1)]
    pairs = common.pair(quickumls, mantis)
    assert [(q.key, s.key) for q, s in pairs] == [("a", "a"), ("b", "b")]
    assert common.ratio(pairs) == pytest.approx(10.0 / 3.0)
    with pytest.raises(SystemExit, match="same documents"):
        common.pair(quickumls, [common.Doc("a", 1.0, 1, 1), common.Doc("c", 1.0, 1, 1)])


def test_bootstrap_is_fixed_by_the_seed() -> None:
    chooser = random.Random(3)
    pairs = docs([(chooser.uniform(1, 5), chooser.uniform(0.5, 1)) for _ in range(200)])
    first = collect.bootstrap(pairs, "A-0.7", draws=300)
    assert first == collect.bootstrap(pairs, "A-0.7", draws=300)
    assert first != collect.bootstrap(pairs, "A-0.8", draws=300)
    low, high = first
    assert low < common.ratio(pairs) < high


def rising(sign: float) -> dict[float, collect.Pairs]:
    """Synthetic cell whose speedup grows (sign 1) or shrinks (sign -1) with the threshold."""
    chooser = random.Random(4)
    base = [(chooser.uniform(0.5, 1.5), chooser.uniform(0.9, 1.1)) for _ in range(100)]
    return {t: docs([(q * math.exp(sign * 3 * t), s) for q, s in base]) for t in common.THRESHOLDS}


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_trend_slope_has_the_sign_of_the_change(sign: float) -> None:
    found = collect.trend(rising(sign), "t", draws=200)
    assert found["slope_log_speedup_per_unit_threshold"] == pytest.approx(3 * sign)
    assert math.copysign(1, found["ci_low"]) == math.copysign(1, found["ci_high"]) == sign
    assert len(found["step_ratios"]) == len(common.THRESHOLDS) - 1
    assert all(v == pytest.approx(math.exp(sign * 0.15)) for v in found["step_ratios"].values())


def test_length_rows_leave_out_buckets_under_ten_documents() -> None:
    tokens = [100] * 12 + [600] * 9 + [3_000] * 10
    pairs = docs([(2.0, 1.0)] * len(tokens), tokens)
    rows, omitted = collect.length_rows([pairs], 0.7)
    assert [(r["bucket"], r["documents"]) for r in rows] == [("under 250", 12), ("2.5k-5k", 10)]
    assert omitted == ["250-1k at 0.70 (9 documents)"]


def test_bucket_edges_match_x1() -> None:
    assert [common.bucket_of(n) for n in (0, 249, 250, 999, 1_000, 2_499, 2_500, 4_999, 5_000)] == [
        0, 0, 1, 1, 2, 2, 3, 3, 4,
    ]  # fmt: skip


def test_run_order_is_shuffled_and_fixed() -> None:
    order = [measure.run_name(i) for i in measure.plan()]
    assert order == [measure.run_name(i) for i in measure.plan()]
    assert len(order) == len(set(order)) == 42 + 18
    assert order[:42] != sorted(order[:42])
    assert all(name.endswith("-r2") for name in order[42:])


# ---- collect, end to end on made-up runs


def write_accuracy(path: Path, seconds: list[float], mentions: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    documents = [
        {"pmid": f"9{i:06d}", "seconds": s, "groups": [[0, 3, [["C9000001", 1.0, 1]]]] * mentions}
        for i, s in enumerate(seconds)
    ]
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump({"meta": {"complete": True}, "documents": documents}, handle)


def write_mimic(folder: Path, file: str, ns: list[int], tokens: list[int]) -> None:
    (folder / "shards").mkdir(parents=True, exist_ok=True)
    (folder / "sessions.json").write_text(json.dumps([{"complete": True}]), encoding="utf-8")
    shard = {
        "digests": [f"{i:08x}" for i in range(len(ns))],
        "rows": [100 + 3 * i for i in range(len(ns))],
        "comp_ns": ns,
        "tokens": tokens,
        "mentions": [3] * len(ns),
        "errors": {},
    }
    with gzip.open(folder / "shards" / f"{file}-00000.json.gz", "wt", encoding="utf-8") as handle:
        json.dump(shard, handle)


COMPAT_SLOWER = 1.25  # the made-up compat runs take this much longer than the defaults


def made_up_work(tmp_path: Path, repeat_drift: float = 1.0, compat: bool = False) -> Path:
    work = tmp_path / "work"
    chooser = random.Random(5)
    n = {"A": 30, "B": 25, "C": 20}
    lengths = {
        "A": [chooser.randint(150, 400) for _ in range(n["A"])],
        "B": [chooser.randint(100, 300) for _ in range(n["B"])],
        "C": [chooser.randint(1_200, 6_000) for _ in range(n["C"])],
    }
    base = {c: [chooser.uniform(0.5, 1.5) for _ in range(n[c])] for c in n}
    common.write_json(work / "medmentions-tokens.json", {"tokens": lengths["A"] + [1] * 5})
    for t in common.THRESHOLDS:
        for repeat in (1, 2):
            if repeat == REPEAT and t not in common.REPEATED:
                continue
            drift = repeat_drift if repeat == REPEAT else 1.0
            engines = [("quickumls", 2 + 4 * t), ("mantis", 1.0)]
            if compat and repeat == 1:
                engines.append((collect.COMPAT, COMPAT_SLOWER))
            for engine, factor in engines:
                write_accuracy(
                    collect.accuracy_path(work, engine, t, repeat),
                    [b * factor * drift / 1000 for b in base["A"]],
                )
                for cell in ("B", "C"):
                    write_mimic(
                        collect.mimic_path(work, cell, engine, t, repeat),
                        common.MIMIC_FILE[cell],
                        [int(b * factor * drift * 1e6) for b in base[cell]],
                        lengths[cell],
                    )
    return work


def test_collect_writes_checked_aggregates(tmp_path: Path) -> None:
    work = made_up_work(tmp_path)
    out = tmp_path / "results"
    manifest = collect.collect(work, out, draws=50)
    assert sorted(p.name for p in out.iterdir()) == [
        "length.csv", "length.svg", "manifest.json", "speedup.csv", "speedup.svg", "summary.md",
        "times.svg",
    ]  # fmt: skip
    assert collect.check(out) == []
    with (out / "speedup.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3 * len(common.THRESHOLDS)
    first = next(r for r in rows if r["series"].startswith("A") and r["threshold"] == "0.7")
    assert float(first["speedup"]) == pytest.approx(2 + 4 * 0.7)
    assert float(first["ci_low"]) <= float(first["speedup"]) <= float(first["ci_high"])
    for cell in common.CELLS:
        assert manifest["cells"][cell]["trend"]["slope_log_speedup_per_unit_threshold"] > 0
    assert all(abs(r["mantis"]["difference"]) < EXACT for r in manifest["repeats"].values())
    # Cell C's notes are 1,200-6,000 tokens: the pooled table has their buckets, cell C has none
    # under 250.
    assert not any(r["bucket"] == "under 250" for r in manifest["length"]["by_cell"]["C"])
    text = (out / "manifest.json").read_text(encoding="utf-8")
    assert "9000000" not in text  # no PMIDs
    assert '"rows"' not in text  # no CSV row positions
    assert '"key"' not in text


def test_collect_stops_on_a_repeat_that_drifts(tmp_path: Path) -> None:
    work = made_up_work(tmp_path, repeat_drift=1.03)
    with pytest.raises(SystemExit, match="not writing results"):
        collect.collect(work, tmp_path / "results", draws=20)
    assert not (tmp_path / "results").exists()


def test_check_fails_on_small_buckets_identifiers_and_paths(tmp_path: Path) -> None:
    folder = tmp_path / "bad"
    folder.mkdir()
    collect.write_csv(
        folder / "length.csv",
        collect.LENGTH_COLUMNS,
        [{"threshold": 0.7, "bucket_index": 0, "bucket": "under 250", "documents": 9,
          "speedup": 2.0, "quickumls_ms": 2.0, "mantis_ms": 1.0}],
    )  # fmt: skip
    collect.write_csv(
        folder / "per_doc.csv", ("note_id", "seconds"), [{"note_id": 1, "seconds": 1}]
    )
    (folder / "manifest.json").write_text(
        json.dumps({"where": "C:\\data", "b": [{"bucket": "x", "documents": 3}]}), encoding="utf-8"
    )
    problems = collect.check(folder)
    assert any("length.csv: 1 buckets under 10" in p for p in problems)
    assert any("per_doc.csv: forbidden columns" in p for p in problems)
    assert any("manifest.json: buckets under 10" in p for p in problems)
    assert any("local path" in p for p in problems)


# ---- plot


def write_plot_csv(path: Path, with_interval: bool) -> None:
    columns = [
        "series",
        "threshold",
        "statistic",
        "quickumls_ms",
        "mantis_ms",
        "documents",
        "source",
    ]
    if with_interval:
        columns += ["ci_low", "ci_high"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for t, q in ((LOW, 30.0), (0.85, 12.0), (1.0, 5.0)):
            row: list[Any] = ["Made-up cell", t, "mean", q, 10.0 if t == LOW else 2.0, 10, "test"]
            if with_interval:
                speedup = q / row[4]
                row += [speedup * 0.95, speedup * 1.05]
            writer.writerow(row)


@pytest.mark.parametrize("with_interval", [False, True])
def test_plot_draws_with_and_without_intervals(tmp_path: Path, with_interval: bool) -> None:
    path = tmp_path / "points.csv"
    write_plot_csv(path, with_interval)
    series = plot.read(path)
    svg = plot.speedup_chart(series, "Test")
    assert svg.startswith("<svg")
    assert svg.count("<circle") == 2 * 3  # a marker and its ring per point
    assert ("Whiskers" in svg) is with_interval
    assert ("95% " in svg) is with_interval
    assert plot.times_chart(series, "Test").startswith("<svg")


def test_plot_draws_the_length_chart(tmp_path: Path) -> None:
    path = tmp_path / "length.csv"
    rows = [
        {"threshold": t, "bucket_index": i, "bucket": common.bucket_label(i), "documents": 12,
         "speedup": 2.0 + i + t, "quickumls_ms": 1.0, "mantis_ms": 1.0}
        for t in collect.LENGTH_THRESHOLDS for i in (0, 1, 3)
    ]  # fmt: skip
    collect.write_csv(path, collect.LENGTH_COLUMNS, rows)
    svg = plot.length_chart(plot.read_length(path), "Test")
    for label in ("Jaccard 0.70", "Jaccard 1.00", "2.5k-5k", "Document length"):
        assert label in svg
    assert svg.count("<circle") == 2 * 9


def test_plot_draws_existing_csv_as_before(tmp_path: Path) -> None:
    series = plot.read(HERE / "existing.csv")
    committed = HERE / "results"
    assert plot.speedup_chart(series, "Existing measurements") == (
        committed / "speedup.svg"
    ).read_text(encoding="utf-8")
    assert plot.times_chart(series, "Existing measurements") == (committed / "times.svg").read_text(
        encoding="utf-8"
    )


def test_collect_adds_the_compat_series(tmp_path: Path) -> None:
    work = made_up_work(tmp_path, compat=True)
    out = tmp_path / "results"
    manifest = collect.collect(work, out, draws=50)
    for name in ("speedup-compat.csv", "speedup-compat.svg", "times-compat.svg"):
        assert (out / name).exists()
    assert collect.check(out) == []
    row = manifest["compat"]["A"]["thresholds"]["0.7"]
    assert row["compat_over_default_time"] == pytest.approx(COMPAT_SLOWER)
    assert row["speedup"] == pytest.approx(row["default_speedup"] / COMPAT_SLOWER)
    assert "## Compat series" in (out / "summary.md").read_text(encoding="utf-8")
    with (out / "speedup-compat.csv").open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == len(common.CELLS) * len(common.THRESHOLDS)


def test_collect_without_compat_writes_no_compat_files(tmp_path: Path) -> None:
    out = tmp_path / "results"
    manifest = collect.collect(made_up_work(tmp_path), out, draws=20)
    assert manifest["compat"] is None
    assert not list(out.glob("*compat*"))


def test_a_partial_compat_series_stops_collect(tmp_path: Path) -> None:
    work = made_up_work(tmp_path, compat=True)
    collect.accuracy_path(work, collect.COMPAT, 0.85).unlink()
    with pytest.raises(SystemExit, match="partial: 20 of 21"):
        collect.collect(work, tmp_path / "results", draws=20)


# ---- builds (task X3)

BUILD_FASTER = 4.0  # the made-up second build's speedup


def made_up_builds(tmp_path: Path, different: bool = False) -> Path:
    """Two builds' work folders and the shared QuickUMLS runs, as measure.py lays them out."""
    work = tmp_path / "builds"
    for name in ("base", "quick"):
        made_up_work(tmp_path / name).rename(tmp_path / f"{name}-work")
    for name in ("base", "quick"):
        shutil.copytree(tmp_path / f"{name}-work", work / name)
        for path in [*(work / name).glob("*/probe/*"), *(work / name).glob("mimic/runs/*")]:
            if "quickumls" in path.name:
                target = work / "quickumls" / path.relative_to(work / name)
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    shutil.rmtree(path) if path.is_dir() else path.unlink()
                else:
                    path.rename(target)
    for path in (work / "quick").glob("*/probe/mantis-*"):
        run = common.read_json(path)
        for doc in run["documents"]:
            doc["seconds"] /= BUILD_FASTER
            if different:
                doc["groups"][0][1] = 4
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            json.dump(run, handle)
    return work


def test_collect_builds_compares_each_build_with_the_first(tmp_path: Path) -> None:
    out = tmp_path / "results"
    manifest = collect.collect_builds(made_up_builds(tmp_path), out, ["base", "quick"], draws=20)
    assert sorted(p.name for p in out.iterdir()) == [
        "base", "builds.csv", "manifest.json", "quick", "summary.md",
    ]  # fmt: skip
    quick = {
        (r["cell"], r["threshold"]): r for r in manifest["measurements"] if r["build"] == "quick"
    }
    assert len(quick) == len(common.CELLS) * len(common.THRESHOLDS)
    assert quick["A", LOW]["speedup_over_first_build"] == pytest.approx(BUILD_FASTER)
    assert quick["A", LOW]["speedup_over_quickumls"] == pytest.approx(BUILD_FASTER * (2 + 4 * LOW))
    assert quick["B", LOW]["speedup_over_first_build"] == pytest.approx(1.0)
    assert all(r["same_results"] for r in manifest["measurements"])
    text = (out / "quick" / "summary.md").read_text(encoding="utf-8")
    assert text.startswith("# X3: speed against the Jaccard threshold, build quick\n")
    assert "X3-prefix-signature.md" in text


def test_collect_builds_reports_different_results(tmp_path: Path) -> None:
    work = made_up_builds(tmp_path, different=True)
    manifest = collect.collect_builds(work, tmp_path / "results", ["base", "quick"], draws=20)
    different = {(r["cell"], r["build"]) for r in manifest["measurements"] if not r["same_results"]}
    assert different == {("A", "quick")}


def test_collect_builds_with_one_build_compares_only_with_quickumls(tmp_path: Path) -> None:
    out = tmp_path / "results"
    collect.collect_builds(made_up_builds(tmp_path), out, ["base"], draws=20)
    text = (out / "summary.md").read_text(encoding="utf-8")
    assert "over base" not in text.lower()
    tables = [line for line in text.splitlines() if line.startswith("|")]
    header = "| Threshold | QuickUMLS ms | Mantis Extractor ms | Mantis Extractor over QuickUMLS |"
    assert header in tables
    assert "| Cell | Threshold | Mantis Extractor, repeat |" in tables
    assert not any("|  |" in line for line in tables)


def test_builds_plan_runs_quickumls_once_and_every_build() -> None:
    items = measure.plan_builds(["base", "filter"])
    names = [measure.run_name(i) for i in items]
    assert len(names) == len(set(names)) == 3 * len(common.CELLS) * (7 + 3)
    assert names == [measure.run_name(i) for i in measure.plan_builds(["base", "filter"])]
    assert "A-mantis-filter-0.7" in names
    assert "C-quickumls-1-r2" in names
    estimates = {"A-mantis-0.7": 5.0}
    item = {"cell": "A", "engine": "mantis", "build": "filter", "threshold": 0.7, "repeat": 2}
    assert measure.estimate_of(estimates, item) == estimates["A-mantis-0.7"]
    assert measure.run_work(Path("w"), item) == Path("w/filter")
    assert measure.run_work(Path("w"), item | {"engine": "quickumls", "build": None}) == Path(
        "w/quickumls"
    )


def test_a_build_is_selected_by_its_folder(tmp_path: Path) -> None:
    build = measure.parse_build(f"filter={tmp_path}@f80")
    assert build == {"name": "filter", "site": str(tmp_path), "filter": "f80"}
    env = measure.build_environment({"PYTHONPATH": "other", measure.FILTER_VARIABLE: "x"}, build)
    assert env["PYTHONPATH"] == os.pathsep.join([str(tmp_path.resolve()), "other"])
    assert env[measure.FILTER_VARIABLE] == "f80"
    plain = measure.build_environment(env, None)  # QuickUMLS's runs
    assert measure.FILTER_VARIABLE not in plain
    for bad in ("filter", "=x", "quickumls=x", "a b=x"):
        with pytest.raises(argparse.ArgumentTypeError):
            measure.parse_build(bad)


def test_default_commands_still_use_the_m10a_index(tmp_path: Path) -> None:
    args = argparse.Namespace(
        work=tmp_path, python_a="a", python_mimic="m", time_limit=60.0, sizes={"A": 5},
        mantis_index=measure.MANTIS_INDEX,
    )  # fmt: skip
    for item in measure.plan():
        found = measure.command(args, item, 1.0)
        index = measure.MANTIS_INDEX if item["engine"] == "mantis" else measure.QUICKUMLS_INDEX
        assert index in found
        assert found[found.index("--work") + 1].startswith(str(tmp_path))


def test_compat_plan_covers_every_cell_and_threshold_once() -> None:
    names = [measure.run_name(i) for i in measure.plan("compat")]
    assert len(names) == len(set(names)) == len(common.CELLS) * len(common.THRESHOLDS)
    assert all("-mantis-compat-" in n for n in names)
    assert names == [measure.run_name(i) for i in measure.plan("compat")]
    assert names != sorted(names)
