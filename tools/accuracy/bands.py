"""Exact precision by similarity band from saved runs (task M10b, Part A, optional step).

Reads saved runs (no new runs; by default M7a Part B's, which have the default entry order) and
splits each run's predictions by the similarity of the group's top entry: [0.7, 0.8),
[0.8, 0.9), [0.9, 1.0) and exactly 1.0. A prediction is exact
when its start, end and concept ID match a kept gold mention not already matched (score.py's
rule, one prediction per gold mention). Set-aside gold spans are removed as score.py does.

    python tools/accuracy/bands.py [--runs target/m7a-b/runs] [--names mantis-all-none-j0.7 ...]

Prints a Markdown table of aggregate counts; MedMentions is public, nothing here is private.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from run import load_run  # noqa: E402
from score import SPLITS, GoldRow, load_gold, read_split, remove_set_aside  # noqa: E402

BANDS = ((0.7, 0.8), (0.8, 0.9), (0.9, 1.0), (1.0, 1.0))
NAMES = ("mantis-all-none-j0.7", "mantis-all-st21pv-j0.7")


def band_label(low: float, high: float) -> str:
    return "1.0" if low == high else f"[{low:g}, {high:g})"


def band_of(similarity: float) -> str | None:
    for low, high in BANDS:
        if (low == high and similarity >= low) or low <= similarity < high:
            return band_label(low, high)
    return None


def by_band(
    run: dict[str, Any], gold: dict[str, list[GoldRow]], pmids: list[str]
) -> dict[str, Counter[str]]:
    """Per band: predictions and exact matches over the given documents."""
    wanted = set(pmids)
    counts: dict[str, Counter[str]] = {band_label(*b): Counter() for b in BANDS}
    for doc in run["documents"]:
        if doc["pmid"] not in wanted:
            continue
        top = [
            (start, end, entries[0][0], float(entries[0][1]))
            for start, end, entries in doc["groups"]
        ]
        kept, left, _ = remove_set_aside(gold.get(doc["pmid"], []), [t[:3] for t in top])
        remaining = Counter(kept)
        left_keys = Counter(left)
        for start, end, cui, similarity in sorted(top):
            key = (start, end, cui)
            if not left_keys[key]:
                continue  # dropped at a set-aside span
            left_keys[key] -= 1
            band = band_of(similarity)
            if band is None:
                continue
            counts[band]["predicted"] += 1
            if remaining[key]:
                remaining[key] -= 1
                counts[band]["exact"] += 1
    return counts


def table(rows: list[tuple[str, dict[str, Counter[str]]]]) -> str:
    lines = [
        "| Run | Band | Predictions | Share | Exact | Precision |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for name, counts in rows:
        total = sum(c["predicted"] for c in counts.values())
        for band, c in counts.items():
            share = c["predicted"] / total if total else 0.0
            precision = c["exact"] / c["predicted"] if c["predicted"] else 0.0
            lines.append(
                f"| {name} | {band} | {c['predicted']:,} | {share:.1%} | {c['exact']:,} "
                f"| {precision:.1%} |"
            )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=ROOT / "target/m7a-b/runs")
    parser.add_argument("--gold", type=Path, default=HERE / "data")
    parser.add_argument("--splits", type=Path, default=SPLITS)
    parser.add_argument("--split", default="all")
    parser.add_argument("--names", nargs="+", default=list(NAMES))
    args = parser.parse_args()
    pmids = read_split(args.split, args.splits)
    rows: list[tuple[str, dict[str, Counter[str]]]] = []
    for name in args.names:
        run = load_run(args.runs / f"{name}.json.gz")
        gold_set = "st21pv" if run["meta"]["filter"] == "st21pv" else "full"
        gold = load_gold(args.gold / f"gold-{gold_set}.json.gz")
        rows.append((name, by_band(run, gold, pmids)))
    print(table(rows))


if __name__ == "__main__":
    main()
