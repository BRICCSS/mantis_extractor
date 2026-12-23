"""Throughput of concept extraction on MIMIC-IV-Note in a medspaCy pipeline (task X1).

Every UMLS concept in every discharge summary and radiology report, with Mantis Extractor's
spaCy component (or medspaCy's QuickUMLS component, for the comparison) inside
``medspacy.load()`` with PyRuSH, the target matcher and context turned off.

Subcommands, in the order the task runs them (see README.md):

    prepare     count rows, hash the inputs, draw the fixed random samples
    smoke       step 1: the default medspacy.load() pipeline against the reduced one
    probe       step 2: one worker pinned to a P-core, and an estimate of the full run
    scale       step 3: the scaling sample at several worker counts
    pipe-check  step 3: the same sample through nlp.pipe(n_process=N)
    full        step 4: every note, in shards, resumable
    report      step 5: results/manifest.json, summary.md, semtypes.tsv, concepts.tsv.gz

Task X2 adds two more:

    threshold-sample  draw the `threshold` sample, a seeded subset of the probe sample
    threshold         one worker pinned to a P-core over that sample, at any --threshold

Runs at a threshold other than X1's 0.9 carry it in their names (probe-mantis-j0.7); runs on the
threshold sample always do (threshold-mantis-j0.85, threshold-mantis-j0.85-r2 for a repeat).

Nothing here prints or writes note text, matched strings or MIMIC identifiers outside the work
folder (default target/mimic, git-ignored). Errors on a note are counted by exception type only.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import ctypes
import gzip
import hashlib
import itertools
import json
import multiprocessing
import os
import random
import re
import shutil
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "target/mimic"
RESULTS = Path(__file__).resolve().parent / "results"
FILES = ("discharge", "radiology")
SCOPES = (*FILES, "all")
DISABLE = ["medspacy_pyrush", "medspacy_target_matcher", "medspacy_context"]
SETTINGS: dict[str, Any] = {
    "threshold": 0.9,
    "similarity_name": "jaccard",
    "window": 5,
    "min_match_length": 3,
    "overlapping_criteria": "score",
    "keep_uppercase": False,
}
SEED = 20261211
THRESHOLD_SEED = 20261212  # task X2: the threshold sample, a subset of the probe sample
SAMPLES = {
    "smoke": {"discharge": 200, "radiology": 200},
    "probe": {"discharge": 1_000, "radiology": 1_000},
    "scaling": {"discharge": 10_000, "radiology": 20_000},
}
BUCKETS = (250, 1_000, 2_500, 5_000)
MIN_COUNT = 10
SPAN_GROUP = "mantis_sources"  # task X11: the span group of a run with several sources
SOURCE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")  # source names, as the Extractor allows
MAX_BATCH_NOTES = 64
MAX_BATCH_CHARS = 100_000
P_CORE_MASK = 0x4  # logical CPU 2: a performance core on the i9-12900K (CPUs 0-15 are P-cores)
WARMUP_TEXT = (
    "Patient with chest pain and shortness of breath. History of hypertension and type 2 "
    "diabetes mellitus. Chest radiograph shows a small left pleural effusion. Started on "
    "aspirin and metoprolol for atrial fibrillation."
)
PROGRESS_SECONDS = 30.0


# ---------------------------------------------------------------- reading the notes


def read_notes(path: Path) -> Iterator[tuple[int, str]]:
    """(data row position, text) for every row of a MIMIC-IV-Note CSV file."""
    csv.field_size_limit(2**31 - 1)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        if "text" not in header:
            raise ValueError(f"{path.name}: no 'text' column in the header")
        column = header.index("text")
        for row, fields in enumerate(reader):
            if len(fields) != len(header):
                raise ValueError(
                    f"{path.name}: data row {row} has {len(fields)} fields, not {len(header)}"
                )
            yield row, fields[column]


def mimic_dir(value: str | None) -> Path:
    folder = value or os.environ.get("MANTIS_EXTRACTOR_MIMIC_DIR")
    if not folder:
        raise SystemExit(
            "give --mimic-dir or set MANTIS_EXTRACTOR_MIMIC_DIR (the MIMIC-IV-Note note/ folder)"
        )
    return Path(folder)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 22):
            digest.update(chunk)
    return digest.hexdigest()


def draw(rows: int, count: int, name: str, file: str) -> list[int]:
    """Sorted sample of data row positions, fixed by the seed, the sample name and the file."""
    chooser = random.Random(f"{SEED}-{name}-{file}")
    return sorted(chooser.sample(range(rows), min(count, rows)))


def write_json(path: Path, value: Any, *, compress: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, indent=None if compress else 1, sort_keys=True)
    temporary = path.with_name(path.name + ".tmp")
    if compress:
        with gzip.open(temporary, "wt", encoding="utf-8") as handle:
            handle.write(text)
    else:
        temporary.write_text(text + "\n", encoding="utf-8")
    temporary.replace(path)


def read_json(path: Path) -> Any:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    return json.loads(path.read_text(encoding="utf-8"))


def prepare(folder: Path, work: Path, samples: dict[str, dict[str, int]]) -> dict[str, Any]:
    """Count, hash and sample both files. Samples (with text) stay in the work folder."""
    inputs: dict[str, Any] = {}
    for file in FILES:
        path = folder / f"{file}.csv"
        started = time.perf_counter()
        rows = sum(1 for _ in read_notes(path))
        counted = time.perf_counter() - started
        wanted = {name: set(draw(rows, sizes[file], name, file)) for name, sizes in samples.items()}
        picked: dict[str, list[tuple[int, str]]] = {name: [] for name in samples}
        for row, text in read_notes(path):
            for name, rows_wanted in wanted.items():
                if row in rows_wanted:
                    picked[name].append((row, text))
        for name, notes in picked.items():
            write_json(work / "samples" / f"{name}-{file}.json.gz", notes, compress=True)
        inputs[file] = {
            "bytes": path.stat().st_size,
            "rows": rows,
            "sha256": sha256_file(path),
            "parse_seconds": round(counted, 1),
        }
        print(f"{file}: {rows:,} rows, parsed in {counted:.0f} s", file=sys.stderr)
    inputs["samples"] = {"seed": SEED, "sizes": samples}
    write_json(work / "inputs.json", inputs)
    return inputs


def sample_notes(work: Path, name: str, file: str) -> list[tuple[int, str]]:
    return [(row, text) for row, text in read_json(work / "samples" / f"{name}-{file}.json.gz")]


def draw_threshold_sample(work: Path, sizes: dict[str, int]) -> dict[str, Any]:
    """Task X2: a seeded subset of the probe sample, from the saved probe files only.

    The full CSV files aren't read again. The subset keeps the probe's order (by row position).
    Writes samples/threshold-<file>.json.gz and samples/threshold.json (seed and sizes).
    """
    drawn: dict[str, Any] = {"seed": THRESHOLD_SEED, "from": "probe", "sizes": {}}
    for file in FILES:
        notes = sample_notes(work, "probe", file)
        if sizes[file] > len(notes):
            raise SystemExit(f"{file}: {sizes[file]} notes asked for, the probe has {len(notes)}")
        chooser = random.Random(f"{THRESHOLD_SEED}-threshold-{file}")
        chosen = sorted(chooser.sample(range(len(notes)), sizes[file]))
        write_json(
            work / "samples" / f"threshold-{file}.json.gz",
            [notes[i] for i in chosen],
            compress=True,
        )
        drawn["sizes"][file] = sizes[file]
    write_json(work / "samples" / "threshold.json", drawn)
    return drawn


# ---------------------------------------------------------------- the pipeline


def quickumls_stopwords() -> list[str]:
    """The stopwords medspaCy's QuickUMLS component uses (as tools/compare/time_spacy.py)."""
    import nltk  # noqa: PLC0415
    from quickumls import constants  # noqa: PLC0415

    words = set(nltk.corpus.stopwords.words("english")) | constants.DOMAIN_SPECIFIC_STOPWORDS
    return sorted(words)


def build_pipeline(config: dict[str, Any], *, full_medspacy: bool = False) -> Any:
    """The pipeline for one engine. full_medspacy keeps medspacy.load()'s defaults (step 1)."""
    if config["base"] == "medspacy":
        from loguru import logger  # noqa: PLC0415 - PyRuSH logs every token at DEBUG

        logger.remove()
        import medspacy  # noqa: PLC0415

        nlp = medspacy.load() if full_medspacy else medspacy.load(medspacy_disable=DISABLE)
    else:
        import spacy  # noqa: PLC0415

        nlp = spacy.blank("en")
    settings = SETTINGS | {"threshold": config["threshold"]}
    if config["engine"] == "quickumls":
        import quickumls.spacy_component  # noqa: F401, PLC0415 - registers the factory

        nlp.add_pipe(
            "medspacy_quickumls",
            config=settings
            | {"quickumls_fp": config["index"], "accepted_semtypes": None, "result_type": "ents"},
        )
    else:
        # compat: QuickUMLS's span and entry-order rules (D12 items 2 and 5), as
        # tools/accuracy/run.py --compat; without it, the defaults (both on).
        compat = bool(config.get("compat"))
        ranking = {"rank_by_similarity": False} if compat else {}
        several = config.get("sources")
        if several:
            # Task X11: several indexes in one pass. Span groups with no cross-source mode,
            # so each source resolves overlaps only within itself and counts as if alone;
            # "ents" would keep only the first source's span where two sources match it.
            sources = {name: settings | {"index": path} | ranking for name, path in several.items()}
            output = {"result_type": "group", "span_group_name": SPAN_GROUP, "cross_source": None}
        else:
            sources = {"umls": settings | {"index": config["index"]} | ranking}
            output = {"result_type": "ents"}
        nlp.add_pipe(
            "mantis_extractor",
            config={
                "sources": sources,
                **output,
                "use_spacy_stopwords": False,
                "stopwords": config["stopwords"],
                **({"stop_at_invalid_middle": False} if compat else {}),
                # Task X11: every window is a candidate, so a value that is one number token
                # (a GS1 ID) or holds a slash can match; reference §5a's rules are off.
                **({"ignore_syntax": True} if config.get("ignore_syntax") else {}),
            },
        )
    return nlp


def entities(doc: Any) -> list[tuple[int, int, str, tuple[str, ...]]]:
    """(start, end, label, categories) of a document's matches.

    One source: doc.ents, labelled by concept ID. Several sources (task X11): the span group,
    one span per source and offsets (the group's first entry, as "ents" would take),
    labelled source:concept_id so the counts keep the sources apart.
    """
    if SPAN_GROUP not in doc.spans:
        return [(e.start_char, e.end_char, e.label_, categories(e)) for e in doc.ents]
    seen: set[tuple[str, int, int]] = set()
    found: list[tuple[int, int, str, tuple[str, ...]]] = []
    for span in doc.spans[SPAN_GROUP]:
        key = (span.id_, span.start_char, span.end_char)
        if key in seen:
            continue
        seen.add(key)
        found.append(
            (span.start_char, span.end_char, f"{span.id_}:{span.label_}", categories(span))
        )
    return found


def categories(span: Any) -> tuple[str, ...]:
    from spacy.tokens import Span  # noqa: PLC0415

    for name in ("categories", "semtypes"):
        if Span.has_extension(name):
            value = getattr(span._, name)
            if value:
                return tuple(sorted(value))
    return ()


def note_digest(entities: Iterable[tuple[int, int, str]]) -> str:
    """Hash of a note's sorted (start, end, CUI) list."""
    text = "\n".join(f"{start}\t{end}\t{cui}" for start, end, cui in sorted(entities))
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def run_digest(digests: Iterable[str]) -> str:
    """Hash of per-note digests in order."""
    total = hashlib.sha256()
    for digest in digests:
        total.update(digest.encode() + b"\n")
    return total.hexdigest()


# ---------------------------------------------------------------- Windows process counters


class _Counters(ctypes.Structure):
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


def process_memory(pid: int | None = None) -> dict[str, float] | None:
    """Working set and private bytes (current and peak), in MiB, of a process (Windows only)."""
    if sys.platform != "win32":
        return None
    kernel32 = ctypes.WinDLL("kernel32")
    psapi = ctypes.WinDLL("psapi")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    own = pid is None
    handle = kernel32.GetCurrentProcess() if own else kernel32.OpenProcess(0x0410, False, pid)
    if not handle:
        return None
    try:
        counters = _Counters()
        counters.cb = ctypes.sizeof(_Counters)
        if not psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(handle), ctypes.byref(counters), counters.cb
        ):
            return None
        mib = 2**20
        return {
            "working_set": counters.working_set_size / mib,
            "peak_working_set": counters.peak_working_set_size / mib,
            "private": counters.private_usage / mib,
            "peak_private": counters.peak_pagefile_usage / mib,
        }
    finally:
        if not own:
            kernel32.CloseHandle(ctypes.c_void_p(handle))


def pin_to(mask: int) -> None:
    if sys.platform == "win32":
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetProcessAffinityMask(ctypes.c_void_p(kernel32.GetCurrentProcess()), mask)


# ---------------------------------------------------------------- the worker

_STATE: dict[str, Any] = {}


def init_worker(config: dict[str, Any], copies: Any = None) -> None:
    """Build this worker's pipeline. With copies (a queue of index folders), take one of them.

    QuickUMLS needs a copy per worker: pysimstring silently returns no candidates when another
    process has the same database files open, so workers sharing one install lose most matches.
    """
    started = time.perf_counter()
    if config.get("affinity"):
        pin_to(config["affinity"])
    if copies is not None:
        config = config | {"index": copies.get_nowait()}
    nlp = build_pipeline(config)
    built = time.perf_counter()
    for _ in range(3):
        nlp(WARMUP_TEXT)
    _STATE.update(
        nlp=nlp,
        several=bool(config.get("sources")),
        build_seconds=built - started,
        init_seconds=time.perf_counter() - started,
    )


def process_batch(task: tuple[str, int, list[tuple[int, int, str]]]) -> dict[str, Any]:
    """Match a batch of (position, row, text); return only counts, timings and digests."""
    file, shard, batch = task
    nlp = _STATE["nlp"]
    out: dict[str, Any] = {
        "file": file,
        "shard": shard,
        "pos": [],
        "rows": [],
        "tokens": [],
        "chars": [],
        "tok_ns": [],
        "comp_ns": [],
        "mentions": [],
        "distinct": [],
        "digests": [],
        "errors": Counter(),
        "cui_mentions": Counter(),
        "cui_notes": Counter(),
        "sty_mentions": Counter(),
        "sty_notes": Counter(),
        "sty_hist": Counter(),
        "cui_sty": {},
        "collect_ns": 0,
    }
    if _STATE.get("several"):
        # Task X11: each note's distinct source:concept keys, so the report can count notes
        # per source and filter matches afterwards. In target/ only, as the digests are.
        out["labels"] = []
    for pos, row, text in batch:
        try:
            started = time.perf_counter_ns()
            doc = nlp.make_doc(text)
            tokenized = time.perf_counter_ns()
            for _, proc in nlp.pipeline:
                doc = proc(doc)
            matched = time.perf_counter_ns()
            matched_entities = entities(doc)
        except Exception as error:
            out["errors"][type(error).__name__] += 1
            continue
        cuis = Counter(cui for _, _, cui, _ in matched_entities)
        types: Counter[str] = Counter()
        for _, _, cui, found in matched_entities:
            out["cui_sty"].setdefault(cui, list(found))
            types.update(found)
        out["cui_mentions"].update(cuis)
        out["cui_notes"].update(cuis.keys())
        out["sty_mentions"].update(types)
        out["sty_notes"].update(types.keys())
        out["sty_hist"].update(f"{sty}\t{count}" for sty, count in types.items())
        out["pos"].append(pos)
        out["rows"].append(row)
        out["tokens"].append(len(doc))
        out["chars"].append(len(text))
        out["tok_ns"].append(tokenized - started)
        out["comp_ns"].append(matched - tokenized)
        out["mentions"].append(len(matched_entities))
        out["distinct"].append(len(cuis))
        out["digests"].append(note_digest((s, e, c) for s, e, c, _ in matched_entities))
        if "labels" in out:
            out["labels"].append(sorted(cuis))
        out["collect_ns"] += time.perf_counter_ns() - matched
    out["pid"] = os.getpid()
    out["cpu_seconds"] = time.process_time()
    out["init_seconds"] = _STATE["init_seconds"]
    out["build_seconds"] = _STATE["build_seconds"]
    out["memory"] = process_memory()
    return out


# ---------------------------------------------------------------- the job runner

COUNTERS = ("errors", "cui_mentions", "cui_notes", "sty_mentions", "sty_notes", "sty_hist")
ARRAYS = ("pos", "rows", "tokens", "chars", "tok_ns", "comp_ns", "mentions", "distinct", "digests")
SEVERAL_ARRAYS = ("labels",)  # task X11: only in the shards of a run with several sources

Source = tuple[str, Callable[[], Iterable[tuple[int, str]]]]


def new_shard(file: str, shard: int) -> dict[str, Any]:
    value: dict[str, Any] = {"file": file, "shard": shard, "collect_ns": 0, "cui_sty": {}}
    value.update({name: [] for name in ARRAYS})
    value.update({name: Counter() for name in COUNTERS})
    return value


def merge_into(shard: dict[str, Any], result: dict[str, Any]) -> None:
    for name in ARRAYS:
        shard[name].extend(result[name])
    for name in SEVERAL_ARRAYS:
        if name in result:
            shard.setdefault(name, []).extend(result[name])
    for name in COUNTERS:
        shard[name].update(result[name])
    for cui, found in result["cui_sty"].items():
        shard["cui_sty"].setdefault(cui, found)
    shard["collect_ns"] += result["collect_ns"]


def shard_path(run: Path, file: str, shard: int) -> Path:
    return run / "shards" / f"{file}-{shard:05d}.json.gz"


def run_job(  # noqa: PLR0912, PLR0913, PLR0915 - one job, measured end to end
    run: Path,
    sources: list[Source],
    config: dict[str, Any],
    *,
    workers: int,
    shard_rows: int,
    total_notes: int,
    time_limit: float,
    estimate: float | None = None,
    resume: bool = False,
) -> dict[str, Any]:
    """Match every note of the sources with a pool of workers; write one file per shard."""
    launched = time.perf_counter()
    launched_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if run.exists() and not resume:
        shutil.rmtree(run)
    (run / "shards").mkdir(parents=True, exist_ok=True)
    done = {
        (p.name.rsplit("-", 1)[0], int(p.name.rsplit("-", 1)[1].split(".")[0]))
        for p in (run / "shards").glob("*.json.gz")
    }
    slots = threading.Semaphore(4 * workers)
    halt = threading.Event()
    reading = {"ns": 0, "notes": 0, "skipped": 0}

    def tasks() -> Iterator[tuple[str, int, list[tuple[int, int, str]]]]:
        for file, notes in sources:
            batch: list[tuple[int, int, str]] = []
            chars = 0
            current = 0
            started = time.perf_counter_ns()
            for pos, (row, text) in enumerate(notes()):
                if halt.is_set():
                    return
                shard = pos // shard_rows
                if (file, shard) in done:
                    reading["skipped"] += 1
                    continue
                if batch and (
                    shard != current or len(batch) >= MAX_BATCH_NOTES or chars >= MAX_BATCH_CHARS
                ):
                    reading["ns"] += time.perf_counter_ns() - started
                    slots.acquire()
                    yield file, current, batch
                    started = time.perf_counter_ns()
                    batch, chars = [], 0
                current = shard
                batch.append((pos, row, text))
                chars += len(text)
                reading["notes"] += 1
            reading["ns"] += time.perf_counter_ns() - started
            if batch:
                slots.acquire()
                yield file, current, batch

    memory: dict[str, Any] = {"per_pid": {}, "max_total_working_set": 0.0, "max_total_private": 0.0}
    finished = threading.Event()
    state = {"notes": 0, "shards": 0, "first": None, "last": None, "overrun": False}
    context = multiprocessing.get_context("spawn")
    copies = None
    if config.get("index_copies"):
        folders = sorted(Path(config["index_copies"]).glob("copy-*"))
        if len(folders) < workers:
            raise SystemExit(f"{workers} workers need {workers} index copies; found {len(folders)}")
        copies = context.Queue()
        for folder in folders[:workers]:
            copies.put(str(folder))
    pool = context.Pool(workers, initializer=init_worker, initargs=(config, copies))

    def sample_memory() -> None:
        while not finished.wait(1.0):
            total_ws = total_private = 0.0
            for process in list(getattr(pool, "_pool", [])):
                if process.pid is None:
                    continue
                found = process_memory(process.pid)
                if found is None:
                    continue
                total_ws += found["working_set"]
                total_private += found["private"]
                old = memory["per_pid"].get(process.pid, {})
                memory["per_pid"][process.pid] = {
                    "peak_working_set": max(
                        old.get("peak_working_set", 0.0), found["peak_working_set"]
                    ),
                    "peak_private": max(old.get("peak_private", 0.0), found["peak_private"]),
                }
            memory["max_total_working_set"] = max(memory["max_total_working_set"], total_ws)
            memory["max_total_private"] = max(memory["max_total_private"], total_private)

    def progress() -> None:
        while not finished.wait(PROGRESS_SECONDS):
            elapsed = time.perf_counter() - launched
            rate = state["notes"] / elapsed if elapsed else 0.0
            left = total_notes - state["notes"] - reading["skipped"]
            eta = left / rate if rate else float("nan")
            print(
                f"[{run.name}] {elapsed / 60:.1f} min: {state['notes']:,} notes, "
                f"{state['shards']} shards written, {rate:.0f} notes/s, "
                f"about {eta / 60:.0f} min left",
                file=sys.stderr,
                flush=True,
            )
            if estimate and elapsed > 1.5 * estimate and not state["overrun"]:
                state["overrun"] = True
                print(
                    f"[{run.name}] OVERRUN: {elapsed / 60:.1f} min, over 1.5x the estimate of "
                    f"{estimate / 60:.1f} min",
                    file=sys.stderr,
                    flush=True,
                )

    threads = [
        threading.Thread(target=sample_memory, daemon=True),
        threading.Thread(target=progress, daemon=True),
    ]
    for thread in threads:
        thread.start()
    workers_seen: dict[int, dict[str, Any]] = {}
    shard: dict[str, Any] | None = None
    stopped = False
    try:
        for result in pool.imap(process_batch, tasks()):
            slots.release()
            now = time.perf_counter()
            state["first"] = state["first"] or now
            state["last"] = now
            key = (result["file"], result["shard"])
            if shard is not None and (shard["file"], shard["shard"]) != key:
                write_json(shard_path(run, shard["file"], shard["shard"]), shard, compress=True)
                state["shards"] += 1
                shard = None
            shard = shard or new_shard(*key)
            merge_into(shard, result)
            state["notes"] += len(result["pos"]) + sum(result["errors"].values())
            workers_seen[result["pid"]] = {
                key: result[key]
                for key in ("cpu_seconds", "init_seconds", "build_seconds", "memory")
            }
            if now - launched > time_limit:
                stopped = True
                print(
                    f"[{run.name}] time limit of {time_limit:.0f} s reached; stopping",
                    file=sys.stderr,
                )
                break
        if shard is not None and not stopped:
            write_json(shard_path(run, shard["file"], shard["shard"]), shard, compress=True)
            state["shards"] += 1
    finally:
        processing_end = time.perf_counter()
        if stopped:
            halt.set()
            slots.release(10**6)
            pool.terminate()
        else:
            pool.close()
        pool.join()
        finished.set()
        for thread in threads:
            thread.join()
    ended = time.perf_counter()
    for pid, seen in workers_seen.items():
        reported = seen["memory"] or {}
        sampled = memory["per_pid"].setdefault(pid, {})
        for name in ("peak_working_set", "peak_private"):
            sampled[name] = max(sampled.get(name, 0.0), reported.get(name, 0.0))
    session = {
        "started_utc": launched_utc,
        "ended_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "workers": workers,
        "complete": not stopped,
        "notes_this_session": state["notes"],
        "notes_skipped_as_done": reading["skipped"],
        "wall_seconds": ended - launched,
        "first_result_seconds": (state["first"] - launched) if state["first"] else None,
        "processing_seconds": (processing_end - launched),
        "finishing_seconds": ended - (state["last"] or processing_end),
        "read_seconds": reading["ns"] / 1e9,
        "worker_cpu_seconds": sum(seen["cpu_seconds"] for seen in workers_seen.values()),
        "worker_init_seconds": sorted(seen["init_seconds"] for seen in workers_seen.values()),
        "worker_build_seconds": sorted(seen["build_seconds"] for seen in workers_seen.values()),
        "memory_mib": {
            "per_worker_peak_working_set": sorted(
                m["peak_working_set"] for m in memory["per_pid"].values()
            ),
            "per_worker_peak_private": sorted(
                m["peak_private"] for m in memory["per_pid"].values()
            ),
            "max_total_working_set_sampled": memory["max_total_working_set"],
            "max_total_private_sampled": memory["max_total_private"],
            "main_process": process_memory(),
        },
        "logical_cpus": os.cpu_count(),
    }
    log = run / "sessions.json"
    sessions = read_json(log) if log.exists() and resume else []
    sessions.append(session)
    write_json(log, sessions)
    write_json(
        run / "config.json",
        {k: v for k, v in config.items() if k != "stopwords"}
        | {"stopword_count": len(config["stopwords"]), "shard_rows": shard_rows},
    )
    if stopped:
        raise SystemExit(f"[{run.name}] stopped at the time limit; rerun with --resume")
    return session


# ---------------------------------------------------------------- summaries


def percentile(sorted_values: list[float], q: float) -> float:
    """Nearest-rank percentile of sorted values (q in 0..100)."""
    if not sorted_values:
        return float("nan")
    rank = max(1, -(-len(sorted_values) * q // 100))
    return sorted_values[min(len(sorted_values), int(rank)) - 1]


def median_from_hist(hist: dict[int, int], total: int) -> float:
    """Median of `total` values, given counts of the nonzero values (the rest are 0).

    The same convention as statistics.median: the mean of the two middle values when total is even.
    """
    if total == 0:
        return float("nan")
    zeros = total - sum(hist.values())
    values = [(0, zeros), *sorted(hist.items())]

    def at(index: int) -> int:
        seen = 0
        for value, count in values:
            seen += count
            if index < seen:
                return value
        raise IndexError(index)

    if total % 2:
        return float(at(total // 2))
    return (at(total // 2 - 1) + at(total // 2)) / 2


def stats(values: list[int]) -> dict[str, float]:
    ordered = sorted(values)
    count = len(ordered)
    if not count:
        return {}
    middle = count // 2
    median = ordered[middle] if count % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return {
        "median": median,
        "mean": sum(ordered) / count,
        "p10": percentile(ordered, 10),
        "p90": percentile(ordered, 90),
        "max": ordered[-1],
        "share_zero": sum(1 for v in ordered if v == 0) / count,
    }


def load_shards(run: Path) -> dict[str, dict[str, Any]]:
    """One merged record per file, notes in position order."""
    merged = {file: new_shard(file, 0) for file in FILES}
    for path in sorted((run / "shards").glob("*.json.gz")):
        shard = read_json(path)
        target = merged[shard["file"]]
        for name in ARRAYS:
            target[name].extend(shard[name])
        for name in SEVERAL_ARRAYS:
            if name in shard:
                target.setdefault(name, []).extend(shard[name])
        for name in COUNTERS:
            target[name].update(shard[name])
        for cui, found in shard["cui_sty"].items():
            target["cui_sty"].setdefault(cui, found)
        target["collect_ns"] += shard["collect_ns"]
    for record in merged.values():
        order = sorted(range(len(record["pos"])), key=record["pos"].__getitem__)
        for name in (*ARRAYS, *(n for n in SEVERAL_ARRAYS if n in record)):
            record[name] = [record[name][i] for i in order]
    return {file: record for file, record in merged.items() if record["pos"] or record["errors"]}


def combine(records: list[dict[str, Any]]) -> dict[str, Any]:
    total = new_shard("all", 0)
    for record in records:
        for name in ARRAYS:
            total[name].extend(record[name])
        for name in COUNTERS:
            total[name].update(record[name])
        for cui, found in record["cui_sty"].items():
            total["cui_sty"].setdefault(cui, found)
        total["collect_ns"] += record["collect_ns"]
    return total


def summarize_record(record: dict[str, Any]) -> dict[str, Any]:
    notes = len(record["pos"])
    tok = record["tok_ns"]
    comp = record["comp_ns"]
    whole = [a + b for a, b in zip(tok, comp, strict=True)]
    ms = 1e6
    latency = {
        name: {
            "p50": percentile(ordered, 50) / ms,
            "p90": percentile(ordered, 90) / ms,
            "p99": percentile(ordered, 99) / ms,
            "max": ordered[-1] / ms if ordered else float("nan"),
        }
        for name, ordered in (("component_ms", sorted(comp)), ("pipeline_ms", sorted(whole)))
    }
    buckets = []
    edges = (0, *BUCKETS, None)
    for low, high in itertools.pairwise(edges):
        chosen = [
            i for i, t in enumerate(record["tokens"]) if t >= low and (high is None or t < high)
        ]
        comp_sorted = sorted(comp[i] for i in chosen)
        per_k = sorted(comp[i] / max(1, record["tokens"][i]) * 1000 for i in chosen)
        buckets.append(
            {
                "tokens_from": low,
                "tokens_below": high,
                "notes": len(chosen),
                "component_ms_p50": percentile(comp_sorted, 50) / ms,
                "component_ms_per_1k_tokens_p50": percentile(per_k, 50) / ms,
                "component_ms_per_1k_tokens_mean": (
                    sum(comp[i] for i in chosen)
                    / max(1, sum(record["tokens"][i] for i in chosen))
                    * 1000
                    / ms
                ),
            }
        )
    hist: dict[str, dict[int, int]] = {}
    for key, count in record["sty_hist"].items():
        sty, value = key.split("\t")
        hist.setdefault(sty, {})[int(value)] = count
    semtypes = {
        sty: {
            "mentions": record["sty_mentions"][sty],
            "notes": record["sty_notes"][sty],
            "share_notes": record["sty_notes"][sty] / notes if notes else float("nan"),
            "median_per_note": median_from_hist(hist.get(sty, {}), notes),
            "median_per_note_with_type": median_from_hist(
                hist.get(sty, {}), record["sty_notes"][sty]
            ),
        }
        for sty in sorted(record["sty_mentions"])
    }
    counts = sorted(record["cui_mentions"].values(), reverse=True)
    mentions = sum(counts)
    return {
        "notes": notes,
        "errors": dict(sorted(record["errors"].items())),
        "tokens": sum(record["tokens"]),
        "chars": sum(record["chars"]),
        "longest_note": {
            "tokens": max(record["tokens"], default=0),
            "chars": max(record["chars"], default=0),
        },
        "time_seconds": {
            "tokenizer": sum(tok) / 1e9,
            "component": sum(comp) / 1e9,
            "collect": record["collect_ns"] / 1e9,
        },
        "latency": latency,
        "length_buckets": buckets,
        "mentions_per_note": stats(record["mentions"]),
        "distinct_cuis_per_note": stats(record["distinct"]),
        "totals": {
            "mentions": mentions,
            "distinct_cuis": len(counts),
            "distinct_semtypes": len(record["sty_mentions"]),
        },
        "cui_distribution": {
            "share_top_10": sum(counts[:10]) / mentions if mentions else float("nan"),
            "share_top_100": sum(counts[:100]) / mentions if mentions else float("nan"),
            "share_top_1000": sum(counts[:1000]) / mentions if mentions else float("nan"),
            "cuis_seen_once": sum(1 for c in counts if c == 1),
        },
        "semtypes": semtypes,
        "digest": run_digest(record["digests"]),
    }


def summarize_run(run: Path) -> dict[str, Any]:
    records = load_shards(run)
    per_file = {file: summarize_record(record) for file, record in records.items()}
    total = summarize_record(combine(list(records.values())))
    total["digest"] = run_digest(per_file[file]["digest"] for file in FILES if file in per_file)
    sessions = read_json(run / "sessions.json")
    return {
        "config": read_json(run / "config.json"),
        "sessions": sessions,
        "scopes": per_file | {"all": total},
    }


# ---------------------------------------------------------------- steps


def parse_mantis_indexes(values: list[str] | None) -> tuple[Path | None, dict[str, str] | None]:
    """--mantis-index values: one bare path (one source, as before), or one or more NAME=PATH
    (several sources in one pass, task X11). Returns (path, None) or (None, {name: path})."""
    if not values:
        return None, None
    named = ["=" in value for value in values]
    if not any(named):
        if len(values) > 1:
            raise SystemExit("give one --mantis-index PATH, or each as NAME=PATH")
        return Path(values[0]), None
    if not all(named):
        raise SystemExit("--mantis-index: don't mix PATH and NAME=PATH")
    sources: dict[str, str] = {}
    for value in values:
        name, path = value.split("=", 1)
        if not SOURCE_NAME.match(name) or not path:
            raise SystemExit(f"--mantis-index {value!r}: give NAME=PATH, NAME of A-Z a-z 0-9 _ - .")
        if name.lower() in (known.lower() for known in sources):
            raise SystemExit(f"--mantis-index: the source name {name!r} is given twice")
        sources[name] = path
    return None, sources


def engine_config(args: argparse.Namespace) -> dict[str, Any]:
    engine = args.engine
    several = getattr(args, "mantis_sources", None) if engine == "mantis" else None
    index = args.quickumls_index if engine == "quickumls" else args.mantis_index
    if args.compat and engine != "mantis":
        raise SystemExit("--compat applies to --engine mantis only")
    if getattr(args, "ignore_syntax", False) and engine != "mantis":
        raise SystemExit("--ignore-syntax applies to --engine mantis only")
    if not index and not several:
        raise SystemExit(f"give the {engine} index (--mantis-index or --quickumls-index)")
    if several and args.index_copies:
        raise SystemExit("--index-copies needs a single index")
    stopwords: list[str] = []
    if args.stopwords == "quickumls":
        stopwords = quickumls_stopwords()
    return {
        "engine": engine,
        "base": args.base,
        "index": str(index) if index else None,
        **({"sources": dict(several)} if several else {}),
        "threshold": args.threshold,
        "stopwords": stopwords,
        "affinity": None,
        "index_copies": str(args.index_copies) if args.index_copies else None,
        "compat": bool(args.compat),
        "ignore_syntax": bool(getattr(args, "ignore_syntax", False)),
    }


def tag(config: dict[str, Any], *, always_threshold: bool = False) -> str:
    """Run name part: the engine, plus the base pipeline when it isn't medspacy.load(), plus
    the threshold (as -j0.85) when it isn't X1's 0.9 or always_threshold is set.

    X1's runs, all at 0.9, keep their names (probe-mantis, scaling-mantis-w08), so report finds
    them. A run with several sources (task X11) adds their names, in order, after
    -syntaxfree for --ignore-syntax.
    """
    name = config["engine"] + ("-compat" if config.get("compat") else "")
    name += "-syntaxfree" if config.get("ignore_syntax") else ""
    name += "".join(f"-{source}" for source in config.get("sources") or {})
    name += "" if config["base"] == "medspacy" else f"-{config['base']}"
    if always_threshold or config["threshold"] != SETTINGS["threshold"]:
        name += f"-j{config['threshold']:g}"
    return name


def threshold_run_name(config: dict[str, Any], repeat: int = 1, file: str | None = None) -> str:
    """Task X2: threshold[-<file>]-<engine>-j<threshold>, -r<repeat> from the second run on."""
    part = f"-{file}" if file else ""
    name = f"threshold{part}-{tag(config, always_threshold=True)}"
    return name + (f"-r{repeat}" if repeat > 1 else "")


def sample_sources(work: Path, name: str) -> list[Source]:
    return [(file, lambda file=file: sample_notes(work, name, file)) for file in FILES]


def smoke(args: argparse.Namespace) -> dict[str, Any]:
    """Step 1: default medspacy.load() + component against the reduced pipeline, note by note."""
    config = engine_config(args)
    reduced = build_pipeline(config)
    default = build_pipeline(config, full_medspacy=True)
    result: dict[str, Any] = {
        "default_pipes": default.pipe_names,
        "reduced_pipes": reduced.pipe_names,
    }
    for file in FILES:
        notes = sample_notes(args.work, "smoke", file)
        same = mentions = 0
        for _, text in notes:
            digests = []
            for nlp in (default, reduced):
                doc = nlp(text)
                found = [
                    (e.start_char, e.end_char, f"{e.label_}|{','.join(categories(e))}")
                    for e in doc.ents
                ]
                digests.append(note_digest(found))
            mentions += len(found)
            same += digests[0] == digests[1]
        result[file] = {"notes": len(notes), "identical": same, "mentions_reduced": mentions}
        print(
            f"smoke {file}: {same}/{len(notes)} notes identical, {mentions} mentions",
            file=sys.stderr,
        )
    write_json(args.work / f"smoke-{config['engine']}.json", result)
    return result


def probe(args: argparse.Namespace) -> dict[str, Any]:
    """Step 2: one pinned worker over the probe sample; estimate the full run."""
    config = engine_config(args) | {"affinity": P_CORE_MASK}
    run = args.work / "runs" / f"probe-{tag(config)}"
    total = sum(SAMPLES["probe"].values())
    run_job(
        run,
        sample_sources(args.work, "probe"),
        config,
        workers=1,
        shard_rows=10**9,
        total_notes=total,
        time_limit=args.time_limit,
    )
    summary = summarize_run(run)
    inputs = read_json(args.work / "inputs.json")
    estimate: dict[str, Any] = {}
    one_worker = 0.0
    for file in FILES:
        scope = summary["scopes"][file]
        per_note = (
            scope["time_seconds"]["tokenizer"]
            + scope["time_seconds"]["component"]
            + scope["time_seconds"]["collect"]
        ) / scope["notes"]
        seconds = per_note * inputs[file]["rows"]
        one_worker += seconds
        estimate[file] = {
            "seconds_per_note": per_note,
            "tokens_per_note": scope["tokens"] / scope["notes"],
            "component_us_per_token": scope["time_seconds"]["component"] / scope["tokens"] * 1e6,
            "tokenizer_us_per_token": scope["time_seconds"]["tokenizer"] / scope["tokens"] * 1e6,
            "component_us_per_char": scope["time_seconds"]["component"] / scope["chars"] * 1e6,
            "estimated_tokens": scope["tokens"] / scope["notes"] * inputs[file]["rows"],
            "one_worker_hours": seconds / 3600,
        }
    # Assumed, not measured: M10a's Rust thread scaling (7.27x at 8, 11.73x at 16, 14.96x at 24).
    estimate["one_worker_hours"] = one_worker / 3600
    estimate["assumed_speedup"] = {"8": 7.27, "16": 11.73, "24": 14.96}
    estimate["hours_at"] = {
        n: one_worker / 3600 / s for n, s in estimate["assumed_speedup"].items()
    }
    write_json(args.work / f"probe-{tag(config)}-estimate.json", estimate)
    print(json.dumps(estimate, indent=1), file=sys.stderr)
    return estimate


def threshold(args: argparse.Namespace) -> dict[str, Any]:
    """Task X2: one worker pinned to logical CPU 2 over the threshold sample, at --threshold.

    With --file, only that file's notes (one process per file, as the task's cells B and C).
    """
    drawn = read_json(args.work / "samples" / "threshold.json")
    config = engine_config(args) | {"affinity": P_CORE_MASK}
    run = args.work / "runs" / threshold_run_name(config, args.repeat, args.file)
    files = [args.file] if args.file else list(FILES)
    sources = [s for s in sample_sources(args.work, "threshold") if s[0] in files]
    return run_job(
        run,
        sources,
        config,
        workers=1,
        shard_rows=10**9,
        total_notes=sum(drawn["sizes"][file] for file in files),
        time_limit=args.time_limit,
        estimate=args.estimate,
    )


def scale(args: argparse.Namespace) -> list[dict[str, Any]]:
    config = engine_config(args)
    total = sum(SAMPLES[args.sample].values())
    prefix = "scaling" if args.sample == "scaling" else f"{args.sample}-sample"
    rows = []
    for workers in args.workers:
        run = args.work / "runs" / f"{prefix}-{tag(config)}-w{workers:02d}"
        print(f"scaling: {workers} workers", file=sys.stderr, flush=True)
        session = run_job(
            run,
            sample_sources(args.work, args.sample),
            config,
            workers=workers,
            shard_rows=10**9,
            total_notes=total,
            time_limit=args.time_limit,
            estimate=args.estimate,
        )
        summary = summarize_run(run)
        rows.append(
            {
                "workers": workers,
                "wall_seconds": session["wall_seconds"],
                "digest": summary["scopes"]["all"]["digest"],
            }
        )
        print(
            f"  {session['wall_seconds']:.1f} s, digest {rows[-1]['digest'][:16]}",
            file=sys.stderr,
            flush=True,
        )
    return rows


def pipe_check(args: argparse.Namespace) -> dict[str, Any]:
    """nlp.pipe(texts, n_process=N) over the scaling sample: time and digest.

    medspacy.load() pipelines can't run with n_process > 1 where processes are spawned
    (Windows, macOS): spaCy passes the registered extensions to each child, and medspaCy
    registers some with lambdas, which don't pickle. So this check runs with --base blank.
    """
    config = engine_config(args)
    nlp = build_pipeline(config)
    digests: dict[str, list[str]] = {}
    started = time.perf_counter()
    for file in FILES:
        texts = [text for _, text in sample_notes(args.work, "scaling", file)]
        digests[file] = [
            note_digest((e.start_char, e.end_char, e.label_) for e in doc.ents)
            for doc in nlp.pipe(texts, n_process=args.n_process, batch_size=args.batch_size)
        ]
    wall = time.perf_counter() - started
    per_file = {file: run_digest(values) for file, values in digests.items()}
    result = {
        "n_process": args.n_process,
        "batch_size": args.batch_size,
        "wall_seconds": wall,
        "notes": sum(len(v) for v in digests.values()),
        "digest": run_digest(per_file[file] for file in FILES),
    }
    write_json(args.work / f"pipe-check-{tag(config)}.json", result)
    print(json.dumps(result, indent=1), file=sys.stderr)
    return result


def full(args: argparse.Namespace) -> dict[str, Any]:
    config = engine_config(args)
    folder = mimic_dir(args.mimic_dir)
    inputs = read_json(args.work / "inputs.json")
    sources: list[Source] = [
        (file, lambda file=file: read_notes(folder / f"{file}.csv")) for file in FILES
    ]
    run = args.work / "runs" / f"full-{tag(config)}"
    total = sum(inputs[file]["rows"] for file in FILES)
    return run_job(
        run,
        sources,
        config,
        workers=args.workers[0],
        shard_rows=args.shard_rows,
        total_notes=total,
        time_limit=args.time_limit,
        estimate=args.estimate,
        resume=args.resume,
    )


# ---------------------------------------------------------------- command line


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "command",
        choices=[
            "prepare",
            "smoke",
            "probe",
            "scale",
            "pipe-check",
            "full",
            "report",
            "threshold-sample",
            "threshold",
        ],
    )
    parser.add_argument(
        "--mimic-dir", help="MIMIC-IV-Note note/ folder (default: MANTIS_EXTRACTOR_MIMIC_DIR)"
    )
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--engine", choices=["mantis", "quickumls"], default="mantis")
    parser.add_argument("--base", choices=["medspacy", "blank"], default="medspacy")
    parser.add_argument(
        "--mantis-index",
        action="append",
        help="the index; or, given more than once as NAME=PATH, several sources in one pass",
    )
    parser.add_argument("--quickumls-index", type=Path)
    parser.add_argument(
        "--index-copies",
        type=Path,
        help="folder of copy-NN index copies, one per worker (needed for QuickUMLS with >1 worker)",
    )
    parser.add_argument(
        "--umls-dir",
        type=Path,
        default=os.environ.get("MANTIS_EXTRACTOR_UMLS_DIR"),
        help="for names in report",
    )
    parser.add_argument("--stopwords", choices=["quickumls", "none"], default="quickumls")
    parser.add_argument("--threshold", type=float, default=SETTINGS["threshold"])
    parser.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4, 8, 16, 24])
    parser.add_argument(
        "--sample", choices=["scaling", "probe"], default="scaling", help="for scale"
    )
    parser.add_argument("--n-process", type=int, default=16)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--shard-rows", type=int, default=25_000)
    parser.add_argument("--time-limit", type=float, default=4 * 3600, help="seconds, per job")
    parser.add_argument("--estimate", type=float, help="seconds; warn on stderr past 1.5x")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--sizes",
        type=int,
        nargs=2,
        metavar=("DISCHARGE", "RADIOLOGY"),
        help="for threshold-sample: notes of each file, drawn from the probe sample",
    )
    parser.add_argument(
        "--repeat", type=int, default=1, help="for threshold: 2 or more names a repeat run"
    )
    parser.add_argument("--file", choices=FILES, help="for threshold: this file's notes only")
    parser.add_argument(
        "--compat",
        action="store_true",
        help="mantis: stop_at_invalid_middle and rank_by_similarity off, as QuickUMLS (task X2)",
    )
    parser.add_argument(
        "--ignore-syntax",
        action="store_true",
        help="mantis: every window is a candidate, without the span rules (task X11)",
    )
    args = parser.parse_args(argv)
    # One bare path stays a Path, as report.py and the X1 runs expect.
    args.mantis_index, args.mantis_sources = parse_mantis_indexes(args.mantis_index)
    if args.command == "prepare":
        prepare(mimic_dir(args.mimic_dir), args.work, SAMPLES)
    elif args.command == "smoke":
        smoke(args)
    elif args.command == "probe":
        probe(args)
    elif args.command == "scale":
        scale(args)
    elif args.command == "pipe-check":
        pipe_check(args)
    elif args.command == "full":
        full(args)
    elif args.command == "threshold-sample":
        if not args.sizes:
            parser.error("threshold-sample needs --sizes DISCHARGE RADIOLOGY")
        drawn = draw_threshold_sample(args.work, dict(zip(FILES, args.sizes, strict=True)))
        print(json.dumps(drawn), file=sys.stderr)
    elif args.command == "threshold":
        threshold(args)
    else:
        import report  # noqa: PLC0415

        report.write(args)


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        main()
