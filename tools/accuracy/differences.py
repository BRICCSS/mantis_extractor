"""What drives the accuracy differences between the runs (M7 step 6), in aggregate counts.

For each index, filter and threshold with the runs saved:

- D12 item 2 (invalid middle tokens): Mantis Extractor over spaCy tokens with its default
  (stop_at_invalid_middle = true) against the same with QuickUMLS's behavior (--compat). Runs
  made after M7a also differ here in entry order (rank_by_similarity, D12 item 5).
- QuickUMLS against Mantis Extractor with --compat, so only D12 items 1 and 3 remain. Each
  prediction found by one engine only is labeled:
  - tie (D12 item 1): the same span in both, and the other engine's concept is in this engine's
    group with the same rank as its top entry, so the two engines broke a tie differently;
  - normalization (D12 item 3): the span's text changes under Unicode NFKD;
  - span choice: the span is in one engine's output only, and its text doesn't change under NFKD
    (M10a found these to be ties between overlapping candidates that best match broke
    differently);
  - other: anything else.
- Tokenization: Mantis Extractor's own tokenizer and defaults against the same engine over
  spaCy tokens with QuickUMLS's stopwords.
- The prediction rule: how often a group's top entry (ranked by similarity plus the preferred
  flag, as both engines sort) has a lower similarity than another entry of the same group, and
  the exact-match score if the highest-similarity entry were taken instead; and how many kept
  gold mentions have a group at exactly their span with their concept anywhere in it.

    python tools/accuracy/differences.py [--runs target/m7/runs] [--out target/m7/out]

Writes differences.md and differences.json (aggregate numbers only). Standard library only.
"""

import argparse
import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/medmentions"))
from pubtator import read  # noqa: E402
from run import Group, load_run, predictions, rank, run_name  # noqa: E402
from score import GoldRow, load_gold, score  # noqa: E402

MEDMENTIONS = ROOT / "tools/medmentions/data/full/data/corpus_pubtator.txt"
Key = tuple[str, int, int, str]


def keyed(run: dict[str, Any]) -> Counter[Key]:
    return Counter(
        (d["pmid"], s, e, c) for d in run["documents"] for s, e, c in predictions(d["groups"])
    )


def groups_at(run: dict[str, Any]) -> dict[tuple[str, int, int], list[Any]]:
    return {(d["pmid"], g[0], g[1]): g[2] for d in run["documents"] for g in d["groups"]}


def label(
    key: Key,
    mine: dict[tuple[str, int, int], list[Any]],
    theirs: dict[tuple[str, int, int], str],
    texts: dict[str, str],
) -> str:
    """Label a prediction made by one engine only. theirs: the other's only-spans and CUIs."""
    pmid, start, end, _ = key
    if unicodedata.normalize("NFKD", texts[pmid][start:end]) != texts[pmid][start:end]:
        return "normalization"
    other = theirs.get(key[:3])
    if other is None:
        return "span choice"
    entries = mine[key[:3]]
    top = rank(entries[0])
    if any(e[0] == other and rank(e) == top for e in entries):
        return "tie"
    return "other"


def pair(
    a: dict[str, Any], b: dict[str, Any], texts: dict[str, str], labels: bool
) -> dict[str, Any]:
    """Predictions found by only one of two runs, labeled when asked."""
    ka, kb = keyed(a), keyed(b)
    only_a, only_b = ka - kb, kb - ka
    result: dict[str, Any] = {
        "only_first": sum(only_a.values()),
        "only_second": sum(only_b.values()),
    }
    if labels:
        ga, gb = groups_at(a), groups_at(b)
        spans_a = {k[:3]: k[3] for k in only_a}
        spans_b = {k[:3]: k[3] for k in only_b}
        result["labels_first"] = dict(
            Counter(label(k, ga, spans_b, texts) for k in only_a.elements())
        )
        result["labels_second"] = dict(
            Counter(label(k, gb, spans_a, texts) for k in only_b.elements())
        )
    return result


def by_similarity(groups: list[Group]) -> list[tuple[int, int, str]]:
    """The alternative rule: each group's highest-similarity entry (first among ties)."""
    out = []
    for start, end, entries in groups:
        best = max(entries, key=lambda e: e[1])  # max keeps the first of equal values
        out.append((start, end, best[0]))
    return out


def rule(run: dict[str, Any], gold: dict[str, list[GoldRow]]) -> dict[str, Any]:
    groups = [g for d in run["documents"] for g in d["groups"]]
    displaced = sum(1 for _, _, e in groups if any(x[1] > e[0][1] for x in e[1:]))
    pmids = [d["pmid"] for d in run["documents"]]
    alt = {d["pmid"]: by_similarity(d["groups"]) for d in run["documents"]}
    anywhere = 0
    for d in run["documents"]:
        at = {(g[0], g[1]): {e[0] for e in g[2]} for g in d["groups"]}
        anywhere += sum(
            1 for s, e, c, _ in gold.get(d["pmid"], []) if c and c in at.get((s, e), ())
        )
    kept = sum(1 for p in pmids for row in gold.get(p, []) if row[2])
    return {
        "groups": len(groups),
        "top_below_best_similarity": displaced,
        "exact_highest_similarity": score(gold, alt, pmids)["exact"],
        "gold_kept": kept,
        "gold_concept_in_group_at_span": anywhere,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=ROOT / "target/m7/runs")
    parser.add_argument("--gold", type=Path, default=HERE / "data")
    parser.add_argument("--out", type=Path, default=ROOT / "target/m7/out")
    args = parser.parse_args()
    texts = {d.pmid: d.text for d in read(MEDMENTIONS)}
    gold = {s: load_gold(args.gold / f"gold-{s}.json.gz") for s in ("full", "st21pv")}

    def get(
        engine: str, compat: bool, label_: str, filter_: str, t: float
    ) -> dict[str, Any] | None:
        path = args.runs / f"{run_name(engine, compat, label_, filter_, t)}.json.gz"
        return load_run(path) if path.exists() else None

    results = []
    lines = []
    for label_, filter_ in (("all", "st21pv"), ("all", "none"), ("sources", "st21pv")):
        g = gold["st21pv" if filter_ == "st21pv" else "full"]
        for t in (0.7, 0.8, 0.9, 1.0):
            q, s, k, b = (
                get("quickumls", False, label_, filter_, t),
                get("mantis", False, label_, filter_, t),
                get("mantis", True, label_, filter_, t),
                get("mantis-builtin", False, label_, filter_, t),
            )
            if q is None or s is None:
                continue
            row: dict[str, Any] = {"label": label_, "filter": filter_, "threshold": t}
            exact = {
                n: score(g, {d["pmid"]: predictions(d["groups"]) for d in r["documents"]},
                         [d["pmid"] for d in r["documents"]])["exact"]
                for n, r in (("quickumls", q), ("mantis", s), ("mantis-compat", k),
                             ("mantis-builtin", b))
                if r is not None
            }  # fmt: skip
            row["exact"] = exact
            if k is not None:
                row["d12_item2"] = pair(k, s, texts, labels=False)
                row["quickumls_vs_compat"] = pair(q, k, texts, labels=True)
            row["quickumls_vs_mantis"] = pair(q, s, texts, labels=True)
            if b is not None:
                row["tokenization"] = pair(s, b, texts, labels=False)
            row["rule_quickumls"] = rule(q, g)
            row["rule_mantis"] = rule(s, g)
            results.append(row)
            print(f"compared {label_} {filter_} {t:g}", file=sys.stderr)
            lines.append(f"## {label_} index, filter {filter_}, Jaccard {t:g}\n")
            lines.append("```json\n" + json.dumps(row, indent=1) + "\n```\n")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "differences.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    (args.out / "differences.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {args.out / 'differences.md'}")


if __name__ == "__main__":
    main()
