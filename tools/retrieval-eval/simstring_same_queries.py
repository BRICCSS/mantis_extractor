"""M8b step 3: SimString and CPMerge on exactly the same queries.

``retrieval-eval candidates --dump <dir>`` writes the matcher's normalized queries (one per span,
in order) to ``<dir>/queries.txt`` and, per threshold, CPMerge's time and candidate count for
each to ``<dir>/cpmerge-<threshold>.tsv``. This script sends the same queries to QuickUMLS's
SimString database (pysimstring, as QuickUMLS calls it) and compares, per query, the time and
the number of candidates. Run it in the M3 environment (tools/compare/environment.yml):

    python tools/retrieval-eval/simstring_same_queries.py --dump target/m8b/dump \
        --quickumls-index target/m10a/quickumls-index --thresholds 0.7,0.8,0.9,1.0

Each threshold first runs every query once untimed, so both engines read from the file cache.
The dump holds input text, so it stays under target/; only aggregate numbers are printed.
"""

import argparse
import statistics
import sys
import time
from pathlib import Path


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(p * len(ordered)) - 1))]


def cells(values: list[float]) -> str:
    return (
        f"{statistics.median(values):.1f} | {percentile(values, 0.9):.1f} "
        f"| {percentile(values, 0.99):.0f} | {max(values):.0f} | {statistics.fmean(values):.1f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--quickumls-index", type=Path, required=True)
    parser.add_argument("--thresholds", default="0.7,0.8,0.9,1.0")
    parser.add_argument("--docs", type=int, default=50, help="documents the dump came from")
    args = parser.parse_args()

    from pysimstring import simstring  # noqa: PLC0415

    queries = (args.dump / "queries.txt").read_text(encoding="utf-8").split("\n")[:-1]
    database = args.quickumls_index / "umls-simstring.db" / "umls-terms.simstring"
    print(f"## SimString and CPMerge on the same {len(queries)} queries\n")
    print(
        "Per query, in µs: median, p90, p99, maximum and mean. CPMerge times come from "
        "`retrieval-eval candidates` (in-memory index of the same vocabulary).\n"
    )
    print(
        "| threshold | engine | median | p90 | p99 | max | mean | ms per document "
        "| candidates per query |"
    )
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    notes: list[str] = []
    for threshold in [float(t) for t in args.thresholds.split(",")]:
        rows = (args.dump / f"cpmerge-{threshold:g}.tsv").read_text().split("\n")[:-1]
        cp_times = [float(r.split("\t")[0]) for r in rows]
        cp_counts = [int(r.split("\t")[1]) for r in rows]
        reader = simstring.reader(str(database))
        reader.measure = simstring.jaccard
        reader.threshold = threshold
        for query in queries:
            reader.retrieve(query)
        ss_times: list[float] = []
        ss_counts: list[int] = []
        for query in queries:
            started = time.perf_counter()
            found = reader.retrieve(query)
            ss_times.append((time.perf_counter() - started) * 1e6)
            ss_counts.append(len(found))
        del reader
        same = sum(a == b for a, b in zip(ss_counts, cp_counts, strict=True))
        for engine, times, counts in (
            ("SimString", ss_times, ss_counts),
            ("CPMerge", cp_times, cp_counts),
        ):
            print(
                f"| {threshold:g} | {engine} | {cells(times)} | {sum(times) / 1e3 / args.docs:.1f} "
                f"| {statistics.fmean(counts):.3f} |"
            )
        ratio = sum(ss_times) / sum(cp_times)
        notes.append(
            f"- Jaccard {threshold:g}: the candidate count is the same for {same} of "
            f"{len(queries)} queries; SimString's total time is {ratio:.2f} times CPMerge's."
        )
        print(f"{threshold:g} done", file=sys.stderr, flush=True)
    print()
    print("\n".join(notes))


if __name__ == "__main__":
    main()
