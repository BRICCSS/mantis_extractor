"""Agreement between QuickUMLS and Mantis Extractor on a full vocabulary (M10a step 4, R8.9).

Both engines match the same MedMentions documents over the same en_core_web_sm tokens, with
Jaccard 0.7 (--threshold), window 5, minimum length 3, score overlap criteria, syntax rules,
every category, QuickUMLS's stopwords, and invalid middle tokens allowed
(stop_at_invalid_middle = false, so QuickUMLS's §8 item 4 bug isn't a difference). Each engine
runs in its own process and saves its match groups, with best match on and off, under --work;
those files hold vocabulary strings and stay there (git-ignored). The compare step writes
aggregate counts only.

Differences get labels that don't depend on the M3 fixtures:

- ordering (D12 item 1): the two sides differ only in which tied synonym leads a concept (term
  and preferred flag), in the order of entries whose ranks are sorted on both sides, or, with
  best match, in which overlapping span wins although both engines found exactly the same
  candidates (concept IDs and similarities) around it.
- normalization (D12 item 3): the matched text changes under Unicode NFKD.
- threshold (D12 item 4): every candidate that differs around the span is one Mantis
  Extractor keeps and QuickUMLS's SimString drops: its retrieval Jaccard (trigrams without marks,
  repeats counted) is exactly the threshold, and SimString's rounded bound asks for one more
  shared trigram. Common at 0.9. The reported similarity is rescored on trigram sets, so it can
  differ from the threshold (for example 1.0 when the term only repeats a trigram).
- duplicate: with best match off, QuickUMLS returns the same group twice at a span where Mantis
  Extractor returns it once (the last-token shortcut in the reference's §5a; see
  docs/notes/M1-core-matcher.md).
- unexplained: anything else. Counted, and listed with offsets (no text) under --work.

    conda activate mantis-compare
    $env:PYTHONHASHSEED = '0'
    python tools/compare/agreement_umls.py run --engine quickumls --index <folder> --work <dir> \
        [--budget <seconds>]
    python tools/compare/agreement_umls.py run --engine mantis --index <pointer> --work <dir>

With --budget, QuickUMLS stops after the document that passes that many seconds, and the
Mantis Extractor run then matches the same documents.
    python tools/compare/agreement_umls.py compare --work <dir> --out <markdown>
"""

import argparse
import gzip
import hashlib
import json
import math
import os
import sys
import time
import unicodedata
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MEDMENTIONS = ROOT / "tools/medmentions/data/full/data/corpus_pubtator.txt"
OPTIONS: dict[str, Any] = {
    "threshold": 0.7,
    "similarity_name": "jaccard",
    "window": 5,
    "min_match_length": 3,
    "overlapping_criteria": "score",
    "keep_uppercase": False,
}
MODES = {"best": True, "all": False}
# Differences in which spans or concepts were found, as opposed to order or tied synonyms.
CONCEPT_KINDS = {"quick-only", "rust-only", "cui-set", "group-count"}
FIELDS = ("start", "end", "cui", "similarity", "term", "preferred")

Entry = dict[str, Any]
Group = list[Entry]


TEXT_FILE: list[Path] = []  # set by --text-file: one document per line, for testing the tool


def documents(count: int) -> list[str]:
    if TEXT_FILE:
        return TEXT_FILE[0].read_text(encoding="utf-8").splitlines()[:count]
    sys.path.insert(0, str(ROOT / "tools/medmentions"))
    from pubtator import read  # noqa: PLC0415

    return [doc.text for doc in read(MEDMENTIONS)[:count]]


def token_digest(doc: Any) -> str:
    """A fingerprint of the token fields the engines read, to check both saw the same Doc."""
    fields = [(t.idx, len(t), t.pos_, t.lemma_, t.is_punct, t.like_num, t.is_space) for t in doc]
    return hashlib.sha256(json.dumps(fields).encode("utf-8")).hexdigest()


def quickumls_groups(index: str, stopwords_out: Path) -> Any:
    from quickumls import QuickUMLS  # noqa: PLC0415

    matcher = QuickUMLS(index, spacy_component=True, accepted_semtypes=None, **OPTIONS)
    stopwords_out.write_text(json.dumps(sorted(matcher._stopwords)), encoding="utf-8")

    def match(doc: Any, best_match: bool) -> list[Group]:
        groups = matcher._match(doc, best_match=best_match, ignore_syntax=False)
        return [
            [{k: (int(e[k]) if k == "preferred" else e[k]) for k in FIELDS} for e in group]
            for group in groups
        ]

    return match


def mantis_groups(index: str, stopwords: list[str]) -> Any:
    from mantis_extractor import Extractor, Source, Vocabulary  # noqa: PLC0415
    from mantis_extractor import spacy_component as sc  # noqa: PLC0415

    extractor = Extractor(
        # QuickUMLS's entry order (D12 item 5), so ordering isn't a difference.
        [Source(Vocabulary.open(index), "umls", rank_by_similarity=False, **OPTIONS)],
        stopwords=stopwords,
        stop_at_invalid_middle=False,
    )

    def match(doc: Any, best_match: bool) -> list[Group]:
        found = extractor._match_token_array(  # pyright: ignore[reportPrivateUsage]
            doc.text,
            doc.to_array(sc._COLUMNS),  # pyright: ignore[reportPrivateUsage]
            sc._POS_IDS,  # pyright: ignore[reportPrivateUsage]
            sc._NEGATIONS,  # pyright: ignore[reportPrivateUsage]
            use_is_stop=False,
            best_match=best_match,
            ignore_syntax=False,
        )
        groups = []
        for first, end, matches in found:
            start_char, end_char = doc[first:end].start_char, doc[first:end].end_char
            groups.append(
                [
                    {
                        "start": start_char,
                        "end": end_char,
                        "cui": m.concept_id,
                        "similarity": m.similarity,
                        "term": m.term,
                        "preferred": int(m.preferred),
                    }
                    for m in matches
                ]
            )
        return groups

    return match


def run(engine: str, index: str, work: Path, count: int, budget: float) -> None:
    """Match up to count documents. QuickUMLS stops after the document that passes budget
    seconds (if given); Mantis Extractor then matches the same documents QuickUMLS did."""
    import spacy  # noqa: PLC0415

    if os.environ.get("PYTHONHASHSEED") != "0":
        raise SystemExit("set PYTHONHASHSEED=0 before starting Python, as M3 does")
    stopwords_file = work / "agreement-stopwords.json"
    quickumls_file = work / "agreement-quickumls.json.gz"
    if engine == "mantis" and quickumls_file.exists():
        with gzip.open(quickumls_file, "rt", encoding="utf-8") as f:
            count = len(json.load(f)["tokens"])
    nlp = spacy.load("en_core_web_sm", exclude=["ner"])
    docs = list(nlp.pipe(documents(count)))
    if engine == "quickumls":
        match = quickumls_groups(index, stopwords_file)
    else:
        match = mantis_groups(index, json.loads(stopwords_file.read_text(encoding="utf-8")))
    groups: dict[str, list[list[Group]]] = {mode: [] for mode in MODES}
    started = time.perf_counter()
    done = 0
    for doc in docs:
        for mode, best in MODES.items():
            groups[mode].append(match(doc, best))
        done += 1
        if budget and time.perf_counter() - started >= budget:
            break
    print(f"{engine}: {done} of {len(docs)} documents in {time.perf_counter() - started:.0f} s")
    result = {
        "threshold": OPTIONS["threshold"],
        "tokens": [token_digest(doc) for doc in docs[:done]],
        "groups": groups,
    }
    with gzip.open(work / f"agreement-{engine}.json.gz", "wt", encoding="utf-8") as out:
        json.dump(result, out)


def nfkd_changes(text: str) -> bool:
    return unicodedata.normalize("NFKD", text) != text


def candidates_around(groups: list[Group], start: int, end: int) -> dict[tuple[int, int], Any]:
    """Each candidate span overlapping [start, end), with its concept IDs and similarities."""
    found = {}
    for group in groups:
        s, e = group[0]["start"], group[0]["end"]
        if s < end and start < e:
            found[(s, e)] = sorted((x["cui"], round(x["similarity"], 9)) for x in group)
    return found


def simstring_features(text: str) -> Counter[str]:
    """SimString's trigrams as QuickUMLS builds them: no begin or end marks, repeats counted."""
    return Counter(text[i : i + 3] for i in range(len(text) - 2))


def simstring_drops(text: str, term: str, threshold: float) -> bool:
    """Whether the pair's retrieval Jaccard is exactly the threshold and SimString's rounded
    overlap bound, ceil(a * (|X| + |Y|) / (1 + a)), asks for one trigram more (D12 item 4)."""
    x, y = simstring_features(text.lower()), simstring_features(term.lower())
    size_x, size_y = x.total(), y.total()
    overlap = (x & y).total()
    exact = Fraction(overlap, size_x + size_y - overlap) == Fraction(str(threshold))
    return exact and math.ceil(threshold * (size_x + size_y) / (1 + threshold)) > overlap


# QuickUMLS leaves DET tokens out of a span's text (reference §5a), and so does Mantis
# Extractor. The saved runs hold no POS tags, so the threshold label also tries the span without
# these common determiners; a span this misses stays unexplained.
DETERMINERS = frozenset(
    {
        "a",
        "an",
        "the",
        "this",
        "that",
        "these",
        "those",
        "some",
        "any",
        "each",
        "every",
        "no",
        "another",
        "either",
        "neither",
    }
)


def span_texts(text: str) -> list[str]:
    """The span's text, and the same text without common determiners."""
    words = text.split()
    return [text, " ".join(w for w in words if w.lower() not in DETERMINERS)]


def at_threshold_only(
    text: str, all_q: list[Group], all_r: list[Group], span: tuple[int, int], *, threshold: float
) -> bool:
    """Whether the candidates around [start, end) differ only by Mantis Extractor entries that
    QuickUMLS's SimString drops at exactly the threshold (D12 item 4)."""
    start, end = span
    q, r = candidates_around(all_q, start, end), candidates_around(all_r, start, end)
    if any(set(q.get(span, [])) - set(r.get(span, [])) for span in q):
        return False
    extra = [
        (s, e, x)
        for group in all_r
        for s, e in [(group[0]["start"], group[0]["end"])]
        if s < end and start < e
        for x in group
        if (x["cui"], round(x["similarity"], 9)) not in q.get((s, e), [])
    ]
    return bool(extra) and all(
        any(simstring_drops(t, x["term"], threshold) for t in span_texts(text[s:e]))
        for s, e, x in extra
    )


def label(  # noqa: PLR0911, PLR0913 - one return per label rule
    event: dict[str, Any],
    text: str,
    mode: str,
    all_q: list[Group],
    all_r: list[Group],
    *,
    threshold: float,
) -> str:
    kind = event["kind"]
    if kind == "group-order":
        return "group-order"
    start, end = event["span"]
    if nfkd_changes(text[start:end]):
        return "normalization"
    if kind == "entry-fields":
        return "ordering" if set(event["quickumls"]) <= {"term", "preferred"} else "unexplained"
    if kind == "entry-order":
        ranked = all(
            side["ranks"] == sorted(side["ranks"], reverse=True)
            for side in (event["quickumls"], event["rust"])
        )
        return "ordering" if ranked else "unexplained"
    if kind == "group-count" and mode == "all":
        at_q = [g for g in all_q if (g[0]["start"], g[0]["end"]) == (start, end)]
        at_r = [g for g in all_r if (g[0]["start"], g[0]["end"]) == (start, end)]
        if len(at_r) == 1 and len(at_q) > 1 and all(g == at_q[0] for g in at_q):
            return "duplicate"
    if kind in {"quick-only", "rust-only", "cui-set"} and mode == "best":
        q, r = candidates_around(all_q, start, end), candidates_around(all_r, start, end)
        if q == r:
            return "ordering"
        changed = [span for span in q.keys() | r.keys() if q.get(span) != r.get(span)]
        if changed and all(nfkd_changes(text[s:e]) for s, e in changed):
            return "normalization"
    if kind in {"quick-only", "rust-only", "cui-set"} and at_threshold_only(
        text, all_q, all_r, (start, end), threshold=threshold
    ):
        return "threshold"
    return "unexplained"


def compare(work: Path, out: Path) -> None:
    sys.path.insert(0, str(HERE))
    from compare import Metrics, compare_document  # noqa: PLC0415

    def load(engine: str) -> dict[str, Any]:
        with gzip.open(work / f"agreement-{engine}.json.gz", "rt", encoding="utf-8") as f:
            return json.load(f)

    quick, rust = load("quickumls"), load("mantis")
    if quick["tokens"] != rust["tokens"]:
        raise SystemExit("the two runs saw different tokens")
    # Runs saved before M10b hold no threshold; they used 0.7.
    threshold = quick.get("threshold", 0.7)
    if rust.get("threshold", 0.7) != threshold:
        raise SystemExit("the two runs used different thresholds")
    texts = documents(len(quick["tokens"]))
    lines = []
    unexplained = []
    for mode, best in MODES.items():
        total = Metrics()
        labels: Counter[str] = Counter()
        kinds: Counter[tuple[str, str]] = Counter()
        identical = same_concepts = 0
        for i, text in enumerate(texts):
            q, r = quick["groups"][mode][i], rust["groups"][mode][i]
            metrics, events = compare_document(q, r)
            total.add(metrics)
            identical += int(not events)
            same_concepts += int(not any(e["kind"] in CONCEPT_KINDS for e in events))
            for event in events:
                all_q, all_r = quick["groups"]["all"][i], rust["groups"]["all"][i]
                name = label(event, text, mode, all_q, all_r, threshold=threshold)
                labels[name] += 1
                kinds[(event["kind"], name)] += 1
                if name == "unexplained":
                    unexplained.append(
                        {"mode": mode, "doc": i, "kind": event["kind"], "span": event.get("span")}
                    )
        report = total.report()
        lines += [
            f"### Best match {'on' if best else 'off'}",
            "",
            f"- Documents: {len(texts)}; identical output: {identical} "
            f"({identical / len(texts):.1%}); same spans and concepts: {same_concepts} "
            f"({same_concepts / len(texts):.1%})",
            f"- Groups: QuickUMLS {report['quick_groups']}, Mantis Extractor "
            f"{report['rust_groups']}; with the same concept set at the same span: "
            f"{report['equal_groups']}",
            f"- Spans found by both: {report['shared_spans']}; QuickUMLS only: "
            f"{report['quick_only_spans']}; Mantis Extractor only: {report['rust_only_spans']}; "
            f"shared spans with different concept sets: {report['different_cui_sets']}",
            f"- Concept pairs compared: {report['common_pairs']}; similarity difference mean "
            f"{report['absolute_error_mean']}, max {report['absolute_error_max']}",
            "",
            "| Difference | Label | Count |",
            "|---|---|---:|",
            *[f"| {k} | {lab} | {n} |" for (k, lab), n in sorted(kinds.items())],
            "",
            "Totals by label: " + ", ".join(f"{k} {n}" for k, n in sorted(labels.items())),
            "",
        ]
    out.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    (work / "agreement-unexplained.json").write_text(json.dumps(unexplained), encoding="utf-8")
    print(f"wrote {out}; {len(unexplained)} unexplained differences listed under {work}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "compare"))
    parser.add_argument("--engine", choices=("quickumls", "mantis"))
    parser.add_argument("--index")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.7,
        help="Jaccard threshold for both engines (default 0.7, the committed runs; M10b: 0.9)",
    )
    parser.add_argument("--text-file", type=Path, help="one document per line, not MedMentions")
    parser.add_argument(
        "--budget", type=float, default=0, help="QuickUMLS: stop after this many seconds"
    )
    args = parser.parse_args()
    if args.text_file:
        TEXT_FILE.append(args.text_file)
    OPTIONS["threshold"] = args.threshold
    args.work.mkdir(parents=True, exist_ok=True)
    if args.command == "run":
        if not args.engine or not args.index:
            parser.error("run needs --engine and --index")
        run(args.engine, args.index, args.work, args.count, args.budget)
    else:
        if not args.out:
            parser.error("compare needs --out")
        compare(args.work, args.out)


if __name__ == "__main__":
    main()
