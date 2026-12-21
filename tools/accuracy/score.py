"""Score saved runs against MedMentions' mapped gold (M7 step 4, D6), and summarize their speed.

Three scores, each with precision, recall and F1, micro-averaged over documents:

- exact: same start, end and concept ID;
- overlap: the spans share at least one character and the concept ID is the same. Each gold
  mention and each prediction is matched at most once: gold mentions in order of start, then end,
  each take the first unmatched prediction in the same order that qualifies;
- document: each document's set of distinct concept IDs against the gold set.

Gold mentions that map_cuis.py set aside are removed, and predictions at exactly the span of a
set-aside mention are dropped, so they count against neither engine; the number dropped is
reported. A prediction is each group's top entry (run.predictions).

st21pv runs (--filter st21pv) are scored against the st21pv gold, the others against the full
gold. Scores are given for the official test split and for all documents.

    python tools/accuracy/score.py [--runs target/m7/runs] [--out target/m7/out]

Writes scores.json and scores.md (aggregate numbers only). Standard library only.
"""

import argparse
import gzip
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from run import load_run, predictions, speed, tied  # noqa: E402

SPLITS = ROOT / "tools/medmentions/data/full/data"
Span = tuple[int, int, str]
GoldRow = list[Any]  # start, end, mapped concept ID or None, set-aside reason or None


def prf(tp: int, predicted: int, gold: int) -> dict[str, float | int]:
    p = tp / predicted if predicted else 0.0
    r = tp / gold if gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "predicted": predicted, "gold": gold, "precision": p, "recall": r, "f1": f}


def exact_tp(gold: Iterable[Span], pred: Iterable[Span]) -> int:
    """Matches with the same start, end and concept, each counted at most once."""
    return sum((Counter(gold) & Counter(pred)).values())


def overlap_tp(gold: Iterable[Span], pred: Iterable[Span]) -> int:
    """Greedy one-to-one matching of overlapping spans with the same concept."""
    by_cui: dict[str, list[Span]] = defaultdict(list)
    for p in sorted(pred):
        by_cui[p[2]].append(p)
    used: set[tuple[str, int]] = set()
    tp = 0
    for start, end, cui in sorted(gold):
        for i, p in enumerate(by_cui.get(cui, [])):
            if (cui, i) not in used and p[0] < end and start < p[1]:
                used.add((cui, i))
                tp += 1
                break
    return tp


def remove_set_aside(gold: list[GoldRow], pred: list[Span]) -> tuple[list[Span], list[Span], int]:
    """Kept gold mentions, predictions not at a set-aside span, and how many were dropped."""
    aside = {(row[0], row[1]) for row in gold if row[2] is None}
    kept = [(row[0], row[1], row[2]) for row in gold if row[2] is not None]
    left = [p for p in pred if (p[0], p[1]) not in aside]
    return kept, left, len(pred) - len(left)


def score(
    gold: dict[str, list[GoldRow]], pred: dict[str, list[Span]], pmids: Iterable[str]
) -> dict[str, Any]:
    """The three scores over the given documents."""
    counts: Counter[str] = Counter()
    for pmid in pmids:
        kept, left, dropped = remove_set_aside(gold.get(pmid, []), pred.get(pmid, []))
        counts["documents"] += 1
        counts["dropped"] += dropped
        counts["gold"] += len(kept)
        counts["predicted"] += len(left)
        counts["exact"] += exact_tp(kept, left)
        counts["overlap"] += overlap_tp(kept, left)
        gold_set, pred_set = {c for _, _, c in kept}, {c for _, _, c in left}
        counts["doc_gold"] += len(gold_set)
        counts["doc_predicted"] += len(pred_set)
        counts["doc_tp"] += len(gold_set & pred_set)
    return {
        "documents": counts["documents"],
        "dropped": counts["dropped"],
        "exact": prf(counts["exact"], counts["predicted"], counts["gold"]),
        "overlap": prf(counts["overlap"], counts["predicted"], counts["gold"]),
        "document": prf(counts["doc_tp"], counts["doc_predicted"], counts["doc_gold"]),
    }


def load_gold(path: Path) -> dict[str, list[GoldRow]]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return {d["pmid"]: d["mentions"] for d in json.load(f)["documents"]}


def read_split(name: str, splits: Path) -> list[str]:
    return (splits / f"corpus_pubtator_pmids_{name}.txt").read_text(encoding="utf-8").split()


def score_run(
    run: dict[str, Any], gold: dict[str, list[GoldRow]], splits: dict[str, list[str]]
) -> dict[str, Any]:
    pred = {d["pmid"]: predictions(d["groups"]) for d in run["documents"]}
    groups = [g for d in run["documents"] for g in d["groups"]]
    result: dict[str, Any] = {
        "meta": {k: v for k, v in run["meta"].items() if k not in {"index", "options"}},
        "groups": len(groups),
        "tied_groups": tied(groups),
        "speed": speed(run),
        "splits": {},
    }
    for name, pmids in splits.items():
        covered = [p for p in pmids if p in pred]
        result["splits"][name] = score(gold, pred, covered)
    return result


def pct(x: float) -> str:
    return f"{100 * x:.1f}"


def engine_label(meta: dict[str, Any]) -> str:
    names = {
        "quickumls": "QuickUMLS",
        "mantis": "Mantis Extractor, same tokens",
        "mantis-builtin": "Mantis Extractor, own tokenizer",
    }
    return names[meta["engine"]] + (", QuickUMLS middle tokens" if meta["compat"] else "")


ORDER = {"quickumls": 0, "mantis": 1, "mantis-builtin": 3}


def sort_key(r: dict[str, Any]) -> tuple[Any, ...]:
    m = r["meta"]
    return (m["label"], m["filter"], ORDER[m["engine"]] + int(m["compat"]), m["threshold"])


def markdown(results: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    tables: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in sorted(results, key=sort_key):
        m = r["meta"]
        for split in r["splits"]:
            tables[(m["filter"], m["label"], split)].append(r)
    for (filter_name, label, split), rows in tables.items():
        gold_set = "st21pv" if filter_name == "st21pv" else "full"
        # Tied groups are counted over a whole run, so only the all-documents tables show them.
        tied = split == "all"
        lines += [
            f"### {gold_set} gold, {label} index, {split} documents",
            "",
            "| Engine | Jaccard | Exact P | R | F1 | Overlap P | R | F1 | Document P | R | F1 "
            "| Predictions | Dropped |" + (" Tied groups |" if tied else ""),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
            + ("---:|" if tied else ""),
        ]
        for r in rows:
            s = r["splits"][split]
            cells = [
                engine_label(r["meta"]) + ("" if r["meta"]["complete"] else " (incomplete)"),
                f"{r['meta']['threshold']:g}",
                *(
                    pct(s[k][x])
                    for k in ("exact", "overlap", "document")
                    for x in ("precision", "recall", "f1")
                ),
                f"{s['exact']['predicted']:,}",
                f"{s['dropped']:,}",
                *([f"{r['tied_groups']:,}"] if tied else []),
            ]
            lines.append("| " + " | ".join(cells) + " |")
        first = rows[0]["splits"][split]
        lines += [
            "",
            f"{first['documents']:,} documents; {first['exact']['gold']:,} gold mentions after "
            f"setting aside unmapped ones; {first['document']['gold']:,} document-concept pairs.",
            "",
        ]
    lines += [
        "### Speed",
        "",
        "Match time sums the timed match calls; documents per second uses it. Wall time also "
        "covers this script's own work between calls (converting groups, checking offsets).",
        "",
        "| Engine | Index | Filter | Jaccard | Documents | Match time (s) | Wall time (s) "
        "| Documents/s | Median (ms) | p99 (ms) |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in sorted(results, key=sort_key):
        m, sp = r["meta"], r["speed"]
        lines.append(
            f"| {engine_label(m)} | {m['label']} | {m['filter']} | {m['threshold']:g} "
            f"| {sp['documents']:,} | {sp['match_seconds']:.1f} | {sp['wall_seconds']:.1f} "
            f"| {sp['documents_per_second']:.2f} | {sp['median_ms']:.1f} | {sp['p99_ms']:.1f} |"
        )
    return "\n".join(lines) + "\n"


def check_tokens(results: list[dict[str, Any]]) -> list[str]:
    """Runs over spaCy tokens with the same documents must have seen the same tokens."""
    digests = {
        (r["meta"]["count"], r["meta"]["token_digest"])
        for r in results
        if r["meta"]["token_digest"] is not None
    }
    counts = Counter(count for count, _ in digests)
    return [f"runs over {n} documents saw different tokens" for n, k in counts.items() if k > 1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=ROOT / "target/m7/runs")
    parser.add_argument("--gold", type=Path, default=HERE / "data")
    parser.add_argument("--splits", type=Path, default=SPLITS)
    parser.add_argument("--out", type=Path, default=ROOT / "target/m7/out")
    args = parser.parse_args()
    gold = {s: load_gold(args.gold / f"gold-{s}.json.gz") for s in ("full", "st21pv")}
    splits = {"test": read_split("test", args.splits), "all": read_split("all", args.splits)}
    results = []
    for path in sorted(args.runs.glob("*.json.gz")):
        run = load_run(path)
        gold_set = "st21pv" if run["meta"]["filter"] == "st21pv" else "full"
        results.append(score_run(run, gold[gold_set], splits))
        print(f"scored {path.name}", file=sys.stderr)
    problems = check_tokens(results)
    for problem in problems:
        print(f"WARNING: {problem}", file=sys.stderr)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "scores.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    (args.out / "scores.md").write_text(markdown(results), encoding="utf-8", newline="\n")
    print(f"wrote {args.out / 'scores.md'}")
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
