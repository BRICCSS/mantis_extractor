"""Compare real match groups, preserving multiplicity, CUI order and scalar offsets."""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

Entry = dict[str, Any]
Group = list[Entry]
Span = tuple[int, int]
LABELS = ("known-bug", "retrieval", "scoring", "ordering", "normalization", "unexplained")


@dataclass
class Metrics:
    quick_groups: int = 0
    rust_groups: int = 0
    equal_groups: int = 0
    shared_spans: int = 0
    different_cui_sets: int = 0
    quick_only_spans: int = 0
    rust_only_spans: int = 0
    common_pairs: int = 0
    absolute_error_sum: float = 0
    absolute_error_max: float = 0
    within_group_order: int = 0

    def add(self, other: "Metrics") -> None:
        for field in fields(self):
            a, b = getattr(self, field.name), getattr(other, field.name)
            setattr(self, field.name, max(a, b) if field.name == "absolute_error_max" else a + b)

    def report(self) -> dict:
        result = asdict(self)
        total_error = result.pop("absolute_error_sum")
        result["absolute_error_mean"] = (
            total_error / self.common_pairs if self.common_pairs else None
        )
        if not self.common_pairs:
            result["absolute_error_max"] = None
        return result


def by_span(groups: list[Group]) -> dict[Span, list[Group]]:
    result = defaultdict(list)
    for group in groups:
        span = (group[0]["start"], group[0]["end"])
        if any((e["start"], e["end"]) != span for e in group):
            raise ValueError("mixed offsets in a match group")
        if len({e["cui"] for e in group}) != len(group):
            raise ValueError("duplicate CUI in a match group")
        result[span].append(group)
    return result


def cuis(group: Group) -> tuple[str, ...]:
    return tuple(e["cui"] for e in group)


def ordering(group: Group, common: set[str]) -> dict:
    entries = [e for e in group if e["cui"] in common]
    return {"cuis": cuis(entries), "ranks": [e["similarity"] + e["preferred"] for e in entries]}


def classify(event: dict, doc: str, run: dict, text: str) -> tuple[str, str]:
    """Attribute the observed fixture differences. New patterns stay visible for review."""
    kind = event["kind"]
    start, end = event.get("span", (0, 0))
    q, r = event["quickumls"], event["rust"]
    if (
        doc == "unicode"
        and "éé" in text[start:end]
        and kind in {"rust-only", "cui-set"}
        and set(r) - set(q) == {"C9000007"}
        and set(q) <= set(r)
    ):
        return (
            "normalization",
            "QuickUMLS rescores composed text against a decomposed term and drops the zero score.",
        )
    if (
        kind == "quick-only"
        and doc == "comma"
        and run["stop_at_invalid_middle"]
        and text[start:end] == "spindle, whorl"
    ):
        return (
            "known-bug",
            "QuickUMLS §8.4 compares token objects to integer indexes and crosses the comma.",
        )
    reason = None
    if (
        doc == "tie"
        and kind in {"rust-only", "quick-only"}
        and run["best_match"]
        and text[start:end] in {"drovex", "drovex."}
    ):
        reason = "The preferred tied synonym changes the leading score and overlap selection."
    elif kind == "group-order" and doc == "tie":
        reason = "Tied synonyms change the first entry used for group priority."
    elif kind == "entry-order" and all(
        side["ranks"] == sorted(side["ranks"], reverse=True) for side in (q, r)
    ):
        reason = "Both rank by score plus preference. Ties and tied synonyms change CUI order."
    elif (
        kind == "entry-fields" and doc == "tie" and set(q) <= {"term", "preferred"} and "term" in q
    ):
        reason = "QuickUMLS keeps the first tied synonym. Rust breaks ties by preference then term."
    if reason:
        return "ordering", reason
    return "unexplained", "No verified cause for this pair of outputs."


def compare_document(quick: list[Group], rust: list[Group]) -> tuple[Metrics, list[dict]]:
    q, r = by_span(quick), by_span(rust)
    metrics = Metrics(quick_groups=len(quick), rust_groups=len(rust))
    events = []

    def event(kind: str, span: Span, left: object, right: object, **details: object) -> None:
        events.append(dict(kind=kind, span=span, quickumls=left, rust=right, **details))

    for span in sorted(q.keys() | r.keys()):
        left, right = q.get(span, []), r.get(span, [])
        a = {e["cui"]: e for g in left for e in g}
        b = {e["cui"]: e for g in right for e in g}
        if not left or not right:
            metrics.quick_only_spans += int(bool(left))
            metrics.rust_only_spans += int(bool(right))
            event("quick-only" if left else "rust-only", span, list(a), list(b))
            continue
        metrics.shared_spans += 1
        if a.keys() != b.keys():
            metrics.different_cui_sets += 1
            event("cui-set", span, sorted(a), sorted(b))
        left_sets, right_sets = (
            Counter(frozenset(cuis(g)) for g in side) for side in (left, right)
        )
        metrics.equal_groups += (left_sets & right_sets).total()
        if len(left) != len(right):
            event("group-count", span, len(left), len(right))
        for g, h in zip(left, right, strict=False):
            common = set(cuis(g)) & set(cuis(h))
            x_order, y_order = ordering(g, common), ordering(h, common)
            if x_order["cuis"] != y_order["cuis"]:
                metrics.within_group_order += 1
                event("entry-order", span, x_order, y_order)
        for cui in sorted(a.keys() & b.keys()):
            x, y = a[cui], b[cui]
            delta = abs(x["similarity"] - y["similarity"])
            metrics.common_pairs += 1
            metrics.absolute_error_sum += delta
            metrics.absolute_error_max = max(metrics.absolute_error_max, delta)
            changed = [key for key in x.keys() | y.keys() if x.get(key) != y.get(key)]
            if changed:
                event(
                    "entry-fields",
                    span,
                    {k: x[k] for k in sorted(changed)},
                    {k: y[k] for k in sorted(changed)},
                    cui=cui,
                )
    left_order, right_order = [s for s in q if s in r], [s for s in r if s in q]
    if left_order != right_order:
        events.append(dict(kind="group-order", quickumls=left_order, rust=right_order))
    return metrics, events


def archive_raw(source: Path, destination: Path) -> None:
    with ZipFile(destination, "w") as archive:
        for name in ("options", "tokens", "quickumls", "rust"):
            filename = f"{name}.json"
            info = ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 0
            archive.writestr(info, (source / filename).read_bytes(), ZIP_DEFLATED, compresslevel=9)


def comma_probe(quick: dict, rust: dict) -> str:
    def found(groups: list[Group]) -> str:
        return (
            "present"
            if any(
                e["cui"] == "C9000016" and (e["start"], e["end"]) == (0, 14)
                for g in groups
                for e in g
            )
            else "absent"
        )

    return " ".join(
        f"In `{name}`, C9000016 over [0, 14) in `spindle, whorl.` is "
        f"{found(quick[name]['comma'])} in QuickUMLS and {found(rust[name]['comma'])} in Rust."
        for name in ("comma-upstream", "comma-strict")
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()

    def read(name: str) -> dict:
        return json.loads((args.source / f"{name}.json").read_text("utf-8"))

    options, tokens, quick, rust = (read(n) for n in ("options", "tokens", "quickumls", "rust"))
    runs = options["runs"]
    if runs.keys() != quick.keys() or runs.keys() != rust.keys():
        raise ValueError("configuration IDs differ")
    total, labels, reports = Metrics(), Counter(), {}
    examples = {}
    rows = []
    for name, run in runs.items():
        if quick[name].keys() != tokens.keys() or rust[name].keys() != tokens.keys():
            raise ValueError(f"document IDs differ in {name}")
        subtotal, documents = Metrics(), {}
        for doc in tokens:
            counts, differences = compare_document(quick[name][doc], rust[name][doc])
            for diff in differences:
                diff["label"], diff["reason"] = classify(diff, doc, run, tokens[doc]["text"])
                labels[diff["label"]] += 1
                examples.setdefault(diff["label"], f"{name}, {doc}. {diff['reason']}")
            subtotal.add(counts)
            documents[doc] = {"metrics": counts.report(), "differences": differences}
        total.add(subtotal)
        reports[name] = {"options": run, "total": subtotal.report(), "documents": documents}
        switches = f"{int(run['best_match'])}/{int(run['ignore_syntax'])}"
        cells = [
            name,
            run["similarity_name"],
            run["threshold"],
            switches,
            run["overlapping_criteria"],
            run["window"],
            ",".join(run["accepted_categories"] or []) or "all",
            f"{subtotal.quick_groups}/{subtotal.rust_groups}",
            subtotal.equal_groups,
            subtotal.shared_spans,
            f"{subtotal.quick_only_spans}/{subtotal.rust_only_spans}",
            subtotal.within_group_order,
        ]
        rows.append("| " + " | ".join(map(str, cells)) + " |")
    out = args.destination
    out.mkdir(parents=True, exist_ok=True)
    summary = {"total": total.report(), "differences": {label: labels[label] for label in LABELS}}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", "utf-8")
    raw_report = json.dumps(summary | {"runs": reports}, ensure_ascii=False, separators=(",", ":"))
    (out / "report.json.gz").write_bytes(
        gzip.compress(raw_report.encode(), compresslevel=9, mtime=0)
    )
    archive_raw(args.source, out / "raw.zip")
    lines = [
        "# QuickUMLS comparison",
        "",
        f"{len(runs)} configurations on {len(tokens)} documents. Of {total.quick_groups:,} "
        f"QuickUMLS groups and {total.rust_groups:,} Rust groups, {total.equal_groups:,} "
        "agree on span and CUI set.",
        "",
        f"{total.different_cui_sets:,} shared spans have different CUI sets. "
        f"Across {total.common_pairs:,} shared span/CUI pairs, "
        f"the maximum absolute score difference is {summary['total']['absolute_error_max']} "
        f"and the mean is {summary['total']['absolute_error_mean']}.",
        "",
        comma_probe(quick, rust),
        "",
        "Full per-document metrics and labeled differences are in `report.json.gz`. "
        "The options, shared tokens and raw matches are in `raw.zip`.",
        "",
        "| Difference | Count | Example |",
        "|---|---:|---|",
        *(f"| {k} | {labels[k]} | {examples.get(k, 'None observed')} |" for k in LABELS),
        "",
        "## By configuration",
        "",
        "Switches are best-match / ignore-syntax (1 enabled). Paired counts are QuickUMLS / Rust. "
        "Equal groups compare offsets and CUI sets. Reordered counts groups with a change "
        "in the relative order of shared CUIs.",
        "",
        "| Run | Measure | Threshold | Switches | Priority | Window | Categories | Groups "
        "| Equal groups | Shared spans | One-sided spans | Reordered |",
        "|---|---|---:|---|---|---:|---|---:|---:|---:|---:|---:|",
        *rows,
        "",
    ]
    (out / "report.md").write_text("\n".join(lines), "utf-8")


if __name__ == "__main__":
    main()
