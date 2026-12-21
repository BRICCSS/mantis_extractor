"""Time the mantis_extractor spaCy component against medspaCy's QuickUMLS component (M6).

P6 and P7 time each component inside a pipeline, P9 splits this component's time per note,
and memory measures nlp.pipe(..., n_process=2) workers. Vocabularies are synthetic RRF files
from `retrieval-eval rrf`, and texts come from `retrieval-eval texts` (about 500 spaCy tokens
each); see README.md. Both components use the same settings: Jaccard 0.7, window 5, minimum
length 3, score overlap criteria, best match, syntax rules, lowercase indexes, every category,
ents mode, and QuickUMLS's stopwords (this component with spaCy's is_stop off). Each component
runs in its own process (proposal Q21). Only aggregate numbers are printed.

    python tools/compare/time_spacy.py pipeline --base sm --size 10000 --work target/time-m6
    python tools/compare/time_spacy.py pipeline --base rush-context --size 10000 --work ...
    python tools/compare/time_spacy.py split --size 10000 --work target/time-m6
    python tools/compare/time_spacy.py memory --size 10000 --work target/time-m6

memory measures this component only: medspaCy's can't be pickled for n_process workers.

M10a runs the same commands on indexes built beforehand from real UMLS and on MedMentions
abstracts: add --quickumls-index <folder> --mantis-index <pointer> --text medmentions (--size is
then only a label). batches (this component only) times nlp.pipe at one batch size in its own
process and reports that process's peak memory, for the cap on Docs per Rust call.
"""

import argparse
import ctypes
import json
import statistics
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "target/retrieval-eval"
OPTIONS: dict[str, Any] = {
    "threshold": 0.7,
    "similarity_name": "jaccard",
    "window": 5,
    "min_match_length": 3,
    "overlapping_criteria": "score",
    "keep_uppercase": False,
}
WARMUP = 20
COMPONENTS = ("medspacy", "mantis")
MEDMENTIONS = ROOT / "tools/medmentions/data/full/data/corpus_pubtator.txt"
# Set from the command line in each process: indexes built beforehand, and the text source.
PREBUILT: dict[str, str] = {}
TEXT_SOURCE = ["synthetic"]


def quickumls_stopwords() -> list[str]:
    import nltk  # noqa: PLC0415
    from quickumls import constants  # noqa: PLC0415

    words = set(nltk.corpus.stopwords.words("english")) | constants.DOMAIN_SPECIFIC_STOPWORDS
    return sorted(words)


def texts(size: int, count: int) -> list[str]:
    if TEXT_SOURCE[0] == "medmentions":
        sys.path.insert(0, str(ROOT / "tools/medmentions"))
        from pubtator import read  # noqa: PLC0415

        return [doc.text for doc in read(MEDMENTIONS)[:count]]
    lines = (DATA / f"texts-{size}.txt").read_text(encoding="utf-8").splitlines()
    return lines[:count]


def index(kind: str, size: int, work: Path) -> str:
    """Build each engine's lowercase index from the same RRF files once, and reuse it."""
    if kind in PREBUILT:
        return PREBUILT[kind]
    rrf = DATA / f"rrf-{size}"
    if kind == "medspacy":
        folder = work / f"quickumls-{size}"
        if not (folder / "database_backend.flag").exists():
            # quickumls.install asks before creating a missing folder.
            folder.mkdir(parents=True, exist_ok=True)
            command = [sys.executable, "-m", "quickumls.install", "--lowercase", str(rrf)]
            subprocess.run([*command, str(folder)], check=True, stdout=subprocess.DEVNULL)
        return str(folder)
    import mantis_extractor  # noqa: PLC0415

    pointer = work / f"mantis-{size}.mantis"
    if not pointer.exists():
        mantis_extractor.build_index(
            rrf / "MRCONSO.RRF", rrf / "MRSTY.RRF", pointer, lowercase=True
        )
    return str(pointer)


def add_component(nlp: Any, kind: str, size: int, work: Path, result_type: str = "ents") -> Any:
    if kind == "medspacy":
        import quickumls.spacy_component  # noqa: F401, PLC0415 - registers the factory

        config = OPTIONS | {
            "quickumls_fp": index(kind, size, work),
            "accepted_semtypes": None,
            "result_type": result_type,
        }
        return nlp.add_pipe("medspacy_quickumls", config=config)
    config = {
        "sources": {"synthetic": OPTIONS | {"index": index(kind, size, work)}},
        "result_type": result_type,
        "use_spacy_stopwords": False,
        "stopwords": quickumls_stopwords(),
    }
    return nlp.add_pipe("mantis_extractor", config=config)


def base_pipeline(base: str) -> Any:
    import spacy  # noqa: PLC0415

    if base == "sm":
        return spacy.load("en_core_web_sm")
    import medspacy  # noqa: F401, PLC0415 - registers medspacy_pyrush and medspacy_context

    nlp = spacy.blank("en")
    nlp.add_pipe("medspacy_pyrush")
    return nlp


def pipeline_worker(kind: str, base: str, size: int, work: Path, count: int) -> dict[str, Any]:
    """Per-step totals over count documents, after a warm-up pass."""
    nlp = base_pipeline(base)
    add_component(nlp, kind, size, work)
    if base == "rush-context":
        nlp.add_pipe("medspacy_context")
    docs = texts(size, count)
    for text in docs[:WARMUP]:
        nlp(text)
    steps: Counter[str] = Counter()
    tokens = ents = 0
    for text in docs:
        started = time.perf_counter_ns()
        doc = nlp.make_doc(text)
        steps["tokenizer"] += time.perf_counter_ns() - started
        for name, proc in nlp.pipeline:
            started = time.perf_counter_ns()
            doc = proc(doc)
            steps[name] += time.perf_counter_ns() - started
        tokens += len(doc)
        ents += len(doc.ents)
    return {"steps_ns": dict(steps), "docs": len(docs), "tokens": tokens, "ents": ents}


def split_worker(size: int, work: Path, count: int, result_type: str) -> dict[str, Any]:
    """P9: this component's time per note in three parts, from its private methods."""
    import spacy  # noqa: PLC0415

    from mantis_extractor import Extractor  # noqa: PLC0415
    from mantis_extractor import spacy_component as sc  # noqa: PLC0415

    nlp = spacy.blank("en")
    component = add_component(nlp, "mantis", size, work, result_type)
    settings = component._settings
    empty = Extractor([], stopwords=settings.stopwords)

    def call(extractor: Any, doc: Any, array: Any) -> Any:
        return extractor._match_token_array(
            doc.text,
            array,
            sc._POS_IDS,
            sc._NEGATIONS,
            use_is_stop=False,
            best_match=settings.best_match,
            ignore_syntax=settings.ignore_syntax,
        )

    parts: dict[str, list[float]] = {"array": [], "match": [], "write": [], "total": []}
    tokens: list[int] = []
    spans: list[int] = []
    docs = [nlp.make_doc(text) for text in texts(size, count)]
    for i, doc in enumerate([*docs[:WARMUP], *docs]):
        t0 = time.perf_counter_ns()
        array = doc.to_array(sc._COLUMNS)
        t1 = time.perf_counter_ns()
        call(empty, doc, array)  # the buffer read and token decoding, with no source to match
        t2 = time.perf_counter_ns()
        groups = call(component.extractor, doc, array)
        t3 = time.perf_counter_ns()
        component._write(doc, groups)
        t4 = time.perf_counter_ns()
        if i < WARMUP:
            continue
        # The full call reads and decodes the array too: the empty call's time is that part.
        parts["array"].append(((t1 - t0) + (t2 - t1)) / 1e3)
        parts["match"].append(((t3 - t2) - (t2 - t1)) / 1e3)
        parts["write"].append((t4 - t3) / 1e3)
        parts["total"].append(((t1 - t0) + (t3 - t2) + (t4 - t3)) / 1e3)
        tokens.append(len(doc))
        spans.append(
            len(doc.ents) if result_type == "ents" else sum(len(group) for _, _, group in groups)
        )
    return {
        "tokens_median": statistics.median(tokens),
        "spans_median": statistics.median(spans),
        "us": {
            name: {
                "median": statistics.median(values),
                "p10": statistics.quantiles(values, n=10)[0],
                "p90": statistics.quantiles(values, n=10)[-1],
            }
            for name, values in parts.items()
        },
    }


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


def process_memory_mib(pid: int) -> tuple[float, float] | None:
    """Peak working set and private bytes of a process, in MiB (Windows only)."""
    kernel32 = ctypes.WinDLL("kernel32")
    psapi = ctypes.WinDLL("psapi")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    handle = kernel32.OpenProcess(0x0410, False, pid)  # QUERY_INFORMATION | VM_READ
    if not handle:
        return None
    try:
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        if not psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(handle), ctypes.byref(counters), counters.cb
        ):
            return None
        return counters.peak_working_set_size / 2**20, counters.private_usage / 2**20
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def memory_worker(kind: str, size: int, work: Path, count: int) -> dict[str, Any]:
    """Peak memory of each n_process=2 worker while it runs the blank pipeline plus a component."""
    import multiprocessing  # noqa: PLC0415

    import spacy  # noqa: PLC0415

    if sys.platform != "win32":
        raise SystemExit("memory sampling is implemented for Windows only")
    nlp = spacy.blank("en")
    add_component(nlp, kind, size, work)
    peaks: dict[int, tuple[float, float]] = {}
    done = threading.Event()

    def sample() -> None:
        while not done.is_set():
            for child in multiprocessing.active_children():
                if child.pid is None:
                    continue
                found = process_memory_mib(child.pid)
                if found is not None:
                    old = peaks.get(child.pid, (0.0, 0.0))
                    peaks[child.pid] = (max(old[0], found[0]), max(old[1], found[1]))
            time.sleep(0.05)

    sampler = threading.Thread(target=sample)
    sampler.start()
    try:
        found_ents = sum(
            len(d.ents) for d in nlp.pipe(texts(size, count), n_process=2, batch_size=16)
        )
    finally:
        done.set()
        sampler.join()
    return {"workers": sorted(peaks.values()), "ents": found_ents}


def own_peak_mib() -> tuple[float, float]:
    """This process's peak working set and current private bytes, in MiB (Windows)."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    kernel32.K32GetProcessMemoryInfo(
        ctypes.c_void_p(kernel32.GetCurrentProcess()), ctypes.byref(counters), counters.cb
    )
    return counters.peak_working_set_size / 2**20, counters.peak_pagefile_usage / 2**20


def batches_worker(
    size: int, work: Path, count: int, result_type: str, batch_size: int
) -> dict[str, Any]:
    """nlp.pipe over count documents at one batch size: time, and this process's peak memory."""
    import spacy  # noqa: PLC0415

    nlp = spacy.blank("en")
    add_component(nlp, "mantis", size, work, result_type)
    docs = texts(size, count)
    for _ in nlp.pipe(docs[:WARMUP]):
        pass
    before = own_peak_mib()
    started = time.perf_counter()
    spans = 0
    for doc in nlp.pipe(docs, batch_size=batch_size):
        spans += len(doc.ents) if result_type == "ents" else sum(len(g) for g in doc.spans.values())
    seconds = time.perf_counter() - started
    peak = own_peak_mib()
    return {
        "batch_size": batch_size,
        "docs": len(docs),
        "spans": spans,
        "seconds": round(seconds, 2),
        "peak_working_set_mib": round(peak[0]),
        "peak_private_mib": round(peak[1]),
        "peak_private_before_mib": round(before[1]),
    }


def run_worker(argv: list[str]) -> dict[str, Any]:
    output = subprocess.run(
        [sys.executable, __file__, *argv, "--worker"],
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=3600,
    )
    return json.loads(output.stdout.strip().splitlines()[-1])


def worker(args: argparse.Namespace) -> dict[str, Any]:
    """The measurement itself, in a fresh process started by run_worker."""
    if args.command == "batches":
        return batches_worker(args.size, args.work, args.count, args.result_type, args.batch_size)
    if args.command == "pipeline":
        return pipeline_worker(args.kind, args.base, args.size, args.work, args.count)
    if args.command == "split":
        return split_worker(args.size, args.work, args.count, args.result_type)
    return memory_worker(args.kind, args.size, args.work, args.count)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("pipeline", "split", "memory", "batches"))
    parser.add_argument("--base", choices=("sm", "rush-context"), default="sm")
    parser.add_argument("--size", type=int, default=10000)
    parser.add_argument("--work", type=Path, default=ROOT / "target/time-m6")
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--kind", choices=COMPONENTS, default="mantis")
    parser.add_argument("--result-type", choices=("ents", "group"), default="ents")
    parser.add_argument("--quickumls-index", help="QuickUMLS index folder built beforehand")
    parser.add_argument("--mantis-index", help="mantis_extractor pointer built beforehand")
    parser.add_argument("--text", choices=("synthetic", "medmentions"), default="synthetic")
    parser.add_argument("--batch-sizes", default="1,32,128,1000", help="for batches")
    parser.add_argument("--batch-size", type=int, default=1000, help=argparse.SUPPRESS)
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.7,
        help="Jaccard threshold for both engines (default 0.7, the committed runs; M10b: 0.9)",
    )
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    OPTIONS["threshold"] = args.threshold
    args.work.mkdir(parents=True, exist_ok=True)
    TEXT_SOURCE[0] = args.text
    if args.quickumls_index:
        PREBUILT["medspacy"] = args.quickumls_index
    if args.mantis_index:
        PREBUILT["mantis"] = args.mantis_index
    common = ["--size", str(args.size), "--work", str(args.work), "--count", str(args.count)]
    common += ["--text", args.text, "--threshold", str(args.threshold)]
    common += ["--quickumls-index", args.quickumls_index] if args.quickumls_index else []
    common += ["--mantis-index", args.mantis_index] if args.mantis_index else []
    if args.worker:
        print(json.dumps(worker(args)))
        return
    if args.command == "batches":
        for result_type in ("ents", "group"):
            for batch_size in (int(b) for b in args.batch_sizes.split(",")):
                argv = ["batches", *common, "--result-type", result_type]
                found = run_worker([*argv, "--batch-size", str(batch_size)])
                print(json.dumps({"result_type": result_type} | found))
        return
    if args.command == "split":
        for result_type in ("ents", "group"):
            found = run_worker(["split", *common, "--result-type", result_type])
            print(json.dumps({"result_type": result_type} | found))
        return
    # medspaCy's component can't be pickled (it holds a SWIG SimString object), so
    # nlp.pipe(..., n_process=2) can't start its workers where they are spawned (Windows).
    kinds = ("mantis",) if args.command == "memory" else COMPONENTS
    for kind in kinds:
        argv = [args.command, *common, "--kind", kind, "--base", args.base]
        print(json.dumps({"kind": kind, "base": args.base, "size": args.size} | run_worker(argv)))


if __name__ == "__main__":
    main()
