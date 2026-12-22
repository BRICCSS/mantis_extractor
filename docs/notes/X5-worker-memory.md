# X5 notes: memory per worker process, QuickUMLS against Mantis Extractor

**This was a reduced first pass** (the maintainer's decision, 2026-12-21, in the task's [Reduced scope](../tasks/X5-worker-memory.md#reduced-scope-for-the-first-pass)): Part B only, with `run.py` as it is.
- **Dropped:** Part A (steady-state sampling, `--memory-interval`, `memory.py`, its tests and the README section), the `--base blank` series, worker counts 2 and 16, the `.json` result, and the check "each worker has at least 3 samples after warm-up", which needs Part A.
- **Reported instead:** **peaks**, which `run.py` already records from the operating system's own counters (`per_worker_peak_private`, `per_worker_peak_working_set`), and the sampled totals. Worker counts 1, 4, 8 and 24 (X1's set), both engines, probe sample.
- **Cited instead of new runs:** X1's peaks in [quickumls-manifest.json](../../tools/mimic/results/quickumls-manifest.json), for context only.

**Status:** done for this pass (2026-12-21). Results: [tools/mimic/results/x5-worker-memory.md](../../tools/mimic/results/x5-worker-memory.md) and [x5-worker-memory.csv](../../tools/mimic/results/x5-worker-memory.csv).

## Summary

- **Every check passed.** At 1, 4, 8 and 24 workers, Mantis Extractor's output digest is `ad5134208629cd04…` (X1's and M11's) and QuickUMLS's is `495054558ff3d016…` (X1's), so every QuickUMLS worker had its own copy. Mentions equal M11's: 731,343 and 85,968 for Mantis Extractor, 731,750 and 86,088 for QuickUMLS.
- **Mantis Extractor's workers peak at 846–864 MiB private each, nearly all of it the medspaCy pipeline** (opening the index adds 4 to 11 MiB). The peak barely changes with the worker count.
- **QuickUMLS's workers peak at 1,901–3,027 MiB private, and the peak depends on how much text a worker matched:** median 3,027 MiB at 2,000 notes per worker, 2,453 at 500, 2,260 at 250 and 2,005 at 83.
- **At 24 workers:** at most 47,915 MiB of private memory over all QuickUMLS workers against 20,299 MiB for Mantis Extractor's, and 24 index copies on disk (108.7 GiB) against one shared 3.4 GiB file.
- **The peaks agree with X1's** (0.0.1, before the filter): QuickUMLS's ranges overlap X1's at every worker count, and Mantis Extractor's are about 7 MiB higher, about 3 MiB of which is the prefix filter's data.

## Setup

- **Commit:** `9ca1bb12176a1bf477941f6dfaed0fa3d0ee0fb9`, no tag: `dd71e2f` plus task-file edits only. The wheel (SHA-256 `cca20a6b…`) was built at `dd71e2f` by the setup session and installed in `mantis-compare-p6`. Nothing under `crates/`, `python/`, `tools/mimic/`, the Cargo files, `pyproject.toml` or `uv.lock` differs between the two commits, so nothing was rebuilt.
- **Indexes:** Mantis Extractor's `target/m10a/mantis/umls-2026AB.mantis`, built by the setup session at `dd71e2f` with the default settings (3,486 MiB; byte-identical to X6's M1). QuickUMLS's: X6's install `target/x6/q1` (4,640 MiB), built earlier the same night, passed as `--quickumls-index`. `run.py` accepted that path, so the install wasn't moved.
- **Samples:** `run.py prepare --work target/x5/mimic`. The inputs' row counts and SHA-256 equal the committed [manifest.json](../../tools/mimic/results/manifest.json). The `.json.gz` sample files' SHA-256 differ from the setup session's because gzip writes a timestamp into its header, but their decompressed contents are byte-identical for all six samples.
- **Environment:** `mantis-compare-p6` (Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1, medspacy_quickumls 3.2, pysimstring 1.3.0), with `NLTK_DATA` set to its `nltk_data`. 180 stopwords (`config.json`'s `stopword_count`).

## The night

All times local, 2026-12-21. One run at a time, each after a check that the whole machine's CPU load was 5% or less over one second. Every check passed within 12 s. Log: `target/overnight/log.md`; driver: `target/overnight/driver.py` (not committed). X6's Q1 and M1 and X4's run 8 ran before this, from 20:07.

| Step | Estimate | Actual |
|---|---:|---:|
| `prepare` (untimed) | | 83 s |
| 24 copies of the QuickUMLS install, 116.8 GB (untimed) | 10–20 min | 3.3 min |
| Mantis Extractor, 1 worker | 40 s (M11: 34 s, pinned) | 63.2 s, **alert** |
| Mantis Extractor, 4 workers | 15 s | 11.3 s |
| Mantis Extractor, 8 workers | 12 s | 9.4 s |
| Mantis Extractor, 24 workers | 12 s | 10.1 s |
| QuickUMLS, 1 worker | 935 s | 1,048 s |
| QuickUMLS, 4 workers | 308 s | 317 s |
| QuickUMLS, 8 workers | 197 s | 202 s |
| QuickUMLS, 24 workers | 128 s | 131 s |
| Deleting the copies | | 10 s |

The actual times are the driver's, from launch to exit; the result file gives `run.py`'s own wall times, which are 1–2 s shorter. The task estimated 2–3 minutes for Mantis Extractor and about 40 minutes for QuickUMLS over six worker counts; the four counts took 1.6 and 28.3 minutes.

**The one alert:** Mantis Extractor at 1 worker took 63 s against an estimate of 40 s. The estimate came from M11's 34 s, which was the probe, pinned to a performance core. `run.py scale` doesn't pin, so a lone unpinned worker can run on an efficiency core. X1's unpinned run at 1 worker on the same sample took 72 s (27.7 notes/s, at 0.0.1). The run's digest and mentions are correct. Its peak memory isn't affected.

## Reference probes

The night's two probes (X6's notes give the command): **1.654 ms** per abstract at 20:25, before these runs, and **1.653 ms** at 21:10, after them. M11's figure at 0.9 is 1.64 ms.

## Deviations

1. **Reduced scope:** as above.
2. **NLTK stopwords restored to the 179-word list.** The setup session's NLTK download had 198 English stopwords; every committed result, including X1's and M11's MIMIC runs, used 179. After setup, `stopwords.zip` and `stopwords/english` in both conda environments were replaced with the versions from nltk_data commit `3a8fde4` (`target/setup/setup.md`, last section). I checked before the night, in both environments with `NLTK_DATA` set: 179 words, and 180 from `quickumls_stopwords()`. The equal digests confirm the same settings as X1.
3. **The first reference probe ran after X6's QuickUMLS install,** not at the start of the night: it needs `target/m10a/stopwords.json`, written from a loaded QuickUMLS install.
4. **One run per worker count,** each a separate `run.py scale --workers N` call, so the CPU check runs before each.
5. **A read-only checker was written between two runs** of the timed phase (`target/x5/check_runs.py`: digests, mentions and wall times from each run's folder, through `run.py`'s `summarize_run`). No run was in progress, but the night's rule was to write no code during the timed phase.
6. **Notes per worker is the mean** (notes divided by workers): `run.py` doesn't record how many notes each worker matched.
7. **Builds from `dd71e2f`, results at `9ca1bb1`,** as above.

## The CSV script

`target/x5/make_csv.py`, run as `<env6>\python.exe -I target/x5/make_csv.py target/x5/mimic tools/mimic/results/x5-worker-memory.csv`:

```python
"""X5 (reduced first pass): one CSV row per engine and worker count, from the scale runs'
sessions.json and config.json. Peaks only, as run.py records them. Standard library only.

    python -I target/x5/make_csv.py target/x5/mimic tools/mimic/results/x5-worker-memory.csv

Aggregate numbers only: no PIDs, paths, identifiers or digests.
"""

import csv
import json
import statistics
import sys
from pathlib import Path

MIB = 2**20
WORKERS = (1, 4, 8, 24)
# Size on disk of each engine's index, in bytes: Mantis Extractor's pointer and data file
# (one file all workers share), QuickUMLS's install folder (one copy per worker).
INDEX_BYTES = {"mantis": 116 + 3_655_193_724, "quickumls": 4_864_918_674}
COLUMNS = [
    "engine",
    "workers",
    "notes",
    "notes_per_worker",
    "wall_seconds",
    "worker_init_seconds_median",
    "peak_private_per_worker_median_mib",
    "peak_private_per_worker_min_mib",
    "peak_private_per_worker_max_mib",
    "peak_working_set_per_worker_median_mib",
    "peak_working_set_per_worker_min_mib",
    "peak_working_set_per_worker_max_mib",
    "sum_of_worker_peak_private_mib",
    "max_total_private_sampled_mib",
    "max_total_working_set_sampled_mib",
    "index_copies",
    "index_size_per_copy_mib",
    "index_size_total_mib",
]


def row(run: Path, engine: str) -> dict[str, object]:
    session = json.loads((run / "sessions.json").read_text(encoding="utf-8"))[-1]
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    if config["engine"] != engine or config["threshold"] != 0.9 or not session["complete"]:
        raise SystemExit(f"{run.name}: unexpected run")
    workers = session["workers"]
    memory = session["memory_mib"]
    private = memory["per_worker_peak_private"]
    working = memory["per_worker_peak_working_set"]
    if len(private) != workers or len(working) != workers:
        raise SystemExit(f"{run.name}: {len(private)} worker peaks for {workers} workers")
    copies = workers if engine == "quickumls" else 1
    per_copy = INDEX_BYTES[engine] / MIB
    return {
        "engine": engine,
        "workers": workers,
        "notes": session["notes_this_session"],
        "notes_per_worker": round(session["notes_this_session"] / workers, 1),
        "wall_seconds": round(session["wall_seconds"], 1),
        "worker_init_seconds_median": round(statistics.median(session["worker_init_seconds"]), 1),
        "peak_private_per_worker_median_mib": round(statistics.median(private)),
        "peak_private_per_worker_min_mib": round(min(private)),
        "peak_private_per_worker_max_mib": round(max(private)),
        "peak_working_set_per_worker_median_mib": round(statistics.median(working)),
        "peak_working_set_per_worker_min_mib": round(min(working)),
        "peak_working_set_per_worker_max_mib": round(max(working)),
        "sum_of_worker_peak_private_mib": round(sum(private)),
        "max_total_private_sampled_mib": round(memory["max_total_private_sampled"]),
        "max_total_working_set_sampled_mib": round(memory["max_total_working_set_sampled"]),
        "index_copies": copies,
        "index_size_per_copy_mib": round(per_copy),
        "index_size_total_mib": round(per_copy * copies),
    }


def main() -> None:
    work, out = Path(sys.argv[1]), Path(sys.argv[2])
    rows = [
        row(work / "runs" / f"probe-sample-{engine}-w{workers:02d}", engine)
        for engine in ("mantis", "quickumls")
        for workers in WORKERS
    ]
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
```

## Checks run

- `tools/mimic/check_results.py`: `results: ok`.
- `tools/compare/check_no_umls.py --meta <META>` on `x5-worker-memory.md` and `.csv`: both pass.
- Every command in [AGENTS.md](../../AGENTS.md) passes: `cargo test` 147 passed and 7 ignored, `pytest` 144 passed and 1 skipped.
- `target/x5/quickumls-copies` was deleted after the runs.

## Questions

None for this pass. When Part A is done, steady-state memory would show whether QuickUMLS's memory keeps growing after warm-up, which the peaks can't.

## Draft commit message

```
Measure peak memory per worker on MIMIC-IV notes, both engines (X5, first pass)

Peaks only, from run.py as it is, at 9ca1bb1, on the probe sample at 1, 4, 8 and 24
workers. Mantis Extractor's workers peak at 846-864 MiB private each, nearly all of it
the medspaCy pipeline, and share one index file. QuickUMLS's peak at 1,901-3,027 MiB,
falling as each worker matches fewer notes, and need one 4,640 MiB index copy per worker.
Digests and mention counts equal X1's and M11's at every worker count.
```
