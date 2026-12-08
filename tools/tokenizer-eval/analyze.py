"""Compare tokenizations and matches from an M3.5 run and write the report.

Standard library only. Reads the folder written by prepare.py, the tool crate
and the match_tokens example; writes report.md, summary.json and sample.json.
The report contains short MedMentions text snippets (CC0) and made-up IDs only.
"""

import argparse
import bisect
import json
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

CANDIDATES = ["b", "a-whitespace", "a-bert"]
LABELS = {
    "spacy": "spaCy en_core_web_sm",
    "spacy-nopos": "spaCy tokens, no POS/lemma",
    "b": "B: SimpleTokenizer (UAX #29)",
    "a-whitespace": "A: HF Whitespace",
    "a-bert": "A: HF BertPreTokenizer",
}
RUNS = {
    "syntax": "syntax rules on (B and A have no POS tags)",
    "ignore-syntax": "ignore_syntax = true",
}
EXAMPLES = 3
TOP = 20
SNIPPET = 40

Span = tuple[int, int]
Spans = dict[str, list[Span]]


def load(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def spacy_spans(tokens: dict[str, Any]) -> Spans:
    return {
        p: [(t["start"], t["end"]) for t in d["tokens"] if not t["is_space"]]
        for p, d in tokens.items()
    }


def ratio(part: float, whole: float) -> float | None:
    return part / whole if whole else None


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.2f}%"


# Tokenization agreement


def boundaries(spans: Iterable[Span]) -> set[int]:
    return {offset for span in spans for offset in span}


def internal(text: str, offsets: set[int]) -> set[int]:
    """Boundaries with non-whitespace text on both sides, i.e. inside a chunk."""
    return {
        i
        for i in offsets
        if 0 < i < len(text) and not text[i - 1].isspace() and not text[i].isspace()
    }


def agreement(texts: dict[str, str], ref: Spans, cand: Spans) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    for pmid, text in texts.items():
        r, c = set(ref[pmid]), set(cand[pmid])
        counts["ref_tokens"] += len(r)
        counts["cand_tokens"] += len(c)
        counts["exact_tokens"] += len(r & c)
        rb, cb = boundaries(r), boundaries(c)
        counts["ref_boundaries"] += len(rb)
        counts["cand_boundaries"] += len(cb)
        counts["common_boundaries"] += len(rb & cb)
        ri, ci = internal(text, rb), internal(text, cb)
        counts["ref_internal"] += len(ri)
        counts["cand_internal"] += len(ci)
        counts["common_internal"] += len(ri & ci)
    return {
        **counts,
        "exact_token_recall": ratio(counts["exact_tokens"], counts["ref_tokens"]),
        "exact_token_precision": ratio(counts["exact_tokens"], counts["cand_tokens"]),
        "boundary_precision": ratio(counts["common_boundaries"], counts["cand_boundaries"]),
        "boundary_recall": ratio(counts["common_boundaries"], counts["ref_boundaries"]),
        "internal_precision": ratio(counts["common_internal"], counts["cand_internal"]),
        "internal_recall": ratio(counts["common_internal"], counts["ref_internal"]),
    }


def gold_alignment(gold: dict[str, list[list[Any]]], spans: Spans) -> dict[str, Any]:
    total = aligned = start_ok = end_ok = 0
    for pmid, mentions in gold.items():
        starts = {s for s, _ in spans[pmid]}
        ends = {e for _, e in spans[pmid]}
        for m in mentions:
            total += 1
            start_ok += m[0] in starts
            end_ok += m[1] in ends
            aligned += m[0] in starts and m[1] in ends
    return {
        "mentions": total,
        "aligned": aligned,
        "aligned_share": ratio(aligned, total),
        "start_share": ratio(start_ok, total),
        "end_share": ratio(end_ok, total),
    }


# Disagreement categories

DASHES = set("-\u2010\u2011\u2012\u2013\u2014\u2015\u2212")
QUOTES = set('"“”„«»')
APOSTROPHES = set("'\u2019\u2018`\u00b4")
BRACKETS = set("()[]{}")
MATH = set("+=<>±\u00d7÷≤≥≈~\u223c^*")
UNITS = set("°µ%‰")
# A period between letters, as in "e.g.", "U.S." or "i.v.".
ABBREVIATION = re.compile(r"[^\W\d_]\.[^\W\d_]")


def char_class(ch: str) -> str:
    if ch.isdigit():
        return "digit"
    if "GREEK" in unicodedata.name(ch, ""):
        return "greek"
    if ch.isalpha():
        return "letter"
    return "other"


def context(chunk: str, i: int, marks: set[str]) -> str:
    """Where the mark next to the cut at i sits: its neighbours inside the chunk."""
    k = i - 1 if chunk[i - 1] in marks else i
    if k in (0, len(chunk) - 1):
        return "at chunk edge"
    sides = {char_class(chunk[k - 1]), char_class(chunk[k + 1])}
    sides = {"letter" if c == "greek" else c for c in sides}
    if "other" in sides:
        return "next to punctuation"
    if sides == {"letter"}:
        return "between letters"
    if sides == {"digit"}:
        return "between digits"
    return "between letter and digit"


MARKS = [
    ("hyphen or dash", DASHES),
    ("slash", {"/"}),
    ("parenthesis or bracket", BRACKETS),
    ("apostrophe", APOSTROPHES),
    ("double quote", QUOTES),
]


def classify(chunk: str, i: int) -> str:  # noqa: PLR0911, PLR0912
    """Label the cut between chunk[i - 1] and chunk[i]."""
    left, right = chunk[i - 1], chunk[i]
    pair = {left, right}
    for label, marks in MARKS:
        if pair & marks:
            return f"{label}, {context(chunk, i, marks)}"
    if pair & {".", ","}:
        # Look at the neighbours of the punctuation mark itself, not of the cut.
        k = i - 1 if left in ".," else i
        mark = chunk[k]
        before = chunk[k - 1] if k > 0 else " "
        after = chunk[k + 1] if k + 1 < len(chunk) else " "
        between_digits = before.isdigit() and after.isdigit()
        if mark == ",":
            return "comma between digits" if between_digits else "comma"
        if between_digits:
            return "decimal point"
        if ABBREVIATION.search(chunk):
            return "abbreviation with periods"
        if k == len(chunk) - 1:
            return "final period"
        return "period, other"
    if pair & {":", ";"}:
        return f"colon or semicolon, {context(chunk, i, {':', ';'})}"
    if pair & UNITS:
        return "percent, degree or unit sign"
    if pair & MATH:
        return f"math or comparison symbol, {context(chunk, i, MATH)}"
    classes = {char_class(left), char_class(right)}
    if "greek" in classes:
        return "Greek letter"
    if classes == {"letter", "digit"}:
        return "letter-digit transition"
    if classes <= {"letter", "digit"}:
        return "inside a word"
    odd = next(c for c in (left, right) if char_class(c) == "other")
    category = unicodedata.category(odd)
    if category.startswith("S"):
        return f"other symbol ({category})"
    return f"other punctuation ({category})"


def chunks(text: str) -> Iterable[tuple[int, int]]:
    for m in re.finditer(r"\S+", text):
        yield m.start(), m.end()


def segmented(chunk: str, start: int, cuts: Iterable[int]) -> str:
    out, last = [], 0
    for cut in sorted(cuts):
        out.append(chunk[last : cut - start])
        last = cut - start
    out.append(chunk[last:])
    return "|".join(out)


def snippet(text: str) -> str:
    return text if len(text) <= SNIPPET else text[: SNIPPET - 1] + "…"


def disagreements(texts: dict[str, str], ref: Spans, cand: Spans) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    examples: dict[str, list[str]] = defaultdict(list)
    seen: dict[str, set[str]] = defaultdict(set)
    chunk_total = chunk_diff = 0
    for pmid, text in texts.items():
        rb = sorted(internal(text, boundaries(ref[pmid])))
        cb = sorted(internal(text, boundaries(cand[pmid])))
        for start, end in chunks(text):
            chunk_total += 1
            r = set(rb[bisect.bisect_right(rb, start) : bisect.bisect_left(rb, end)])
            c = set(cb[bisect.bisect_right(cb, start) : bisect.bisect_left(cb, end)])
            if r == c:
                continue
            chunk_diff += 1
            chunk = text[start:end]
            shown = (
                f"`{snippet(chunk)}`: spaCy `{snippet(segmented(chunk, start, r))}`, "
                f"candidate `{snippet(segmented(chunk, start, c))}`"
            )
            for cut, side in [(b, "candidate splits") for b in sorted(c - r)] + [
                (b, "spaCy splits") for b in sorted(r - c)
            ]:
                key = f"{classify(chunk, cut - start)}: {side}"
                counts[key] += 1
                if len(examples[key]) < EXAMPLES and chunk not in seen[key]:
                    seen[key].add(chunk)
                    examples[key].append(shown)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "chunks": chunk_total,
        "chunks_differing": chunk_diff,
        "boundaries_differing": sum(counts.values()),
        "categories": [
            {"category": k, "boundaries": n, "examples": examples[k]} for k, n in ranked
        ],
    }


# Matches


def groups(
    matches: dict[str, list[list[dict[str, Any]]]],
) -> dict[tuple[str, int, int], frozenset[str]]:
    out: dict[tuple[str, int, int], frozenset[str]] = {}
    for pmid, doc in matches.items():
        for group in doc:
            key = (pmid, group[0]["start"], group[0]["end"])
            out[key] = out.get(key, frozenset()) | {e["cui"] for e in group}
    return out


def compare_groups(
    ref: dict[tuple[str, int, int], frozenset[str]],
    cand: dict[tuple[str, int, int], frozenset[str]],
) -> dict[str, int]:
    shared = ref.keys() & cand.keys()
    return {
        "reference_groups": len(ref),
        "candidate_groups": len(cand),
        "equal_groups": sum(ref[k] == cand[k] for k in shared),
        "shared_spans_different_concepts": sum(ref[k] != cand[k] for k in shared),
        "spans_only_reference": len(ref.keys() - cand.keys()),
        "spans_only_candidate": len(cand.keys() - ref.keys()),
    }


def gold_recall(
    gold: dict[str, list[list[Any]]], found: dict[tuple[str, int, int], frozenset[str]]
) -> dict[str, Any]:
    total = hits = 0
    for pmid, mentions in gold.items():
        for start, end, cui in mentions:
            total += 1
            hits += cui in found.get((pmid, start, end), frozenset())
    return {"mentions": total, "recalled": hits, "recall": ratio(hits, total)}


def match_examples(
    texts: dict[str, str],
    ref: dict[tuple[str, int, int], frozenset[str]],
    cand: dict[tuple[str, int, int], frozenset[str]],
) -> dict[str, list[str]]:
    def show(keys: Iterable[tuple[str, int, int]]) -> list[str]:
        return [
            f"`{snippet(texts[p][s:e])}` [{s}, {e}) in {p}" for p, s, e in sorted(keys)[:EXAMPLES]
        ]

    return {
        "only_reference": show(ref.keys() - cand.keys()),
        "only_candidate": show(cand.keys() - ref.keys()),
    }


# Report


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    # Text columns left, numeric columns right.
    align = ["---" if h in {header[0], "Examples"} else "---:" for h in header]
    return [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(align) + "|",
        *("| " + " | ".join(r) + " |" for r in rows),
    ]


def report(summary: dict[str, Any]) -> str:
    lines = [
        "# M3.5 tokenizer evidence: results",
        "",
        f"{summary['sample']['size']} MedMentions documents, seed {summary['sample']['seed']} "
        f"(IDs in [sample.json](sample.json)). {summary['environment']['model']} on spaCy "
        f"{summary['environment']['spacy']}, Python {summary['environment']['python']}. "
        "Character offsets throughout. Gold recall is a rough indicator of how tokenization "
        "affects matching, **not** a benchmark of the product: the vocabulary is built from "
        "the gold mention strings themselves.",
        "",
        "## Token agreement with spaCy",
        "",
        "Boundaries are token starts and ends. Internal boundaries have non-whitespace text "
        "on both sides, so they exclude the cuts every tokenizer makes at whitespace.",
        "",
    ]
    rows = []
    for name in CANDIDATES:
        a = summary["agreement"][name]
        rows.append(
            [
                LABELS[name],
                f"{a['cand_tokens']:,}",
                pct(a["exact_token_recall"]),
                pct(a["boundary_precision"]),
                pct(a["boundary_recall"]),
                pct(a["internal_precision"]),
                pct(a["internal_recall"]),
            ]
        )
    spacy_tokens = summary["agreement"][CANDIDATES[0]]["ref_tokens"]
    lines += table(
        [
            "Tokenizer",
            "Tokens",
            "spaCy tokens reproduced",
            "Boundary P",
            "Boundary R",
            "Internal P",
            "Internal R",
        ],
        [["spaCy en_core_web_sm", f"{spacy_tokens:,}", "100%", "", "", "", ""], *rows],
    )
    lines += [
        "",
        "## Gold mentions that start and end on token boundaries",
        "",
        "A mention can only be matched exactly if both its ends fall on token boundaries.",
        "",
    ]
    rows = []
    for name in ["spacy", *CANDIDATES]:
        row = [LABELS[name]]
        for gold_set in ("st21pv", "full"):
            g = summary["gold_alignment"][gold_set][name]
            row += [pct(g["aligned_share"]), pct(g["start_share"]), pct(g["end_share"])]
        rows.append(row)
    sizes = {s: summary["gold_alignment"][s]["spacy"]["mentions"] for s in ("st21pv", "full")}
    lines += table(
        [
            "Tokenizer",
            f"st21pv aligned ({sizes['st21pv']:,})",
            "start",
            "end",
            f"full aligned ({sizes['full']:,})",
            "start",
            "end",
        ],
        rows,
    )
    lines += ["", "## Tokenization speed", ""]
    lines += [
        "Rough single-run measure: one untimed warm-up pass, then one timed pass over the "
        "sample on one thread, same machine. spaCy is timed in Python; the full pipeline "
        "(tagger, parser and so on) is shown only for context.",
        "",
    ]
    rows = [
        [
            label,
            f"{t['documents_per_second']:,.0f}",
            f"{t['tokens']:,}",
            f"{t['seconds']:.3f}",
        ]
        for label, t in summary["timing"].items()
    ]
    lines += table(["Tokenizer", "Documents/s", "Tokens", "Seconds"], rows)
    lines += ["", "## Matching", ""]
    lines += [
        "Same vocabulary and options for every tokenizer; only the tokens differ. Groups are "
        "keyed by character span; equal groups have the same span and concept set.",
        "",
    ]
    for run, label in RUNS.items():
        lines += [f"### Run `{run}`: {label}", ""]
        rows = []
        for ref in ("spacy", "spacy-nopos"):
            for name in ["spacy-nopos", *CANDIDATES]:
                if name == ref:
                    continue
                c = summary["matches"][run][ref][name]
                rows.append(
                    [
                        f"{LABELS[name]} vs {ref}",
                        f"{c['reference_groups']:,}",
                        f"{c['candidate_groups']:,}",
                        f"{c['equal_groups']:,}",
                        f"{c['shared_spans_different_concepts']:,}",
                        f"{c['spans_only_reference']:,}",
                        f"{c['spans_only_candidate']:,}",
                    ]
                )
            if run == "ignore-syntax":
                break
        lines += table(
            [
                "Candidate vs reference",
                "Ref groups",
                "Cand groups",
                "Equal",
                "Same span, other concepts",
                "Only ref",
                "Only cand",
            ],
            rows,
        )
        lines += ["", "Gold recall (st21pv, exact span and made-up ID):", ""]
        rows = [
            [
                name,
                f"{r['recalled']:,} / {r['mentions']:,}",
                pct(r["recall"]),
            ]
            for name, r in summary["gold_recall"][run].items()
        ]
        lines += [*table(["Tokens", "Recalled", "Recall"], rows), ""]
        for name in CANDIDATES:
            ex = summary["match_examples"][run][name]
            lines.append(f"- {LABELS[name]}: only spaCy: {'; '.join(ex['only_reference'])}")
            lines.append(f"  only candidate: {'; '.join(ex['only_candidate'])}")
        lines.append("")
    lines += ["## Disagreement categories", ""]
    lines += [
        "Text is cut into whitespace-separated chunks. Each internal boundary that one side "
        "has and the other lacks is labeled by the characters on either side of it. Counts "
        f"are boundaries. Top {TOP} per candidate, up to {EXAMPLES} examples each.",
        "",
    ]
    for name in CANDIDATES:
        d = summary["disagreements"][name]
        lines += [
            f"### {LABELS[name]}",
            "",
            f"{d['chunks_differing']:,} of {d['chunks']:,} chunks differ; "
            f"{d['boundaries_differing']:,} boundaries differ.",
            "",
        ]
        rows = [
            [c["category"], f"{c['boundaries']:,}", "<br>".join(c["examples"])]
            for c in d["categories"][:TOP]
        ]
        lines += [*table(["Category", "Boundaries", "Examples"], rows), ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="folder written by the M3.5 run")
    parser.add_argument("results", type=Path, help="folder for report.md and summary.json")
    args = parser.parse_args()
    run: Path = args.run
    texts: dict[str, str] = load(run / "documents.json")
    gold = load(run / "gold.json")
    tokens = {"spacy": spacy_spans(load(run / "tokens.spacy.json"))}
    for name in CANDIDATES:
        raw = load(run / f"tokens.{name}.json")
        tokens[name] = {p: [(s, e) for s, e in spans] for p, spans in raw.items()}
    matches = {
        name: load(run / f"matches.{name}.json") for name in ["spacy", "spacy-nopos", *CANDIDATES]
    }
    timing = {
        "spaCy tokenizer only": load(run / "timing.spacy.json")["spacy-tokenizer"],
        "spaCy full pipeline (context)": load(run / "timing.spacy.json")["spacy-pipeline"],
    } | {LABELS[k]: v for k, v in load(run / "timing.rust.json").items()}
    sample = load(run / "sample.json")
    summary: dict[str, Any] = {
        "sample": sample,
        "environment": load(run / "environment.json"),
        "options": {k: v for k, v in load(run / "options.json").items() if k != "stopwords"},
        "timing": timing,
        "agreement": {n: agreement(texts, tokens["spacy"], tokens[n]) for n in CANDIDATES},
        "gold_alignment": {
            s: {n: gold_alignment(gold[s], tokens[n]) for n in ["spacy", *CANDIDATES]}
            for s in ("st21pv", "full")
        },
        "disagreements": {n: disagreements(texts, tokens["spacy"], tokens[n]) for n in CANDIDATES},
        "matches": {},
        "gold_recall": {},
        "match_examples": {},
    }
    for run_name in RUNS:
        found = {n: groups(m[run_name]) for n, m in matches.items()}
        summary["matches"][run_name] = {
            ref: {n: compare_groups(found[ref], found[n]) for n in found if n != ref}
            for ref in ("spacy", "spacy-nopos")
        }
        summary["gold_recall"][run_name] = {
            LABELS[n]: gold_recall(gold["st21pv"], found[n]) for n in found
        }
        summary["match_examples"][run_name] = {
            n: match_examples(texts, found["spacy"], found[n]) for n in CANDIDATES
        }
    results: Path = args.results
    results.mkdir(parents=True, exist_ok=True)
    for name, obj in (("summary.json", summary), ("sample.json", sample)):
        (results / name).write_text(
            json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
        )
    (results / "report.md").write_text(report(summary), encoding="utf-8", newline="\n")
    print(f"wrote {results / 'report.md'}")


if __name__ == "__main__":
    main()
