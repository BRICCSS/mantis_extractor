"""Time QuickUMLS and Speed Metal Oxide on the same vocabulary, text and options (R5.1).

Run the QuickUMLS half first, in the M3 environment (tools/compare/environment.yml), then the
Speed Metal Oxide half in the project's uv environment. Both read the same RRF files (written by
``retrieval-eval rrf``) and the first MedMentions documents, and use the same options: Jaccard
0.7, window 5, minimum length 3, score overlap criteria, best match, syntax rules, QuickUMLS's
stopword list (saved by the first half) and a lowercase index. Only aggregate numbers are printed.

    conda activate smo-compare
    python tools/retrieval-eval/quickumls_timing.py quickumls --rrf <dir> --work <dir>
    uv run python tools/retrieval-eval/quickumls_timing.py smo --rrf <dir> --work <dir>
"""

import argparse
import ctypes
import json
import statistics
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "tools/medmentions/data/full/data/corpus_pubtator.txt"
OPTIONS: dict[str, Any] = {
    "threshold": 0.7,
    "similarity_name": "jaccard",
    "window": 5,
    "min_match_length": 3,
    "overlapping_criteria": "score",
    "keep_uppercase": False,
}


def memory_mib() -> tuple[float, float]:
    """Resident and private memory of this process, in MiB (Windows), or peak RSS elsewhere."""
    if sys.platform == "win32":

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_uint32),
                ("page_fault_count", ctypes.c_uint32),
                ("peak_working_set_size", ctypes.c_size_t),
                ("working_set_size", ctypes.c_size_t),
                ("quota_peak_paged_pool_usage", ctypes.c_size_t),
                ("quota_paged_pool_usage", ctypes.c_size_t),
                ("quota_peak_non_paged_pool_usage", ctypes.c_size_t),
                ("quota_non_paged_pool_usage", ctypes.c_size_t),
                ("pagefile_usage", ctypes.c_size_t),
                ("peak_pagefile_usage", ctypes.c_size_t),
                ("private_usage", ctypes.c_size_t),
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        process = kernel32.GetCurrentProcess()
        kernel32.K32GetProcessMemoryInfo(
            ctypes.c_void_p(process), ctypes.byref(counters), counters.cb
        )
        return counters.working_set_size / 2**20, counters.private_usage / 2**20
    import resource  # noqa: PLC0415 - not available on Windows

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    return peak, float("nan")


def documents(count: int, long: int) -> dict[str, list[str]]:
    """The first MedMentions abstracts, and long documents of 15 abstracts each after them."""
    sys.path.insert(0, str(ROOT / "tools/medmentions"))
    from pubtator import read  # noqa: PLC0415

    texts = [doc.text for doc in read(CORPUS)]
    return {
        "abstract": texts[:count],
        "long": ["\n\n".join(texts[count + 15 * i : count + 15 * (i + 1)]) for i in range(long)],
    }


def timed(run: Callable[[Any], Sequence[object]], items: Sequence[Any]) -> tuple[list[float], int]:
    """Milliseconds per item, and the number of match groups."""
    times: list[float] = []
    groups = 0
    for item in items:
        started = time.perf_counter()
        groups += len(run(item))
        times.append((time.perf_counter() - started) * 1e3)
    return times, groups


def row(engine: str, length: str, times: list[float], groups: int, extra: str = "") -> str:
    ordered = sorted(times)
    p99 = ordered[min(len(ordered) - 1, max(0, round(0.99 * len(ordered)) - 1))]
    rate = len(times) / (sum(times) / 1e3)
    return (
        f"| {engine} | {length} | {len(times)} | {statistics.median(times):.1f} | {p99:.1f} "
        f"| {rate:.2f} | {groups / len(times):.1f} |{extra}"
    )


def directory_mib(path: Path) -> float:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 2**20


def run_quickumls(rrf: Path, work: Path, docs: dict[str, list[str]]) -> None:
    import spacy  # noqa: PLC0415
    from quickumls import QuickUMLS  # noqa: PLC0415

    index = work / "quickumls-index"
    if not (work / "quickumls-install.json").exists():
        # The installer asks before creating a missing folder, so create it first.
        index.mkdir(parents=True, exist_ok=True)
        started = time.perf_counter()
        subprocess.run(
            [sys.executable, "-m", "quickumls.install", "--lowercase", str(rrf), str(index)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        (work / "quickumls-install.json").write_text(
            json.dumps({"seconds": time.perf_counter() - started})
        )
    install = json.loads((work / "quickumls-install.json").read_text())["seconds"]
    before = memory_mib()
    started = time.perf_counter()
    matcher = QuickUMLS(str(index), spacy_component=True, accepted_semtypes=None, **OPTIONS)
    load = time.perf_counter() - started
    after_load = memory_mib()
    (work / "stopwords.json").write_text(json.dumps(sorted(matcher._stopwords)))
    nlp = spacy.load("en_core_web_sm")
    print(
        f"QuickUMLS: install {install:.1f} s, index {directory_mib(index):.0f} MiB on disk, "
        f"load {load:.2f} s, resident +{after_load[0] - before[0]:.0f} MiB, "
        f"private +{after_load[1] - before[1]:.0f} MiB"
    )
    print(
        "| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |"
    )
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for length, texts in docs.items():
        started = time.perf_counter()
        parsed = list(nlp.pipe(texts))
        spacy_ms = (time.perf_counter() - started) * 1e3 / len(texts)

        def match(doc: Any) -> Sequence[object]:
            return matcher._match(doc, best_match=True, ignore_syntax=False)

        timed(match, parsed[:2])  # warm up
        times, groups = timed(match, parsed)
        print(row("QuickUMLS _match", length, times, groups, f" {spacy_ms:.1f} |"))
    resident, private = memory_mib()
    print(f"QuickUMLS after matching: resident {resident:.0f} MiB, private {private:.0f} MiB")


def run_smo(rrf: Path, work: Path, docs: dict[str, list[str]]) -> None:
    from speed_metal_oxide import Matcher, build_index  # noqa: PLC0415

    stopwords = json.loads((work / "stopwords.json").read_text())
    pointer = work / "smo" / "index.smo"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    build_index(rrf / "MRCONSO.RRF", rrf / "MRSTY.RRF", pointer, lowercase=True)
    build = time.perf_counter() - started
    before = memory_mib()
    started = time.perf_counter()
    matcher = Matcher.open(pointer)
    load = time.perf_counter() - started
    after_load = memory_mib()
    print(
        f"Speed Metal Oxide: build {build:.1f} s, index {directory_mib(pointer.parent):.0f} MiB "
        f"on disk, open {load * 1e3:.1f} ms, resident +{after_load[0] - before[0]:.0f} MiB, "
        f"private +{after_load[1] - before[1]:.0f} MiB"
    )
    print("| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for length, texts in docs.items():

        def match(text: str) -> Sequence[object]:
            return matcher.match(text, stopwords=stopwords, **OPTIONS)

        timed(match, texts[:2])  # warm up
        times, groups = timed(match, texts)
        print(row("Speed Metal Oxide match", length, times, groups))
    resident, private = memory_mib()
    print(
        f"Speed Metal Oxide after matching: resident {resident:.0f} MiB, private {private:.0f} MiB"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=["quickumls", "smo"])
    parser.add_argument("--rrf", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--docs", type=int, default=50)
    parser.add_argument("--long", type=int, default=4)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    docs = documents(args.docs, args.long)
    if args.engine == "quickumls":
        run_quickumls(args.rrf, args.work, docs)
    else:
        run_smo(args.rrf, args.work, docs)


if __name__ == "__main__":
    main()
