# Memory per worker process, QuickUMLS against Mantis Extractor (X5)

How much memory each worker process takes when several processes match MIMIC-IV-Note notes in parallel, for both engines. Task: [X5](../../../docs/tasks/X5-worker-memory.md), reduced first pass: **peaks only**, from `run.py` as it is, with no code change. Notes: [X5-worker-memory.md](../../../docs/notes/X5-worker-memory.md). The same numbers, with more columns, are in [x5-worker-memory.csv](x5-worker-memory.csv). Aggregate numbers only.

## Setup

- **Commit:** `9ca1bb12176a1bf477941f6dfaed0fa3d0ee0fb9`, no tag (version 0.0.3 plus the rename). The wheel was built at `dd71e2f3383bd3a490783705e069b92925782757`; `9ca1bb1` differs from it only in task files under `docs/`. Wheel `mantis_extractor-0.0.3-cp311-abi3-win_amd64.whl`, SHA-256 `cca20a6b86e774ce6527f795bf4c5dcd66c8df72f779da526b3493e42af0951d`, installed in `mantis-compare-p6`.
- **Software:** Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1, medspacy_quickumls 3.2, pysimstring 1.3.0, NLTK 3.10.4.
- **Vocabulary:** UMLS 2026AB, every English row, lowercased. Mantis Extractor: the index built with the default settings, so with the prefix filter (3,486 MiB on disk). QuickUMLS: the install from [X6](../../retrieval-eval/results/umls-2026AB-build.md), built the same night (4,640 MiB), copied once per worker.
- **Notes:** MIMIC-IV-Note 2.2, the probe sample: 1,000 discharge summaries and 1,000 radiology reports drawn with seed 20261211 (`discharge.csv` SHA-256 `680931c98008df884311d75310cdb86e2e51ec5226ceadf34405ff08131dba22`, `radiology.csv` `59567dd6db62ced04d9d7aa565accd21e0aa4a7c53d01064b6939d60d086fa55`). The same notes for both engines.
- **Pipeline and settings:** X1's: `medspacy.load()` with PyRuSH, the target matcher and context disabled, plus the engine's component. Jaccard 0.9, window 5, minimum length 3, score overlap criteria, best match, lowercase index, `doc.ents`. Stopwords: QuickUMLS's 180, which are NLTK's English list (179 words, nltk_data commit `3a8fde4`) plus its domain word.
- **Machine:** Intel Core i9-12900K (8 performance and 8 efficiency cores, 24 logical CPUs), 128 GB RAM, Windows 11 Pro build 26300. 2026-12-21, from 20:39 local time, one run at a time, each after a check that the whole machine's CPU load was at most 5%. The workers weren't pinned.

## Commands

From the repository root, in `mantis-compare-p6`, one worker count per command, in this order:

```console
python tools/mimic/run.py prepare --work target/x5/mimic
python tools/mimic/run.py scale --mantis-index target/m10a/mantis/umls-2026AB.mantis \
  --work target/x5/mimic --sample probe --workers N --estimate SECONDS            # N = 1, 4, 8, 24
python tools/mimic/run.py scale --engine quickumls --quickumls-index target/x6/q1 \
  --index-copies target/x5/quickumls-copies \
  --work target/x5/mimic --sample probe --workers N --estimate SECONDS            # N = 1, 4, 8, 24
```

`target/x5/quickumls-copies` held 24 copies of the install, `copy-00` to `copy-23`, deleted after the runs.

## What is measured

For every worker process, `run.py` records the operating system's own peak counters (`GetProcessMemoryInfo`): **peak private bytes** and **peak working set**. They are exact however often the tool samples. It also sums the workers' current values once a second and keeps the largest sum: the **largest total**, sampled. Memory at steady state isn't measured in this pass.

- **Private memory** belongs to one process. Summed over the workers, it is real memory use.
- **Working set** is the memory a process has resident. Mantis Extractor's workers map the same index file, and the index pages they touch count in every worker's working set, although the machine holds them once. **A sum of working sets over Mantis Extractor's workers counts those shared pages once per worker**, so it overstates real use. QuickUMLS's workers each read their own copy, so theirs share nothing.

## Mantis Extractor

| Workers | Notes per worker | Wall time | Peak private per worker | Peak working set per worker | Largest total private (sampled) | Largest total working set (sampled; counts shared index pages once per worker) | Index on disk |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2,000 | 61.2 s | 864 MiB | 814 MiB | 863 MiB | 813 MiB | 3,486 MiB, shared |
| 4 | 500 | 10.0 s | 855–857 MiB | 659–667 MiB | 3,414 MiB | 2,598 MiB | 3,486 MiB, shared |
| 8 | 250 | 8.1 s | 851–853 MiB | 573–591 MiB | 6,796 MiB | 4,577 MiB | 3,486 MiB, shared |
| 24 | 83 | 8.7 s | 846–849 MiB | 427–468 MiB | 20,299 MiB | 10,859 MiB | 3,486 MiB, shared |

## QuickUMLS

| Workers | Notes per worker | Wall time | Peak private per worker | Peak working set per worker | Largest total private (sampled) | Largest total working set (sampled) | Index on disk |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2,000 | 1,046.9 s | 3,027 MiB | 3,096 MiB | 3,026 MiB | 3,096 MiB | 4,640 MiB |
| 4 | 500 | 315.8 s | 2,445–2,514 MiB | 2,303–2,442 MiB | 9,859 MiB | 9,523 MiB | 4 × 4,640 MiB |
| 8 | 250 | 200.1 s | 2,206–2,291 MiB | 2,038–2,195 MiB | 18,036 MiB | 16,828 MiB | 8 × 4,640 MiB |
| 24 | 83 | 129.8 s | 1,901–2,062 MiB | 1,605–1,862 MiB | 47,915 MiB | 42,003 MiB | 24 × 4,640 MiB |

Notes per worker is the mean: the main process hands batches to whichever worker is free. Wall time runs from launch to the last result, so it includes starting the workers (median start-up per worker: 1.5–3.9 s for Mantis Extractor, 4.3–10.3 s for QuickUMLS).

## What the numbers mean

- **The medspaCy pipeline takes about 840 MiB of private memory per worker, in both engines.** Mantis Extractor's workers peak at 846–864 MiB, and opening its index adds only 4 to 11 MiB of private memory ([M10a](../../retrieval-eval/results/umls-2026AB.md#open-and-memory), [M11](../../../docs/notes/M11-prefix-filter.md#part-b-the-core)). So nearly all of a Mantis Extractor worker's private memory is the pipeline, and the matcher's own share is small. A QuickUMLS worker's private memory is that baseline plus about 1,100 to 2,200 MiB of its own.
- **QuickUMLS's peak per worker depends on the text it has matched.** It falls as each worker matches fewer notes: 3,027 MiB after 2,000 notes, about 2,450 after 500, 2,260 after 250 and 2,005 after 83 (medians). So it isn't a fixed cost per worker, and on a longer run each worker would likely peak higher. Mantis Extractor's peak is nearly flat: 864 MiB at 2,000 notes and 847 at 83. Peaks can't show whether QuickUMLS's memory keeps growing after warm-up or levels off; that needs memory at steady state, which this pass doesn't measure.
- **At 24 workers, QuickUMLS's workers held at most 47,915 MiB (46.8 GiB) of private memory in all, against 20,299 MiB (19.8 GiB) for Mantis Extractor's,** and QuickUMLS needed 24 copies of its index on disk (108.7 GiB) against one shared file of 3.4 GiB.
- **Mantis Extractor's working set per worker falls as workers are added** (814 MiB at 1 worker, 427–468 at 24), because each worker touches fewer of the index's pages. Those pages are file-backed and shared, so the summed working set (10,859 MiB at 24 workers) counts them many times.

## Checks

- **The concepts found don't depend on the worker count.** At 1, 4, 8 and 24 workers, Mantis Extractor's output digest is `ad5134208629cd04…`, the same as X1's and M11's for the probe sample, and QuickUMLS's is `495054558ff3d016…`, the same as X1's. So each QuickUMLS worker had its own copy.
- **Mentions equal M11's:** Mantis Extractor 731,343 in discharge summaries and 85,968 in radiology reports; QuickUMLS 731,750 and 86,088.
- **The probe sample is X1's:** the CSV files' row counts and SHA-256 equal the committed [manifest.json](manifest.json), and the sample's contents equal the samples drawn earlier the same day.
- **X1's peaks, for context** (version 0.0.1, before the prefix filter): Mantis Extractor 839–857 MiB per worker, QuickUMLS 3,026 MiB at 1 worker and 1,949–2,041 MiB at 24 ([quickumls-manifest.json](quickumls-manifest.json)). QuickUMLS's new ranges overlap X1's at every worker count. Mantis Extractor's are about 7 MiB higher at every worker count; the prefix filter's data accounts for about 3 MiB of that (opening the index adds 10.8 MiB with it and 7.9 without, [M11](../../../docs/notes/M11-prefix-filter.md#part-b-the-core)), and the rest wasn't investigated.

## Citations

See [summary.md](summary.md#citations).
