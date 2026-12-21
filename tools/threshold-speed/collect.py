"""Task X2 step 4: pair the new runs, compute the aggregates, write results/x2, draw the charts.

Reads, all under target/x2 (git-ignored):

- cell A: medmentions/probe/<engine>-all-none-j<t>.json.gz (tools/accuracy/run.py), repeats in
  medmentions-r2/probe, and medmentions-tokens.json (spaCy token counts, from `tokens`);
- cells B and C: mimic/runs/threshold-<file>-<engine>-j<t>[-r2] (tools/mimic/run.py);
- setup.json and measure.json (from measure.py): machine, versions, run order and times.

Writes, in tools/threshold-speed/results/x2: speedup.csv, length.csv, manifest.json,
summary.md and the three charts. Aggregates only: no per-document rows, no text, no
identifiers, no length bucket under 10 documents. It checks the folder before finishing.

It stops before writing if a repeat's total differs from the first run by more than 2%, or the
two engines' mention counts in a cell differ by more than 1% (--force writes anyway, for a
report on what went wrong).

    uv run python tools/threshold-speed/collect.py
    python tools/threshold-speed/collect.py tokens   # in mantis-compare, once, before collecting

`builds` (task X3) reads a `measure.py run --series builds` work folder: one X2 report per build
against the shared QuickUMLS runs, in <out>/<build>, and a comparison of the builds with each
other, in <out>/summary.md, builds.csv and manifest.json.

    uv run python tools/threshold-speed/collect.py builds --work target/x3/c1 \
        --out tools/threshold-speed/results/x3 --builds base lookup filter --task X3
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import random
import re
import shutil
import statistics
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "mimic"))

import common  # noqa: E402

Pairs = list[tuple[common.Doc, common.Doc]]

WORK = common.ROOT / "target/x2"
RESULTS = HERE / "results/x2"
DRAWS = 2_000
REPEAT_LIMIT = 0.02
MENTION_LIMIT = 0.01
LENGTH_THRESHOLDS = (0.70, 0.85, 1.00)
COMPAT = "mantis-compat"  # run names of Mantis Extractor with --compat
X = "\u00d7"  # the multiplication sign
DASH = "\u2013"
SERIES = {cell: f"{cell}: {name}" for cell, name in common.CELL_NAMES.items()}
SOURCES = {
    "A": "X2; tools/accuracy/run.py, matcher only, en_core_web_sm tokens; match time",
    "B": "X2; tools/mimic/run.py, medspaCy pipeline; component time",
    "C": "X2; tools/mimic/run.py, medspaCy pipeline; component time",
}
CSV_COLUMNS = (
    "series",
    "threshold",
    "statistic",
    "quickumls_ms",
    "mantis_ms",
    "documents",
    "source",
    "ci_low",
    "ci_high",
    "speedup",
    "median_speedup",
    "quickumls_median_ms",
    "mantis_median_ms",
    "quickumls_mentions",
    "mantis_mentions",
)
LENGTH_COLUMNS = (
    "threshold",
    "bucket_index",
    "bucket",
    "documents",
    "speedup",
    "quickumls_ms",
    "mantis_ms",
)


# ---------------------------------------------------------------- locating and loading runs


def accuracy_path(work: Path, engine: str, threshold: float, repeat: int = 1) -> Path:
    folder = work / ("medmentions" if repeat == 1 else f"medmentions-r{repeat}") / "probe"
    return folder / f"{engine}-all-none-j{common.threshold_name(threshold)}.json.gz"


def mimic_path(work: Path, cell: str, engine: str, threshold: float, repeat: int = 1) -> Path:
    name = f"threshold-{common.MIMIC_FILE[cell]}-{engine}-j{common.threshold_name(threshold)}"
    return work / "mimic/runs" / (name + (f"-r{repeat}" if repeat > 1 else ""))


def load_cell(
    work: Path, cell: str, threshold: float, repeat: int = 1, mantis: str = "mantis"
) -> Pairs:
    """Both engines' measurements of each document in one cell at one threshold, paired.

    mantis names Mantis Extractor's runs: "mantis" (its defaults) or COMPAT (--compat).
    """
    engines = ("quickumls", mantis)
    if cell == "A":
        tokens = common.read_json(work / "medmentions-tokens.json")["tokens"]
        paths = [accuracy_path(work, e, threshold, repeat) for e in engines]
        if len({common.accuracy_pmid_digest(p) for p in paths}) != 1:
            raise SystemExit(f"cell A at {threshold}: the engines' runs hold different documents")
        quickumls, mantis = (common.accuracy_run(p, tokens) for p in paths)
    else:
        file = common.MIMIC_FILE[cell]
        quickumls, mantis = (
            common.mimic_run(mimic_path(work, cell, e, threshold, repeat), file) for e in engines
        )
    return common.pair(quickumls, mantis)


def compat_runs(work: Path) -> bool:
    """Whether the compat series was run: all of it, or none (a partial series is an error)."""
    paths = [
        accuracy_path(work, COMPAT, t) if cell == "A" else mimic_path(work, cell, COMPAT, t)
        for cell in common.CELLS
        for t in common.THRESHOLDS
    ]
    found = sum(p.exists() for p in paths)
    if found not in (0, len(paths)):
        raise SystemExit(f"the compat series is partial: {found} of {len(paths)} runs")
    return found == len(paths)


def compat_series(
    work: Path, loaded: dict[str, dict[float, Pairs]], draws: int
) -> tuple[dict[str, Any], list[str]]:
    """Mantis Extractor with --compat against the same QuickUMLS runs, per cell and threshold.

    Also each threshold's ratio of Mantis Extractor's total time with --compat to its total
    time with the defaults, over the same documents.
    """
    out: dict[str, Any] = {}
    problems = []
    for cell in common.CELLS:
        by_t = {t: load_cell(work, cell, t, mantis=COMPAT) for t in common.THRESHOLDS}
        rows = {}
        for t, pairs in by_t.items():
            row = point(pairs, f"compat-{cell}-{t:g}", draws)
            default = math.fsum(s.seconds for _, s in loaded[cell][t])
            row["compat_over_default_time"] = row["mantis_seconds"] / default
            row["default_speedup"] = common.ratio(loaded[cell][t])
            rows[common.threshold_name(t)] = row
            if mention_gap(row) > MENTION_LIMIT:
                problems.append(
                    f"compat, cell {cell} at {t:g}: mentions {row['quickumls_mentions']} "
                    f"(QuickUMLS) and {row['mantis_mentions']} (Mantis Extractor) differ by "
                    f"{100 * mention_gap(row):.2f}%"
                )
        out[cell] = {"thresholds": rows, "trend": trend(by_t, f"compat-{cell}", draws)}
    return out, problems


# ---------------------------------------------------------------- statistics


def ratio_of(pairs: Pairs, indices: Sequence[int]) -> float:
    q = math.fsum(pairs[i][0].seconds for i in indices)
    s = math.fsum(pairs[i][1].seconds for i in indices)
    return q / s


def bootstrap(pairs: Pairs, label: str, draws: int = DRAWS) -> tuple[float, float]:
    """95% percentile interval of the speedup: documents resampled, pairs kept together."""
    chooser = random.Random(f"{common.SEED}-bootstrap-{label}")
    ratios = sorted(
        ratio_of(pairs, indices) for indices in common.bootstrap_indices(len(pairs), draws, chooser)
    )
    return common.quantile(ratios, 0.025), common.quantile(ratios, 0.975)


def point(pairs: Pairs, label: str, draws: int = DRAWS) -> dict[str, Any]:
    """Everything reported for one cell at one threshold."""
    n = len(pairs)
    q = [p[0].seconds for p in pairs]
    s = [p[1].seconds for p in pairs]
    low, high = bootstrap(pairs, label, draws)
    return {
        "documents": n,
        "quickumls_seconds": math.fsum(q),
        "mantis_seconds": math.fsum(s),
        "quickumls_mean_ms": math.fsum(q) / n * 1000,
        "mantis_mean_ms": math.fsum(s) / n * 1000,
        "quickumls_median_ms": common.median(q) * 1000,
        "mantis_median_ms": common.median(s) * 1000,
        "speedup": common.ratio(pairs),
        "ci_low": low,
        "ci_high": high,
        "median_speedup": common.median([a / b for a, b in zip(q, s, strict=True)]),
        "quickumls_mentions": sum(p[0].mentions for p in pairs),
        "mantis_mentions": sum(p[1].mentions for p in pairs),
    }


def aligned(by_threshold: dict[float, Pairs]) -> dict[float, Pairs]:
    """The same documents in the same order at every threshold, so a resample applies to all."""
    keys = [p[0].key for p in next(iter(by_threshold.values()))]
    out = {}
    for t, pairs in by_threshold.items():
        index = {p[0].key: p for p in pairs}
        if sorted(index) != sorted(keys):
            raise SystemExit(f"threshold {t} holds different documents from the others")
        out[t] = [index[k] for k in keys]
    return out


def trend(by_threshold: dict[float, Pairs], label: str, draws: int = DRAWS) -> dict[str, Any]:
    """Slope of log(speedup) on the threshold, its bootstrap interval, and each step's ratio."""
    data = aligned(by_threshold)
    thresholds = sorted(data)
    n = len(data[thresholds[0]])
    fitted = common.slope(thresholds, [math.log(common.ratio(data[t])) for t in thresholds])
    chooser = random.Random(f"{common.SEED}-trend-{label}")
    slopes = sorted(
        common.slope(thresholds, [math.log(ratio_of(data[t], indices)) for t in thresholds])
        for indices in common.bootstrap_indices(n, draws, chooser)
    )
    speedups = {t: common.ratio(data[t]) for t in thresholds}
    steps = {f"{a:g}-{b:g}": speedups[b] / speedups[a] for a, b in itertools.pairwise(thresholds)}
    return {
        "slope_log_speedup_per_unit_threshold": fitted,
        "ci_low": common.quantile(slopes, 0.025),
        "ci_high": common.quantile(slopes, 0.975),
        "speedup_factor_per_0.05": math.exp(fitted * 0.05),
        "step_ratios": steps,
    }


def length_rows(
    groups: Sequence[Pairs], threshold: float
) -> tuple[list[dict[str, Any]], list[str]]:
    """Speedup per length bucket over the given documents; buckets under MIN_BUCKET left out."""
    buckets: dict[int, Pairs] = {}
    for pairs in groups:
        for q, s in pairs:
            if q.tokens is None:
                raise SystemExit("a document has no token count")
            buckets.setdefault(common.bucket_of(q.tokens), []).append((q, s))
    rows, omitted = [], []
    for index in range(len(common.BUCKETS) + 1):
        chosen = buckets.get(index, [])
        if not chosen:
            continue
        if len(chosen) < common.MIN_BUCKET:
            omitted.append(
                f"{common.bucket_label(index)} at {threshold:.2f} ({len(chosen)} documents)"
            )
            continue
        rows.append(
            {
                "threshold": threshold,
                "bucket_index": index,
                "bucket": common.bucket_label(index),
                "documents": len(chosen),
                "speedup": common.ratio(chosen),
                "quickumls_ms": math.fsum(q.seconds for q, _ in chosen) / len(chosen) * 1000,
                "mantis_ms": math.fsum(s.seconds for _, s in chosen) / len(chosen) * 1000,
            }
        )
    return rows, omitted


def repeat_row(first: Pairs, again: Pairs) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for side, engine in enumerate(common.ENGINES):
        a = math.fsum(p[side].seconds for p in first)
        b = math.fsum(p[side].seconds for p in again)
        out[engine] = {"first_seconds": a, "repeat_seconds": b, "difference": b / a - 1}
    out["speedup_first"] = common.ratio(first)
    out["speedup_repeat"] = common.ratio(again)
    out["same_mentions"] = all(
        sum(p[side].mentions for p in first) == sum(p[side].mentions for p in again)
        for side in (0, 1)
    )
    return out


def mention_gap(row: dict[str, Any]) -> float:
    q, s = row["quickumls_mentions"], row["mantis_mentions"]
    return abs(q - s) / max(q, s, 1)


# ---------------------------------------------------------------- checking the results folder

FORBIDDEN_COLUMN = re.compile(
    r"^(note_?id|subject_?id|hadm_?id|stay_?id|patient_?id|pmid|row_?ids?|rows?|keys?|text|texts|"
    r"note_text|matched|strings?)$",
    re.IGNORECASE,
)


def small_buckets(value: Any) -> list[int]:
    """Document counts under MIN_BUCKET in any {"bucket": ..., "documents": n} object."""
    found = []
    if isinstance(value, dict):
        count = value.get("documents")
        if "bucket" in value and isinstance(count, int) and count < common.MIN_BUCKET:
            found.append(count)
        for item in value.values():
            found.extend(small_buckets(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(small_buckets(item))
    return found


def check(folder: Path) -> list[str]:
    """tools/mimic/check_results.py's checks, plus CSV columns and the bucket minimum."""
    import check_results  # noqa: PLC0415

    problems = check_results.check(folder)
    for path in sorted(folder.glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            header = reader.fieldnames or []
            bad = sorted(h for h in header if FORBIDDEN_COLUMN.match(h))
            if bad:
                problems.append(f"{path.name}: forbidden columns {bad}")
            rows = list(reader)
        if "bucket" in header:
            low = [r for r in rows if int(r["documents"]) < common.MIN_BUCKET]
            if low:
                problems.append(
                    f"{path.name}: {len(low)} buckets under {common.MIN_BUCKET} documents"
                )
    for path in sorted(folder.glob("*.json")):
        if small_buckets(json.loads(path.read_text(encoding="utf-8"))):
            problems.append(f"{path.name}: buckets under {common.MIN_BUCKET} documents")
    return problems


# ---------------------------------------------------------------- writing


def write_csv(path: Path, columns: Sequence[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in row.items()}
            )


def fmt(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}"


TASK_FILES = {
    "X2": "X2-threshold-speed.md",
    "X3": "X3-prefix-signature.md",
    "M11": "M11-prefix-filter.md",
}


def task_links(task: str, depth: int) -> str:
    """Links to a task's files from a results folder `depth` levels below the repository root."""
    file, up = TASK_FILES[task], "../" * depth
    return (
        f"Task: [docs/tasks/{file}]({up}docs/tasks/{file}). "
        f"Notes: [docs/notes/{file}]({up}docs/notes/{file}). "
    )


def summary_md(manifest: dict[str, Any], build: str | None = None) -> str:
    task = manifest["task"]
    lines = [
        f"# {task}: speed against the Jaccard threshold" + (f", build {build}" if build else ""),
        "",
        task_links(task, 5 if build else 4)
        + "Every number here is an aggregate over the documents of a cell; `manifest.json` holds "
        "them all, with the setup.",
        "",
        "Speedup = total QuickUMLS time / total Mantis Extractor time over the same documents, "
        "one pinned core. Interval: 95% bootstrap over documents (2,000 resamples, pairs kept "
        "together, seed 20261212).",
        "",
        "![Speedup against threshold](speedup.svg)",
        "",
        "![Time per document against threshold](times.svg)",
        "",
        "![Speedup by document length](length.svg)",
        "",
        "## Speedup per threshold",
        "",
    ]
    for cell, info in manifest["cells"].items():
        lines += [
            f"### {SERIES[cell]} ({info['documents']} documents)",
            "",
            "| Threshold | QuickUMLS ms/doc (mean, median) "
            "| Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval "
            "| Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |",
            "|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for t, row in info["thresholds"].items():
            lines.append(
                f"| {float(t):.2f} | {fmt(row['quickumls_mean_ms'], 1)}, "
                f"{fmt(row['quickumls_median_ms'], 1)} | {fmt(row['mantis_mean_ms'], 2)}, "
                f"{fmt(row['mantis_median_ms'], 2)} | {fmt(row['speedup'])}{X} | "
                f"{fmt(row['ci_low'])}{DASH}{fmt(row['ci_high'])}{X} | "
                f"{fmt(row['median_speedup'])}{X} | "
                f"{row['quickumls_mentions']:,}, {row['mantis_mentions']:,} |"
            )
        lines.append("")
    lines += [
        "## Trend",
        "",
        "Least-squares slope of log(speedup) on the threshold over the 7 thresholds, with a 95% "
        "bootstrap interval (documents resampled, the slope refitted). The factor per 0.05 is "
        "exp(0.05 * slope).",
        "",
        "| Cell | Slope | 95% interval | Factor per 0.05 | "
        + " | ".join(f"S({b})/S({a})" for a, b in _steps(manifest))
        + " |",
        "|---|---:|---:|---:|" + "---:|" * len(_steps(manifest)),
    ]
    for cell, info in manifest["cells"].items():
        tr = info["trend"]
        lines.append(
            f"| {SERIES[cell]} | {fmt(tr['slope_log_speedup_per_unit_threshold'])} | "
            f"{fmt(tr['ci_low'])} to {fmt(tr['ci_high'])} | "
            f"{fmt(tr['speedup_factor_per_0.05'], 3)} | "
            + " | ".join(fmt(v, 3) for v in tr["step_ratios"].values())
            + " |"
        )
    lines += [
        "",
        "## Length",
        "",
        "Speedup by length bucket in spaCy tokens (en_core_web_sm tokens in cell A, medspaCy's "
        "tokenizer in B and C), all three cells pooled. Buckets under 10 documents are left out.",
        "",
        "| Bucket | Documents | " + " | ".join(f"{t:.2f}" for t in LENGTH_THRESHOLDS) + " |",
        "|---|---:|" + "---:|" * len(LENGTH_THRESHOLDS),
    ]
    pooled = manifest["length"]["pooled"]
    for label in common.BUCKET_LABELS:
        found = {r["threshold"]: r for r in pooled if r["bucket"] == label}
        if found:
            count = next(iter(found.values()))["documents"]
            lines.append(
                f"| {label} | {count} | "
                + " | ".join(
                    f"{fmt(found[t]['speedup'])}{X}" if t in found else ""
                    for t in LENGTH_THRESHOLDS
                )
                + " |"
            )
    lines += ["", "By cell:", "", "| Cell | Bucket | Documents | "
              + " | ".join(f"{t:.2f}" for t in LENGTH_THRESHOLDS) + " |",
              "|---|---|---:|" + "---:|" * len(LENGTH_THRESHOLDS)]  # fmt: skip
    for cell, rows in manifest["length"]["by_cell"].items():
        for label in common.BUCKET_LABELS:
            found = {r["threshold"]: r for r in rows if r["bucket"] == label}
            if found:
                count = next(iter(found.values()))["documents"]
                lines.append(
                    f"| {cell} | {label} | {count} | "
                    + " | ".join(
                        f"{fmt(found[t]['speedup'])}{X}" if t in found else ""
                        for t in LENGTH_THRESHOLDS
                    )
                    + " |"
                )
    omitted = manifest["length"]["omitted"]
    lines += ["", "Left out (under 10 documents): " + ("; ".join(omitted) if omitted else "none.")]
    lines += [
        "",
        "## Repeats and same work",
        "",
        "| Cell | Threshold | QuickUMLS change | Mantis Extractor change "
        "| Speedup, first → repeat |",
        "|---|---:|---:|---:|---:|",
    ]
    for key, row in manifest["repeats"].items():
        cell, t = key.split("@")
        lines.append(
            f"| {cell} | {float(t):.2f} | {100 * row['quickumls']['difference']:+.2f}% | "
            f"{100 * row['mantis']['difference']:+.2f}% | {fmt(row['speedup_first'])}{X} → "
            f"{fmt(row['speedup_repeat'])}{X} |"
        )
    worst = max(
        mention_gap(row)
        for info in manifest["cells"].values()
        for row in info["thresholds"].values()
    )
    lines += [
        "",
        f"Largest mention-count gap between the engines in any cell and threshold: "
        f"{100 * worst:.2f}% (limit 1%).",
        "",
    ]
    if manifest["problems"]:
        lines += [
            "**Over their limits** (written with `--force`; "
            f"{manifest.get('accepted') or 'not yet accepted'}):",
            "",
            *(f"- {problem}" for problem in manifest["problems"]),
            "",
        ]
    lines += compat_md(manifest.get("compat"))
    lines += ["## Setup", ""]
    setup = manifest.get("setup", {})
    for key in ("machine", "os", "commit", "environments"):
        if key in setup:
            lines.append(f"- **{key}:** `{json.dumps(setup[key], sort_keys=True)}`")
    lines += [
        "",
        "## Citations",
        "",
        "Cells B and C use MIMIC-IV-Note, under the PhysioNet data use agreement:",
        "",
        "- Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: "
        "Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. "
        "https://doi.org/10.13026/1n74-ne17",
        "- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., "
        "Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. "
        "Nature Health. https://doi.org/10.1038/s44360-026-00096-z",
        "",
        "Cell A uses MedMentions (Mohan and Li, 2019, CC0). The vocabulary is the UMLS "
        "Metathesaurus, release 2026AB, used under the UMLS license from the U.S. National "
        "Library of Medicine.",
        "",
    ]
    return "\n".join(lines)


def summarize_indexes(indexes: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Per index: file count, total bytes, a SHA-256 over every file's hash, the largest files.

    setup.json keeps every file; QuickUMLS's index has thousands, too many for the manifest.
    """
    import hashlib  # noqa: PLC0415

    out = {}
    for name, files in indexes.items():
        lines = "".join(
            f"{f['file']}\t{f['sha256']}\n" for f in sorted(files, key=lambda f: f["file"])
        )
        out[name] = {
            "files": len(files),
            "bytes": sum(f["bytes"] for f in files),
            "sha256_of_file_hashes": hashlib.sha256(lines.encode()).hexdigest(),
            "largest": sorted(files, key=lambda f: -f["bytes"])[:3],
        }
    return out


def compat_md(compat: dict[str, Any] | None) -> list[str]:
    """The compat series: Mantis Extractor with --compat against the same QuickUMLS runs."""
    if not compat:
        return []
    lines = [
        "## Compat series",
        "",
        "Mantis Extractor again with `--compat` (`stop_at_invalid_middle` and "
        "`rank_by_similarity` off, QuickUMLS's span and entry-order rules), on the same "
        "documents, paired with the same QuickUMLS runs. One run per cell and threshold, no "
        "repeats.",
        "",
        "![Speedup with --compat](speedup-compat.svg)",
        "",
        "![Time per document with --compat](times-compat.svg)",
        "",
    ]
    for cell, info in compat.items():
        lines += [
            f"### {SERIES[cell]}",
            "",
            "| Threshold | Speedup, defaults | Speedup, compat | 95% interval "
            "| Mantis Extractor time, compat / defaults | Mentions (QuickUMLS, compat) | Gap |",
            "|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for t, row in info["thresholds"].items():
            lines.append(
                f"| {float(t):.2f} | {fmt(row['default_speedup'])}{X} | "
                f"{fmt(row['speedup'])}{X} | {fmt(row['ci_low'])}{DASH}{fmt(row['ci_high'])}{X} "
                f"| {fmt(row['compat_over_default_time'], 3)} | "
                f"{row['quickumls_mentions']:,}, {row['mantis_mentions']:,} | "
                f"{100 * mention_gap(row):.2f}% |"
            )
        tr = info["trend"]
        lines += [
            "",
            f"Slope of log(speedup): {fmt(tr['slope_log_speedup_per_unit_threshold'])} "
            f"(95% {fmt(tr['ci_low'])} to {fmt(tr['ci_high'])}), a factor of "
            f"{fmt(tr['speedup_factor_per_0.05'], 3)} per 0.05.",
            "",
        ]
    return lines


def _steps(manifest: dict[str, Any]) -> list[tuple[str, str]]:
    first = next(iter(manifest["cells"].values()))["trend"]["step_ratios"]
    return [tuple(k.split("-")) for k in first]  # type: ignore[misc]


def csv_row(cell: str, threshold: str, row: dict[str, Any], task: str = "X2") -> dict[str, Any]:
    """One row of speedup.csv, in plot.py's format plus the interval, median and mentions."""
    return {
        "series": SERIES[cell],
        "threshold": float(threshold),
        "statistic": "mean",
        "quickumls_ms": row["quickumls_mean_ms"],
        "mantis_ms": row["mantis_mean_ms"],
        "documents": row["documents"],
        "source": SOURCES[cell].replace("X2", task, 1),
        "ci_low": row["ci_low"],
        "ci_high": row["ci_high"],
        "speedup": row["speedup"],
        "median_speedup": row["median_speedup"],
        "quickumls_median_ms": row["quickumls_median_ms"],
        "mantis_median_ms": row["mantis_median_ms"],
        "quickumls_mentions": row["quickumls_mentions"],
        "mantis_mentions": row["mantis_mentions"],
    }


def collect(  # noqa: PLR0912, PLR0913 - one collection, end to end
    work: Path,
    out: Path,
    *,
    force: bool = False,
    draws: int = DRAWS,
    accepted: str | None = None,
    task: str = "X2",
    build: str | None = None,
    repeat_limit: float = REPEAT_LIMIT,
) -> dict[str, Any]:
    cells: dict[str, Any] = {}
    problems: list[str] = []
    loaded: dict[str, dict[float, Pairs]] = {}
    for cell in common.CELLS:
        by_t = {t: load_cell(work, cell, t) for t in common.THRESHOLDS}
        loaded[cell] = by_t
        rows = {common.threshold_name(t): point(p, f"{cell}-{t:g}", draws) for t, p in by_t.items()}
        for t, row in rows.items():
            if mention_gap(row) > MENTION_LIMIT:
                problems.append(
                    f"cell {cell} at {t}: mentions {row['quickumls_mentions']} (QuickUMLS) and "
                    f"{row['mantis_mentions']} (Mantis Extractor) differ by "
                    f"{100 * mention_gap(row):.2f}%"
                )
        cells[cell] = {
            "name": common.CELL_NAMES[cell],
            "documents": len(by_t[common.THRESHOLDS[0]]),
            "thresholds": rows,
            "trend": trend(by_t, cell, draws),
        }
    repeats = {}
    for cell in common.CELLS:
        for t in common.REPEATED:
            row = repeat_row(loaded[cell][t], load_cell(work, cell, t, 2))
            repeats[f"{cell}@{common.threshold_name(t)}"] = row
            for engine in common.ENGINES:
                if abs(row[engine]["difference"]) > repeat_limit:
                    problems.append(
                        f"repeat of cell {cell}, {engine} at {t:g}: total time differs by "
                        f"{100 * row[engine]['difference']:+.2f}%"
                    )
            if not row["same_mentions"]:
                problems.append(f"repeat of cell {cell} at {t:g}: mention counts changed")
    compat: dict[str, Any] | None = None
    if compat_runs(work):
        compat, found = compat_series(work, loaded, draws)
        problems += found
    pooled, by_cell, omitted = [], {}, []
    for t in LENGTH_THRESHOLDS:
        rows, left = length_rows([loaded[c][t] for c in common.CELLS], t)
        pooled += rows
        omitted += [f"pooled, {x}" for x in left]
        for cell in common.CELLS:
            rows, left = length_rows([loaded[cell][t]], t)
            by_cell.setdefault(cell, []).extend(rows)
            omitted += [f"cell {cell}, {x}" for x in left]
    for problem in problems:
        print(f"STOP: {problem}", file=sys.stderr)
    if problems and not force:
        raise SystemExit("not writing results; see above (or pass --force)")
    setup = common.read_json(work / "setup.json") if (work / "setup.json").exists() else {}
    measured = common.read_json(work / "measure.json") if (work / "measure.json").exists() else {}
    pilot = common.read_json(work / "pilot.json") if (work / "pilot.json").exists() else {}
    manifest = {
        "task": task,
        "speedup": "total QuickUMLS time / total Mantis Extractor time, same documents",
        "timed_quantity": {
            "A": "match time per document recorded by tools/accuracy/run.py",
            "B": "component time per note (comp_ns), tools/mimic/run.py",
            "C": "component time per note (comp_ns), tools/mimic/run.py",
        },
        "seeds": {"sample_and_bootstrap": common.SEED, "draws": draws},
        "thresholds": list(common.THRESHOLDS),
        "cells": cells,
        "length": {"pooled": pooled, "by_cell": by_cell, "omitted": omitted},
        "repeats": repeats,
        "compat": compat,
        "problems": problems,
        "accepted": accepted,
        "setup": setup | {"indexes": summarize_indexes(setup.get("indexes", {}))},
        "pilot": {
            cell: {
                "n": info["n"],
                "source": info["source"],
                "half_widths": {
                    t: {str(r["n"]): round(r["half_width"], 4) for r in v["table"]}
                    for t, v in info["thresholds"].items()
                },
                "half_widths_corrected": {
                    t: {
                        str(r["n"]): round(r["half_width_corrected"], 4)
                        for r in v["table"]
                        if math.isfinite(r["half_width_corrected"])
                    }
                    for t, v in info["thresholds"].items()
                },
            }
            for cell, info in pilot.get("cells", {}).items()
        },
        "estimate_hours": pilot.get("estimate", {}).get("total_hours"),
        "runs": measured.get("runs", []),
        "started_utc": measured.get("started_utc"),
        "ended_utc": measured.get("ended_utc"),
    }
    out.mkdir(parents=True, exist_ok=True)
    common.write_json(out / "manifest.json", manifest)
    csv_rows = [
        csv_row(cell, t, row, task)
        for cell, info in cells.items()
        for t, row in info["thresholds"].items()
    ]
    write_csv(out / "speedup.csv", CSV_COLUMNS, csv_rows)
    if compat:
        write_csv(
            out / "speedup-compat.csv",
            CSV_COLUMNS,
            [
                csv_row(cell, t, row)
                for cell, info in compat.items()
                for t, row in info["thresholds"].items()
            ],
        )
        subprocess.run(
            [
                sys.executable, str(HERE / "plot.py"), str(out / "speedup-compat.csv"),
                "--out", str(out), "--title", "X2, Mantis Extractor with --compat",
                "--suffix=-compat",
            ],
            check=True,
        )  # fmt: skip
    write_csv(out / "length.csv", LENGTH_COLUMNS, pooled)
    (out / "summary.md").write_text(summary_md(manifest, build), encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            str(HERE / "plot.py"),
            str(out / "speedup.csv"),
            "--length",
            str(out / "length.csv"),
            "--out",
            str(out),
            "--title",
            f"{task}, {build}" if build else task,
        ],
        check=True,
    )
    found = check(out)
    for problem in found:
        print(f"CHECK: {problem}", file=sys.stderr)
    if found:
        raise SystemExit("the results check failed")
    print(f"{out.name}: written and checked", file=sys.stderr)
    return manifest


# ---------------------------------------------------------------- builds against each other (X3)

BUILD_COLUMNS = (
    "cell", "threshold", "build", "documents", "mantis_ms", "quickumls_ms",
    "speedup_over_quickumls", "speedup_over_first_build", "ci_low", "ci_high",
    "repeat_difference", "same_results",
)  # fmt: skip


def share_quickumls(work: Path, builds: Sequence[str]) -> None:
    """Put the one set of QuickUMLS runs, and the run records, into every build's folder."""
    for build in builds:
        for name in ("medmentions", "medmentions-r2"):
            (work / build / name / "probe").mkdir(parents=True, exist_ok=True)
            for path in (work / "quickumls" / name / "probe").glob("quickumls-*.json.gz"):
                shutil.copy2(path, work / build / name / "probe")
        for path in (work / "quickumls/mimic/runs").glob("threshold-*-quickumls-*"):
            shutil.copytree(path, work / build / "mimic/runs" / path.name, dirs_exist_ok=True)
        for name in ("setup.json", "measure.json", "pilot.json"):
            if (work / name).exists():
                shutil.copy2(work / name, work / build)


def results_digest(work: Path, cell: str, threshold: float) -> str:
    """A digest of one run's results: every group in cell A, every note's digest in B and C."""
    import hashlib  # noqa: PLC0415

    out = hashlib.sha256()
    if cell == "A":
        for doc in common.read_json(accuracy_path(work, "mantis", threshold))["documents"]:
            out.update(json.dumps(doc["groups"]).encode())
    else:
        folder = mimic_path(work, cell, "mantis", threshold) / "shards"
        for path in sorted(folder.glob("*.json.gz")):
            shard = common.read_json(path)
            out.update(json.dumps([shard["rows"], shard["digests"]]).encode())
    return out.hexdigest()


def builds_md(manifest: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    builds = manifest["builds"]
    first = builds[0]
    alone = len(builds) == 1  # nothing to compare with but QuickUMLS
    names = ["Mantis Extractor"] if alone else builds  # column labels
    title, means = "one build against QuickUMLS", "Times are means per document."
    if not alone:
        title = "the builds against each other and QuickUMLS"
        means += (
            f" \"Over {first}\" is {first}'s total time divided by the build's, with a 95% "
            "bootstrap interval over documents."
        )
    lines = [
        f"# {manifest['task']}: {title}",
        "",
        task_links(manifest["task"], 4)
        + "One shuffled run order, one pinned core. Each build's own report, in X2's format: "
        + ", ".join(f"[{b}]({b}/summary.md)" for b in builds)
        + ".",
        "",
        means,
        "",
    ]
    for cell in common.CELLS:
        mine = [r for r in rows if r["cell"] == cell]
        others = builds[1:]
        lines += [
            f"## {SERIES[cell]} ({mine[0]['documents']} documents)",
            "",
            "| Threshold | QuickUMLS ms | " + " | ".join(f"{n} ms" for n in names) + " | "
            + "".join(f"{b} over {first} | " for b in others)
            + " | ".join(f"{n} over QuickUMLS" for n in names) + " |",
            "|---:|" + "---:|" * (1 + len(builds) + len(others) + len(builds)),
        ]  # fmt: skip
        for t in common.THRESHOLDS:
            at = {r["build"]: r for r in mine if r["threshold"] == t}
            cells = [f"{t:.2f}", fmt(at[first]["quickumls_ms"], 1)]
            cells += [fmt(at[b]["mantis_ms"], 2) for b in builds]
            cells += [
                f"{fmt(at[b]['speedup_over_first_build'])}{X} "
                f"({fmt(at[b]['ci_low'])}{DASH}{fmt(at[b]['ci_high'])})"
                for b in others
            ]
            cells += [f"{fmt(at[b]['speedup_over_quickumls'], 1)}{X}" for b in builds]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    different = [f"{r['cell']} at {r['threshold']:g}, {r['build']}" for r in rows
                 if not r["same_results"]]  # fmt: skip
    lines += ["## Checks", ""]
    if not alone:
        lines += [
            f"- Results the same as {first}'s in every cell and at every threshold: "
            + ("yes." if not different else "**no**: " + "; ".join(different) + "."),
            "",
        ]
    lines += [
        "| Cell | Threshold | " + " | ".join(f"{n}, repeat" for n in names) + " |",
        "|---|---:|" + "---:|" * len(builds),
    ]
    for cell in common.CELLS:
        for t in common.REPEATED:
            found = [
                next(r for r in rows if (r["cell"], r["threshold"], r["build"]) == (cell, t, b))
                for b in builds
            ]
            lines.append(
                f"| {cell} | {t:.2f} | "
                + " | ".join(f"{100 * r['repeat_difference']:+.2f}%" for r in found)
                + " |"
            )
    return "\n".join([*lines, ""])


def collect_builds(  # noqa: PLR0913 - the options of one command
    work: Path,
    out: Path,
    builds: Sequence[str],
    *,
    force: bool = False,
    draws: int = DRAWS,
    accepted: str | None = None,
    task: str = "X3",
    repeat_limit: float = REPEAT_LIMIT,
) -> dict[str, Any]:
    """Each build's report against QuickUMLS, then the builds against the first one."""
    share_quickumls(work, builds)
    for build in builds:
        collect(
            work / build, out / build, force=force, draws=draws, accepted=accepted, task=task,
            build=build, repeat_limit=repeat_limit,
        )  # fmt: skip
    rows = []
    for cell in common.CELLS:
        for t in common.THRESHOLDS:
            base = load_cell(work / builds[0], cell, t)
            wanted = results_digest(work / builds[0], cell, t)
            for build in builds:
                mine = load_cell(work / build, cell, t)
                pairs = common.pair([s for _, s in base], [s for _, s in mine])
                low, high = bootstrap(pairs, f"builds-{cell}-{t:g}", draws)
                total = math.fsum(s.seconds for _, s in mine)
                again = (
                    math.fsum(s.seconds for _, s in load_cell(work / build, cell, t, 2)) / total - 1
                    if t in common.REPEATED
                    else None
                )
                rows.append(
                    {
                        "cell": cell,
                        "threshold": t,
                        "build": build,
                        "documents": len(mine),
                        "mantis_ms": total / len(mine) * 1000,
                        "quickumls_ms": math.fsum(q.seconds for q, _ in mine) / len(mine) * 1000,
                        "speedup_over_quickumls": common.ratio(mine),
                        "speedup_over_first_build": common.ratio(pairs),
                        "ci_low": low,
                        "ci_high": high,
                        "repeat_difference": again,
                        "same_results": results_digest(work / build, cell, t) == wanted,
                    }
                )
    manifest = {"task": task, "builds": list(builds), "measurements": rows}
    common.write_json(out / "manifest.json", manifest)
    write_csv(out / "builds.csv", BUILD_COLUMNS, rows)
    (out / "summary.md").write_text(builds_md(manifest, rows), encoding="utf-8")
    found = check(out)
    for problem in found:
        print(f"CHECK: {problem}", file=sys.stderr)
    if found:
        raise SystemExit("the results check failed")
    return manifest


def tokens(work: Path) -> None:
    """spaCy token counts of the saved MedMentions Docs, in saved order (mantis-compare only)."""
    import spacy  # noqa: PLC0415
    from spacy.tokens import DocBin  # noqa: PLC0415

    folder = work / "medmentions"
    docs = DocBin().from_disk(folder / "docs.spacy").get_docs(spacy.blank("en").vocab)
    counts = [len(doc) for doc in docs]
    common.write_json(work / "medmentions-tokens.json", {"tokens": counts})
    print(f"{len(counts)} documents, median {statistics.median(counts)} tokens", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "command", nargs="?", choices=("collect", "tokens", "check", "builds"), default="collect"
    )
    parser.add_argument("--builds", nargs="+", help="for builds: their names, the baseline first")
    parser.add_argument("--task", choices=sorted(TASK_FILES), default="X2")
    parser.add_argument(
        "--repeat-limit", type=float, default=REPEAT_LIMIT, help="largest change of a repeat"
    )
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--out", type=Path, default=RESULTS)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--accepted", help="with --force: who accepted the problems, and when")
    args = parser.parse_args()
    if args.command == "tokens":
        tokens(args.work)
    elif args.command == "check":
        problems = check(args.out)
        for problem in problems:
            print(problem, file=sys.stderr)
        if problems:
            raise SystemExit(1)
        print(f"{args.out.name}: ok", file=sys.stderr)
    elif args.command == "builds":
        if not args.builds:
            parser.error("builds needs --builds")
        collect_builds(
            args.work, args.out, args.builds, force=args.force, accepted=args.accepted,
            task=args.task, repeat_limit=args.repeat_limit,
        )  # fmt: skip
    else:
        collect(
            args.work, args.out, force=args.force, accepted=args.accepted, task=args.task,
            repeat_limit=args.repeat_limit,
        )  # fmt: skip


if __name__ == "__main__":
    main()
