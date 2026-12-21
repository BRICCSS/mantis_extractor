"""M8b step 3: where QuickUMLS's time goes per span, on an index built beforehand (M10a).

Run in the M3 environment (tools/compare/environment.yml), which has QuickUMLS:

    conda activate mantis-compare
    for t in 0.7 0.8 0.9 1.0; do
      python tools/retrieval-eval/quickumls_profile.py \
          --quickumls-index target/m10a/quickumls-index --docs 50 --threshold $t --budget 900
    done

Run one threshold per process. With these timers in place, a second QuickUMLS matcher built in
the same process found no SimString candidates at all, while the first matcher was still alive.

For the given Jaccard threshold, it matches the first MedMentions abstracts (parsed once with
en_core_web_sm, as M10a did), once untimed and then once timed, and wraps QuickUMLS's own
steps with timers:

- ``_make_ngrams``: span generation with syntax rules
- ``ss_db.get``: the SimString search, one call per span, and the candidates it returns
- ``cuisem_db.get``: the concept lookup, one call per candidate
- ``toolbox.get_similarity``: rescoring, one call per candidate
- ``_select_terms``: best-match selection

The rest of ``_get_all_matches`` is QuickUMLS's own Python work per span and per candidate.
The timers add a little time to every call; the report says how much. Only aggregate numbers
are printed: no text, terms or concept IDs (R12). Progress goes to stderr.
"""

import argparse
import statistics
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quickumls_timing import OPTIONS, documents, progress

Stats = defaultdict[str, list[float]]


def wrap(stats: Stats, name: str, function: Callable[..., Any], count: bool = False) -> Any:
    """``function`` with each call's seconds added to ``stats[name]``, and with ``count``,
    the length of its result added to ``stats[name + " results"]``."""

    def timed(*args: Any, **kwargs: Any) -> Any:
        started = time.perf_counter()
        result = function(*args, **kwargs)
        if count:
            result = list(result)
        stats[name].append(time.perf_counter() - started)
        if count:
            stats[name + " results"].append(float(len(result)))
        return result

    return timed


def overhead() -> float:
    """Seconds one wrapper adds to a call, measured on a call that does nothing."""
    stats: Stats = defaultdict(list)

    def bare() -> None:
        return None

    nothing = wrap(stats, "x", bare)
    started = time.perf_counter()
    for _ in range(100_000):
        nothing()
    wrapped = (time.perf_counter() - started) / 100_000
    started = time.perf_counter()
    for _ in range(100_000):
        bare()
    return wrapped - (time.perf_counter() - started) / 100_000


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    return ordered[min(len(ordered) - 1, max(0, round(p * len(ordered)) - 1))]


def dist_row(label: str, values: list[float], docs: int, scale: float = 1.0) -> str:
    if not values:
        return f"| {label} | 0 | - | - | - | - | - | - |"
    v = [x * scale for x in values]
    return (
        f"| {label} | {len(v)} | {statistics.median(v):.3g} | {percentile(v, 0.9):.3g} "
        f"| {percentile(v, 0.99):.3g} | {max(v):.3g} | {statistics.fmean(v):.3g} "
        f"| {sum(v) / docs:.4g} |"
    )


def main() -> None:  # noqa: PLR0915 - one report, step by step
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--quickumls-index", type=Path, required=True)
    parser.add_argument("--docs", type=int, default=50)
    parser.add_argument("--threshold", type=float, default=0.7)
    parser.add_argument("--budget", type=float, default=900, help="seconds of matching")
    args = parser.parse_args()

    import spacy  # noqa: PLC0415
    from quickumls import QuickUMLS, core  # noqa: PLC0415

    texts = documents(args.docs, 0)["abstract"]
    nlp = spacy.load("en_core_web_sm")
    parsed = list(nlp.pipe(texts))
    cost = overhead()
    print(
        f"Each timer adds about {cost * 1e6:.2f} µs per call; the rows below include it, and "
        "'other Python' excludes it.\n"
    )
    original_similarity = core.toolbox.get_similarity
    threshold = args.threshold
    options = OPTIONS | {"similarity_name": "jaccard", "threshold": threshold}
    matcher = QuickUMLS(
        str(args.quickumls_index), spacy_component=True, accepted_semtypes=None, **options
    )
    # One untimed pass over every document first, so the timed pass reads the index from the
    # file cache, as the Rust profile loop does.
    for doc in parsed:
        matcher._match(doc, best_match=True, ignore_syntax=False)
    stats: Stats = defaultdict(list)
    matcher.ss_db.get = wrap(stats, "ss_db.get", matcher.ss_db.get, count=True)
    matcher.cuisem_db.get = wrap(stats, "cuisem_db.get", matcher.cuisem_db.get, count=True)
    matcher._make_ngrams = wrap(stats, "_make_ngrams", matcher._make_ngrams, count=True)
    matcher._get_all_matches = wrap(stats, "_get_all_matches", matcher._get_all_matches)
    matcher._select_terms = wrap(stats, "_select_terms", matcher._select_terms)
    core.toolbox.get_similarity = wrap(stats, "get_similarity", original_similarity)
    doc_times: list[float] = []
    groups = 0
    started = time.perf_counter()
    try:
        for doc in parsed:
            if time.perf_counter() - started > args.budget:
                break
            t = time.perf_counter()
            groups += len(matcher._match(doc, best_match=True, ignore_syntax=False))
            doc_times.append(time.perf_counter() - t)
    finally:
        core.toolbox.get_similarity = original_similarity
    n = len(doc_times)
    total = sum(doc_times)
    calls = sum(len(v) for k, v in stats.items() if not k.endswith(" results"))
    inner = sum(sum(stats[k]) for k in ("ss_db.get", "cuisem_db.get", "get_similarity"))
    inner_calls = sum(len(stats[k]) for k in ("ss_db.get", "cuisem_db.get", "get_similarity"))
    other = sum(stats["_get_all_matches"]) - inner - inner_calls * cost
    outside = total - sum(
        sum(stats[k]) for k in ("_make_ngrams", "_get_all_matches", "_select_terms")
    )
    print(f"### QuickUMLS, Jaccard {threshold} ({len(parsed)} first MedMentions abstracts)\n")
    stopped = f" (stopped at the {args.budget:.0f} s limit)" if n < len(parsed) else ""
    print(
        f"{n} documents{stopped}, {total * 1e3 / max(n, 1):.1f} ms per document with timers "
        f"({calls / max(n, 1):.0f} timed calls per document), {groups / max(n, 1):.1f} "
        "groups per document.\n"
    )
    print("| step | share of `_match` | ms per document |\n|---|---:|---:|")
    rows = [
        ("span generation (`_make_ngrams`)", sum(stats["_make_ngrams"])),
        ("SimString search (`ss_db.get`)", sum(stats["ss_db.get"])),
        ("concept lookup (`cuisem_db.get`)", sum(stats["cuisem_db.get"])),
        ("rescoring (`get_similarity`)", sum(stats["get_similarity"])),
        ("other Python in `_get_all_matches`", other),
        ("timer cost inside `_get_all_matches`", inner_calls * cost),
        ("selection (`_select_terms`)", sum(stats["_select_terms"])),
        ("rest of `_match`", outside),
    ]
    for label, seconds in rows:
        print(f"| {label} | {100 * seconds / total:.1f}% | {seconds * 1e3 / max(n, 1):.2f} |")
    print("\nPer call (count, then median, p90, p99, max and mean, then the total per document):\n")
    print("| quantity | calls | median | p90 | p99 | max | mean | per document |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    print(dist_row("SimString search (µs)", stats["ss_db.get"], n, 1e6))
    print(dist_row("candidates per search", stats["ss_db.get results"], n))
    print(dist_row("concept rows per candidate", stats["cuisem_db.get results"], n))
    print(dist_row("concept lookup (µs)", stats["cuisem_db.get"], n, 1e6))
    print(dist_row("rescoring (µs)", stats["get_similarity"], n, 1e6))
    print()
    sys.stdout.flush()
    progress(f"jaccard {threshold}: {n} docs, {total:.0f} s")


if __name__ == "__main__":
    main()
