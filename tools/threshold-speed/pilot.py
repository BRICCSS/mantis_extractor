"""Task X2 step 2: choose each cell's sample size from runs already saved, with no new runs.

For each cell, the saved per-document times of both engines (M7 at 0.7 and 0.9 for cell A, the
X1 probe at 0.9 for cells B and C) give the speedup over every saved document. For each n,
2,000 random subsets of n documents without replacement give the spread of the speedup at that
n; the half-width is half the 2.5-97.5 percentile range over the full speedup. The chosen n is
the smallest with a half-width of at most 5% (the larger of 0.7 and 0.9 for cell A; for B and C
times 1.25, rounded up to a multiple of 50, because 0.7 wasn't measured there).

Subsets of n from N saved documents vary less than samples of n from the whole corpus, by the
finite-population factor sqrt((N - n) / (N - 1)). The half-width corrected for it is reported
too, for reading the results, but the choice follows the uncorrected rule (maintainer's decision,
2026-12-12: the corrected sizes would have taken step 3 past its 3-hour limit).

Cell A also checks that the first n documents in saved order (what run.py --count runs) give a
speedup inside the random subsets' 2.5-97.5 range.

Then it estimates step 3's time from the chosen sizes. Writes target/x2/pilot.json.

    uv run python tools/threshold-speed/pilot.py
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common

SIZES_A = (50, 100, 150, 200, 300, 400, 600, 800)
SIZES_MIMIC = (*SIZES_A, 1_000)
DRAWS = 2_000
TARGET = 0.05
MIMIC_FACTOR = 1.25
ROUND_TO = 50
# Seconds per process outside the timed documents, a rough allowance: loading spaCy or
# medspaCy, opening the index, the warm-up (cell A adds its 50 warm-up documents to this).
START_SECONDS = {"A": 15.0, "B": 25.0, "C": 25.0}


def half_widths(
    pairs: list[tuple[common.Doc, common.Doc]], sizes: tuple[int, ...], label: str
) -> list[dict[str, Any]]:
    whole = common.ratio(pairs)
    total = len(pairs)
    rows = []
    for n in sizes:
        if n > total:
            continue
        chooser = random.Random(f"{common.SEED}-pilot-{label}-{n}")
        ratios = common.subset_ratios(pairs, n, DRAWS, chooser)
        low, high = common.quantile(ratios, 0.025), common.quantile(ratios, 0.975)
        width = (high - low) / 2 / whole
        corrected = width * math.sqrt((total - 1) / (total - n)) if n < total else math.inf
        rows.append(
            {
                "n": n,
                "low": low,
                "high": high,
                "half_width": width,
                "half_width_corrected": corrected,
            }
        )
    return rows


def smallest(rows: list[dict[str, Any]], key: str) -> int | None:
    for row in rows:
        if row[key] <= TARGET:
            return row["n"]
    return None


def scaled(n: int, cap: int) -> int:
    return min(cap, ROUND_TO * math.ceil(n * MIMIC_FACTOR / ROUND_TO))


def cost_model(m7: Path) -> dict[str, dict[str, float]]:
    """Each engine's total time at each threshold relative to 0.9, from M7's four thresholds;
    0.75, 0.85 and 0.95 are interpolated on a log scale (as the proposal's cost model)."""
    out: dict[str, dict[str, float]] = {}
    for engine in common.ENGINES:
        totals = {
            t: math.fsum(
                d.seconds for d in common.accuracy_run(m7 / f"{engine}-all-none-j{t:g}.json.gz")
            )
            for t in (0.7, 0.8, 0.9, 1.0)
        }
        known = {t: v / totals[0.9] for t, v in totals.items()}
        factors = {}
        for t in common.THRESHOLDS:
            if t in known:
                factors[common.threshold_name(t)] = known[t]
                continue
            below = max(k for k in known if k < t)
            above = min(k for k in known if k > t)
            share = (t - below) / (above - below)
            factors[common.threshold_name(t)] = math.exp(
                math.log(known[below]) * (1 - share) + math.log(known[above]) * share
            )
        out[engine] = factors
    return out


def estimate(
    cells: dict[str, dict[str, Any]], factors: dict[str, dict[str, float]]
) -> dict[str, Any]:
    """Seconds per (cell, engine, threshold) run, and in total for the 42 runs and 18 repeats."""
    runs: dict[str, float] = {}
    for cell, info in cells.items():
        for engine in common.ENGINES:
            per_doc = info["seconds_per_document_at_0.9"][engine]
            for t in common.THRESHOLDS:
                timed = per_doc * factors[engine][common.threshold_name(t)] * info["n"]
                start = START_SECONDS[cell]
                if cell == "A":
                    start += per_doc * factors[engine][common.threshold_name(t)] * 50
                runs[f"{cell}-{engine}-{common.threshold_name(t)}"] = timed + start
    main = math.fsum(runs.values())
    repeats = math.fsum(v for k, v in runs.items() if float(k.rsplit("-", 1)[1]) in common.REPEATED)
    by_engine = {
        e: math.fsum(v for k, v in runs.items() if k.split("-")[1] == e) for e in common.ENGINES
    }
    return {
        "per_run_seconds": runs,
        "main_seconds": main,
        "repeat_seconds": repeats,
        "total_seconds": main + repeats,
        "total_hours": (main + repeats) / 3600,
        "main_seconds_by_engine": by_engine,
    }


def pilot(m7: Path, mimic: Path) -> dict[str, Any]:
    cells: dict[str, dict[str, Any]] = {}
    # Cell A: M7, all index, no filter, same tokens.
    rows_a: dict[str, Any] = {}
    chosen_a = []
    for t in (0.7, 0.9):
        paths = {e: m7 / f"{e}-all-none-j{t:g}.json.gz" for e in common.ENGINES}
        if len({common.accuracy_pmid_digest(p) for p in paths.values()}) != 1:
            raise SystemExit(f"M7 runs at {t} don't hold the same documents in the same order")
        pairs = common.pair(*(common.accuracy_run(paths[e]) for e in common.ENGINES))
        table = half_widths(pairs, SIZES_A, f"A-{t:g}")
        chosen_a.append(smallest(table, "half_width") or SIZES_A[-1])
        rows_a[common.threshold_name(t)] = {
            "documents": len(pairs),
            "speedup": common.ratio(pairs),
            "table": table,
            "smallest_n": smallest(table, "half_width"),
            "smallest_n_corrected": smallest(table, "half_width_corrected"),
            "pairs": pairs,
        }
    n_a = max(chosen_a)
    order_checks = {}
    for name, info in rows_a.items():
        pairs = info.pop("pairs")
        chooser = random.Random(f"{common.SEED}-pilot-order-{name}-{n_a}")
        ratios = common.subset_ratios(pairs, n_a, DRAWS, chooser)
        first = common.ratio(pairs[:n_a])
        low, high = common.quantile(ratios, 0.025), common.quantile(ratios, 0.975)
        order_checks[name] = {
            "first_n": first,
            "low": low,
            "high": high,
            "inside": low <= first <= high,
        }
        info["seconds_per_document_first_n"] = {
            "quickumls": math.fsum(q.seconds for q, _ in pairs[:n_a]) / n_a,
            "mantis": math.fsum(s.seconds for _, s in pairs[:n_a]) / n_a,
        }
    cells["A"] = {
        "source": "M7 runs (all index, no filter, same tokens)",
        "thresholds": rows_a,
        "n": n_a,
        "first_n_check": order_checks,
        "seconds_per_document_at_0.9": rows_a["0.9"]["seconds_per_document_first_n"],
    }
    # Cells B and C: the X1 probe at 0.9.
    for cell, file in common.MIMIC_FILE.items():
        pairs = common.pair(
            common.mimic_run(mimic / "probe-quickumls", file),
            common.mimic_run(mimic / "probe-mantis", file),
        )
        table = half_widths(pairs, SIZES_MIMIC, f"{cell}-0.9")
        plain = smallest(table, "half_width")
        corrected = smallest(table, "half_width_corrected")
        base = plain or SIZES_MIMIC[-1]
        cells[cell] = {
            "source": f"X1 probe at 0.9, {file}",
            "thresholds": {
                "0.9": {
                    "documents": len(pairs),
                    "speedup": common.ratio(pairs),
                    "table": table,
                    "smallest_n": plain,
                    "smallest_n_corrected": corrected,
                }
            },
            "n_at_0.9": base,
            "n": scaled(base, len(pairs)),
            "seconds_per_document_at_0.9": {
                "quickumls": math.fsum(q.seconds for q, _ in pairs) / len(pairs),
                "mantis": math.fsum(s.seconds for _, s in pairs) / len(pairs),
            },
        }
    factors = cost_model(m7)
    return {
        "seed": common.SEED,
        "draws": DRAWS,
        "target_half_width": TARGET,
        "cells": cells,
        "cost_factors_relative_to_0.9": factors,
        "estimate": estimate(cells, factors),
        "stop": [
            f"cell A, {name}: first {n_a} documents give {c['first_n']:.3f}, outside the "
            f"random subsets' {c['low']:.3f}-{c['high']:.3f}"
            for name, c in order_checks.items()
            if not c["inside"]
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--m7", type=Path, default=common.ROOT / "target/m7/runs")
    parser.add_argument("--mimic", type=Path, default=common.ROOT / "target/mimic/runs")
    parser.add_argument("--out", type=Path, default=common.ROOT / "target/x2/pilot.json")
    args = parser.parse_args()
    result = pilot(args.m7, args.mimic)
    common.write_json(args.out, result)
    for cell, info in result["cells"].items():
        for name, t in info["thresholds"].items():
            widths = ", ".join(
                f"{r['n']}: {100 * r['half_width']:.1f}% ({100 * r['half_width_corrected']:.1f}%)"
                for r in t["table"]
            )
            print(f"{cell} at {name}: speedup {t['speedup']:.2f} over {t['documents']}; {widths}")
        print(f"{cell}: n = {info['n']}")
    hours = result["estimate"]["total_hours"]
    print(f"estimated step 3: {hours:.2f} h")
    for line in result["stop"]:
        print(f"STOP: {line}")


if __name__ == "__main__":
    main()
