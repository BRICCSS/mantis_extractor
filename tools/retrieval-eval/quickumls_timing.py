"""Time QuickUMLS and Mantis Extractor on the same vocabulary, text and options (R5.1).

Run the QuickUMLS half first, in the M3 environment (tools/compare/environment.yml), then the
Mantis Extractor half in the project's uv environment. Both read the same RRF files (written by
``retrieval-eval rrf``) and the first MedMentions documents, and use the same options: Jaccard
0.7, window 5, minimum length 3, score overlap criteria, best match, syntax rules, QuickUMLS's
stopword list (saved by the first half) and a lowercase index. Only aggregate numbers are printed.

    conda activate mantis-compare
    python tools/retrieval-eval/quickumls_timing.py quickumls --rrf <dir> --work <dir>
    uv run python tools/retrieval-eval/quickumls_timing.py mantis --rrf <dir> --work <dir>

With indexes built beforehand (M10a, full UMLS), pass them instead of building, and choose the
option grid and text set:

    python tools/retrieval-eval/quickumls_timing.py quickumls --quickumls-index <dir> \
        --work <dir> --grid m10a --titles 200 --docs 200 --long 10
    uv run python tools/retrieval-eval/quickumls_timing.py mantis --mantis-index <pointer> \
        --work <dir> --grid m10a --titles 200 --docs 200 --long 10

The QuickUMLS half saves QuickUMLS's stopword list in --work for the second half. With
--budget, each (option set, length) cell stops after the document that passes that many seconds
and reports the documents it finished; progress goes to stderr as each cell ends.
"""

import _thread
import argparse
import ctypes
import json
import statistics
import subprocess
import sys
import threading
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
# M8 timed one option set; M10a times Jaccard at four thresholds and the other measures at 0.7;
# M10b times M8's option set and the other measures at 0.9.
GRIDS: dict[str, list[tuple[str, float]]] = {
    "m8": [("jaccard", 0.7)],
    "m8-0.9": [("jaccard", 0.9)],
    "m10a": [
        ("jaccard", 0.7),
        ("jaccard", 0.8),
        ("jaccard", 0.9),
        ("jaccard", 1.0),
        ("cosine", 0.7),
        ("dice", 0.7),
        ("overlap", 0.7),
    ],
    # M10b: the measures M10a timed only at 0.7, again at the new default 0.9.
    "m10b": [("cosine", 0.9), ("dice", 0.9), ("overlap", 0.9)],
}


def option_sets(grid: str) -> list[dict[str, Any]]:
    return [OPTIONS | {"similarity_name": m, "threshold": t} for m, t in GRIDS[grid]]


def option_label(options: dict[str, Any]) -> str:
    return f"{options['similarity_name']} {options['threshold']}"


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


def documents(count: int, long: int, titles: int = 0) -> dict[str, list[str]]:
    """The first MedMentions titles (if asked), the first abstracts (title and abstract, as
    MedMentions defines a document), and long documents of 15 abstracts each after them."""
    sys.path.insert(0, str(ROOT / "tools/medmentions"))
    from pubtator import read  # noqa: PLC0415

    corpus = read(CORPUS)
    texts = [doc.text for doc in corpus]
    result = {"title": [doc.title for doc in corpus[:titles]]} if titles else {}
    return result | {
        "abstract": texts[:count],
        "long": ["\n\n".join(texts[count + 15 * i : count + 15 * (i + 1)]) for i in range(long)],
    }


def measured(work: Path, name: str) -> dict[str, Any] | None:
    """A result written by measure_command.py, if there is one."""
    path = work / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def timed(
    run: Callable[[Any], Sequence[object]], items: Sequence[Any], budget: float = 0
) -> tuple[list[float], int]:
    """Milliseconds per item, and the number of match groups. With a budget in seconds, stop
    when it runs out: an item still running then is interrupted and not counted."""
    times: list[float] = []
    groups = 0
    timer = threading.Timer(budget, _thread.interrupt_main) if budget else None
    if timer is not None:
        timer.start()
    try:
        for item in items:
            started = time.perf_counter()
            found = len(run(item))
            times.append((time.perf_counter() - started) * 1e3)
            groups += found
    except KeyboardInterrupt:
        if timer is None or timer.is_alive():
            raise
    finally:
        if timer is not None:
            timer.cancel()
    return times, groups


def progress(message: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {message}", file=sys.stderr, flush=True)


def row(engine: str, length: str, times: list[float], groups: int, extra: str = "") -> str:
    if not times:
        return f"| {engine} | {length} | 0 | - | - | - | - |{extra}"
    ordered = sorted(times)
    p99 = ordered[min(len(ordered) - 1, max(0, round(0.99 * len(ordered)) - 1))]
    rate = len(times) / (sum(times) / 1e3)
    return (
        f"| {engine} | {length} | {len(times)} | {statistics.median(times):.1f} | {p99:.1f} "
        f"| {rate:.2f} | {groups / len(times):.1f} |{extra}"
    )


def directory_mib(path: Path) -> float:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 2**20


def run_quickumls(  # noqa: PLR0913, PLR0917 - one entry point for both kinds of run
    rrf: Path | None,
    work: Path,
    docs: dict[str, list[str]],
    grid: str = "m8",
    prebuilt: Path | None = None,
    budget: float = 0,
) -> None:
    import spacy  # noqa: PLC0415
    from quickumls import QuickUMLS  # noqa: PLC0415

    if prebuilt is not None:
        run_quickumls_prebuilt(prebuilt, work, docs, grid, budget)
        return
    if rrf is None:
        raise SystemExit("give --rrf, or --quickumls-index for an index built beforehand")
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


def run_quickumls_prebuilt(
    index: Path, work: Path, docs: dict[str, list[str]], grid: str, budget: float = 0
) -> None:
    """Time an index built beforehand (M10a) over an option grid."""
    import spacy  # noqa: PLC0415
    from quickumls import QuickUMLS  # noqa: PLC0415

    install = measured(work, "quickumls-install-measured.json")
    if install is not None:
        print(
            f"QuickUMLS install: {install['seconds']:.0f} s, peak working set "
            f"{install['peak_working_set_mib']} MiB, peak private "
            f"{install['peak_private_mib']} MiB, index {directory_mib(index):.0f} MiB on disk"
        )
    nlp = spacy.load("en_core_web_sm")
    stopped: list[str] = []
    parsed: dict[str, list[Any]] = {}
    spacy_ms: dict[str, float] = {}
    for length, texts in docs.items():
        started = time.perf_counter()
        parsed[length] = list(nlp.pipe(texts))
        spacy_ms[length] = (time.perf_counter() - started) * 1e3 / len(texts)
    for number, options in enumerate(option_sets(grid)):
        before = memory_mib()
        started = time.perf_counter()
        matcher = QuickUMLS(str(index), spacy_component=True, accepted_semtypes=None, **options)
        load = time.perf_counter() - started
        after_load = memory_mib()
        if number == 0:
            (work / "stopwords.json").write_text(json.dumps(sorted(matcher._stopwords)))
            print(
                f"QuickUMLS load: {load:.2f} s, resident +{after_load[0] - before[0]:.0f} MiB, "
                f"private +{after_load[1] - before[1]:.0f} MiB"
            )
        print(f"\nOptions: {option_label(options)}\n")
        print(
            "| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc "
            "| spaCy ms/doc |"
        )
        print("|---|---|---:|---:|---:|---:|---:|---:|")
        for length, length_docs in parsed.items():

            def match(doc: Any) -> Sequence[object]:
                return matcher._match(doc, best_match=True, ignore_syntax=False)  # noqa: B023

            timed(match, length_docs[:2], budget)  # warm up
            times, groups = timed(match, length_docs, budget)
            print(row("QuickUMLS _match", length, times, groups, f" {spacy_ms[length]:.1f} |"))
            label = f"{option_label(options)} {length}"
            if len(times) < len(length_docs):
                stopped.append(f"{label}: {len(times)} of {len(length_docs)}")
            sys.stdout.flush()
            progress(f"{label}: {len(times)} docs, {sum(times) / 1e3:.0f} s")
    if stopped:
        print(f"\nStopped at the {budget:.0f} s limit per cell: " + "; ".join(stopped))
    resident, private = memory_mib()
    print(f"\nQuickUMLS after matching: resident {resident:.0f} MiB, private {private:.0f} MiB")


def run_mantis_prebuilt(
    pointer: Path, work: Path, docs: dict[str, list[str]], grid: str, budget: float = 0
) -> None:
    """Time an index built beforehand (M10a) over an option grid."""
    from mantis_extractor import Matcher  # noqa: PLC0415

    stopwords = json.loads((work / "stopwords.json").read_text())
    build = measured(work, "mantis-build.json")
    if build is not None:
        print(
            f"Mantis Extractor build: {build['seconds']:.0f} s, peak working set "
            f"{build['peak_working_set_mib']} MiB, peak private {build['peak_private_mib']} MiB, "
            f"index {directory_mib(pointer.parent):.0f} MiB on disk"
        )
    before = memory_mib()
    started = time.perf_counter()
    matcher = Matcher.open(pointer)
    load = time.perf_counter() - started
    after_load = memory_mib()
    print(
        f"Mantis Extractor open: {load * 1e3:.1f} ms, resident +{after_load[0] - before[0]:.0f} "
        f"MiB, private +{after_load[1] - before[1]:.0f} MiB"
    )
    stopped: list[str] = []
    for options in option_sets(grid):
        print(f"\nOptions: {option_label(options)}\n")
        print("| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |")
        print("|---|---|---:|---:|---:|---:|---:|")
        for length, texts in docs.items():

            def match(text: str) -> Sequence[object]:
                return matcher.match(text, stopwords=stopwords, **options)  # noqa: B023

            timed(match, texts[:2], budget)  # warm up
            times, groups = timed(match, texts, budget)
            print(row("Mantis Extractor match", length, times, groups))
            label = f"{option_label(options)} {length}"
            if len(times) < len(texts):
                stopped.append(f"{label}: {len(times)} of {len(texts)}")
            sys.stdout.flush()
            progress(f"{label}: {len(times)} docs, {sum(times) / 1e3:.0f} s")
    if stopped:
        print(f"\nStopped at the {budget:.0f} s limit per cell: " + "; ".join(stopped))
    resident, private = memory_mib()
    print(
        f"\nMantis Extractor after matching: resident {resident:.0f} MiB, private {private:.0f} MiB"
    )


def run_mantis(rrf: Path, work: Path, docs: dict[str, list[str]]) -> None:
    from mantis_extractor import Matcher, build_index  # noqa: PLC0415

    stopwords = json.loads((work / "stopwords.json").read_text())
    pointer = work / "mantis" / "index.mantis"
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
        f"Mantis Extractor: build {build:.1f} s, index {directory_mib(pointer.parent):.0f} MiB "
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
        print(row("Mantis Extractor match", length, times, groups))
    resident, private = memory_mib()
    print(
        f"Mantis Extractor after matching: resident {resident:.0f} MiB, private {private:.0f} MiB"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=["quickumls", "mantis"])
    parser.add_argument("--rrf", type=Path, help="RRF folder to build both indexes from")
    parser.add_argument("--quickumls-index", type=Path, help="QuickUMLS index built beforehand")
    parser.add_argument(
        "--mantis-index", type=Path, help="Mantis Extractor pointer built beforehand"
    )
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--docs", type=int, default=50)
    parser.add_argument("--long", type=int, default=4)
    parser.add_argument("--titles", type=int, default=0)
    parser.add_argument("--grid", choices=sorted(GRIDS), default="m8")
    parser.add_argument("--budget", type=float, default=0, help="seconds per option set and length")
    args = parser.parse_args()
    prebuilt = args.quickumls_index if args.engine == "quickumls" else args.mantis_index
    if prebuilt is None:
        # Building from --rrf times one option set: the grid's only one.
        sets = option_sets(args.grid)
        if len(sets) != 1:
            parser.error("with --rrf, --grid must hold one option set (m8 or m8-0.9)")
        OPTIONS.update(sets[0])
        print(f"Options: {option_label(OPTIONS)}\n")
    args.work.mkdir(parents=True, exist_ok=True)
    docs = documents(args.docs, args.long, args.titles)
    if args.engine == "quickumls":
        run_quickumls(args.rrf, args.work, docs, args.grid, args.quickumls_index, args.budget)
    elif args.mantis_index is not None:
        run_mantis_prebuilt(args.mantis_index, args.work, docs, args.grid, args.budget)
    elif args.rrf is not None:
        run_mantis(args.rrf, args.work, docs)
    else:
        parser.error("give --rrf, or --mantis-index for an index built beforehand")


if __name__ == "__main__":
    main()
