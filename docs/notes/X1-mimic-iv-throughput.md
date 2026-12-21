# X1 notes: Throughput on MIMIC-IV-Note in a medspaCy pipeline

Status: steps 1–6 done on 2026-12-11. Step 6 reduced by the maintainer's decision (sample comparison only; see QuickUMLS comparison). No library code changed.

Results: [tools/mimic/results/summary.md](../../tools/mimic/results/summary.md), with every number in [manifest.json](../../tools/mimic/results/manifest.json) and [quickumls-manifest.json](../../tools/mimic/results/quickumls-manifest.json). How to reproduce: [tools/mimic/README.md](../../tools/mimic/README.md).

## Summary

- **All of MIMIC-IV-Note 2.2 in 51.1 minutes.** 2,653,149 notes (331,794 discharge summaries, 2,321,355 radiology reports; 6.19 billion characters, 1.41 billion spaCy tokens), every English UMLS 2026AB concept at Jaccard 0.9, in `medspacy.load()` with 24 worker processes: 865 notes/s, 461,000 tokens/s, 20.4 core-hours. No note raised an error.
- **431.8 million mentions** of 128,157 distinct CUIs in 125 semantic types. Median per note: 681 mentions (413 distinct CUIs) in a discharge summary, 57 (46) in a radiology report.
- **Deterministic in parallel.** The output hash was identical at 1, 2, 4, 8, 16 and 24 workers, and `nlp.pipe(n_process=24)` matched the worker pool on the same pipeline.
- **Scaling:** 10.6× at 24 workers on the 16-core (8 P + 8 E) machine; 86% efficient up to 8 workers, then hyperthreads and E-cores add less.
- **Cost stays linear in length:** about 32–34 ms per 1,000 tokens for discharge summaries of every length, up to the longest (14,536 tokens).
- **QuickUMLS is about 13× slower on these notes** in the same pipeline (same 2,000 notes: 72 s against 947 s on one core; 11.2 s against 121 s with 24 workers), finding nearly the same mentions (within 0.06% and 0.14%). Its full run would take about 14 hours, so it wasn't run.
- **Two findings for users:** QuickUMLS in parallel processes needs one copy of its database per process, or it silently loses most matches; and a `medspacy.load()` pipeline can't use `nlp.pipe(n_process > 1)` on Windows.

## Setup

- **Machine:** Intel Core i9-12900K (8 performance and 8 efficiency cores, 24 threads), 128 GB RAM, Windows 11 Pro (10.0.26300). Kept idle by the maintainer during the runs.
- **Software:** `mantis-compare-p6` environment: Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1, medspacy_quickumls 3.2, pysimstring 1.3.0. Mantis Extractor 0.0.1, release wheel built at commit `74a21f0` (no library changes since; the wheel was built after the last change to `crates/` and `python/`).
- **Vocabulary:** UMLS 2026AB, every English MRCONSO row and every semantic type: the M10a indexes (`target/m10a/mantis/umls-2026AB.mantis`, 2.09 GB data file, SHA-256 in the manifest; `target/m10a/quickumls-index`, 4.9 GB).
- **Input:** MIMIC-IV-Note 2.2 `discharge.csv` (3.53 GB) and `radiology.csv` (2.87 GB); sizes, row counts and SHA-256 in the manifest. Row counts match PhysioNet's.
- **Pipeline and settings:** as the task: `medspacy.load(medspacy_disable=["medspacy_pyrush", "medspacy_target_matcher", "medspacy_context"])` plus the component; Jaccard 0.9, window 5, minimum length 3, score overlap criteria, best match, syntax rules, lowercase, `result_type = "ents"`. Stopwords: the 180 words medspaCy's QuickUMLS component itself uses in this environment (nltk English plus QuickUMLS's domain stopwords), the same list as `time_spacy.py`. M10a's `target/m10a/stopwords.json` has 199 words (from QuickUMLS's matcher in the `mantis-compare` environment), so it wasn't used.
- **Parallelism:** a spawn pool, one pipeline and one memory-mapped index per worker; the main process reads the CSV and sends batches of at most 64 notes or 100,000 characters, with at most 4 batches per worker waiting. Full run in shards of 25,000 rows.
- **Samples** (seed 20261211): smoke 200 + 200 notes, probe 1,000 + 1,000, scaling 10,000 discharge + 20,000 radiology.
- **The tool:** `tools/mimic/run.py` (steps), `report.py` (results), `check_results.py` (the pre-commit check), `tests/test_run.py` (36 offline tests on a made-up CSV and the synthetic RRF fixture, run with `uv run pytest tools/mimic/tests`).

## Smoke test

200 random notes of each type through the full default `medspacy.load()` pipeline (PyRuSH, target matcher, context) plus the component, and through the reduced pipeline. **All 400 notes identical** in spans, CUIs and semantic types (145,665 discharge and 15,961 radiology mentions). The component doesn't read sentences, so removing the three components changes nothing but time.

## Probe and estimates

One worker pinned to logical CPU 2 (a P-core), 1,000 notes of each type, warm.

| | Discharge | Radiology |
|---|---:|---:|
| spaCy tokens per note | 2,594 | 252 |
| Worker time per note | 60.1 ms | 9.7 ms |
| Component, µs per token | 18.2 | 32.8 |
| Tokenizer, µs per token | 3.5 | 3.7 |

- **Estimate for the full run:** 11.8 core-hours (5.5 discharge, 6.2 radiology) and 1.45 billion tokens (measured: 1.41 billion). With M10a's thread scaling assumed (14.96× at 24), 0.8 hours. Under the 4-hour gate, so the run continued.
- **The estimate before any probe** (task decision 2: 1–2 hours at 0.9) held. The measured full run took 0.85 hours: an effective speedup of 13.9× over the one-core estimate (11.8 hours ÷ 0.85). That is higher than the 10.6× measured on the scaling sample, where start-up (about 5 s) and the last, unevenly sized batches are a larger share of a 67-second run. Each worker was slower than the pinned probe (110 against 60 ms per discharge summary), because 24 workers share 16 cores through hyperthreading and some run on E-cores.
- **Short notes cost more per token** (radiology 33 µs against 18 µs). Not investigated; fixed per-call costs in the component are the likely reason.

## Scaling and determinism

| Workers | Wall | Speedup | Efficiency | Worker CPU busy | Peak private per worker | All workers |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 711 s | 1.00× | 100% | 97% | 894 MiB | 0.9 GiB |
| 2 | 343 s | 2.07× | 104% | 98% | 880 MiB | 1.7 GiB |
| 4 | 181 s | 3.93× | 98% | 98% | 869 MiB | 3.4 GiB |
| 8 | 103 s | 6.89× | 86% | 97% | 863 MiB | 6.7 GiB |
| 16 | 76 s | 9.30× | 58% | 96% | 858 MiB | 13.3 GiB |
| 24 | 67 s | 10.60× | 44% | 88% | 854 MiB | 19.9 GiB |

- **Identical output hash at every worker count:** `bb3d2bedaa17ea40…`.
- **Start-up:** workers built the pipeline and opened the index in 1.6 s alone and 4.2 s when 24 started at once; first result after 2.7 s (1 worker) to 5.6 s (24).
- **`nlp.pipe(n_process=N)`:** with a `medspacy.load()` pipeline it fails on Windows. spaCy passes the registered extension attributes to each spawned child, and medspaCy registers some with lambdas, which can't be pickled: `PicklingError ... <lambda> on medspacy._extensions`, and the children die. At `n_process=24` the parent hung with no children, for over 10 minutes, until stopped. X1a later found the cause: the error is raised, then the process can't exit, because note-sized batches are still queued for the children that never started ([X1a notes](X1a-n-process-investigation.md)). So the check ran on `spacy.blank("en")` plus the component (a process that never imports medspaCy): the worker pool at 24 workers (62 s) and `nlp.pipe(n_process=24, batch_size=64)` (176 s) gave the **same hash**, `801fbe4a9f049d11…`. `nlp.pipe` was slower because its 24 processes start inside the timed call and every Doc is sent back to the parent.
- **Memory per worker is about 860 MiB private**, not the few MiB the task expected from M10a's open (+4 MiB). The 860 MiB was there before matching started, in every worker. M10a's batch-size runs show the same (984 MiB private before `nlp.pipe` started). The memory-mapped index itself adds little private memory. Not investigated: the Python pipeline, stopwords and the component's own state are the candidates.

## Full run

| | |
|---|---:|
| Workers | 24 |
| Wall, launch to last shard written | 3,067 s (51.1 min), one session |
| First result | 5.1 s |
| Finishing, after the last result | 1.9 s |
| Notes | 2,653,149 (0 errors) |
| Worker CPU | 68,502 s; busy 93% of 24 × wall |
| Main process reading the CSV | 362 s, alongside the workers |
| Peak private: per worker / all workers | 914–943 MiB / 21.3 GiB |
| Peak working set, all workers | 26.7 GiB (shared index pages counted once per worker) |
| Output hash | `e18175f06f787504…` |

- **By file:** discharge summaries took 110 ms of worker time per note (23,400 tokens/s per worker); radiology reports 15.6 ms (15,400 tokens/s). These are per worker with 24 workers sharing 16 cores; on one pinned P-core (the probe) they were 60 and 9.7 ms. Discharge notes ran first, at 214 notes/s for 26 minutes; radiology at about 1,500 notes/s for 25 minutes.
- **Latency (component):** p50 / p90 / p99 / max of 74.8 / 135 / 223 / 799 ms for discharge summaries and 8.7 / 31 / 59 / 559 ms for radiology reports.
- **Where worker time went:** component 81%, tokenizer 11%, collecting results 8%.
- **The progress line's projection** assumed the overall rate so far, so it read about 190 minutes left while discharge notes were running. Rate by note type would project better.

## Concepts

- **Totals:** 431,761,665 mentions, 128,157 distinct CUIs, 125 semantic types; 14 radiology reports and no discharge summaries have none.
- **Per note:** see the summary's table. The top 1,000 CUIs give 69% of mentions; 23,298 CUIs are seen once.
- **The minimum count (decision 7):** the committed tables keep CUIs and semantic types with at least 10 mentions over both files: 66,050 of 128,157 CUIs and 124 of 125 semantic types. Left out: 62,107 CUIs with 187,038 mentions (0.04%). Every kept CUI has a preferred name.
- **The most frequent CUIs are general words** ("Daily", *patient*, "Right sided"), and some are common words equal to coding-system terms: *left* as an HL7 table-alignment code, *pain* as an HL7 administration method. *She* matches C3696898 (whose synonyms include SHE) because the stopword check is case-sensitive, as in QuickUMLS (reference §5a): *she* is a stopword, *She* at the start of a sentence isn't, and then it is lowercased to match. QuickUMLS finds the same mentions (its probe counts are within 0.15%). This is the raw extraction the task asked for; a semantic-type filter would be the next step for clinical use.
- I checked those matches by printing only the matched UMLS term, CUI and similarity for 100 sample notes, never the note text.

## QuickUMLS comparison

**The maintainer's decision (2026-12-11):** after the probe showed a full QuickUMLS run would take about 14 hours, run both engines on the probe sample at several worker counts instead of the scaling sample and a full run.

| Probe sample, 2,000 notes | 1 worker (pinned) | 4 | 8 | 24 |
|---|---:|---:|---:|---:|
| Mantis Extractor | 72 s | 22.3 s | 15.0 s | 11.2 s |
| QuickUMLS | 947 s | 291 s | 202 s | 121 s |
| QuickUMLS / Mantis Extractor | 13.1× | 13.1× | 13.4× | 10.8× |

- **Per note on one core:** discharge 60 ms against 895 ms (14.9×), radiology 9.7 against 44 ms (4.6×). Component p50 / p99 per discharge summary: 44 / 118 ms against 704 / 3,393 ms.
- **Much larger than M10a's gap** (2.6× on abstracts and 3.3× on long documents at Jaccard 0.9, matcher only). Clinical notes in a spaCy pipeline are a harder case for QuickUMLS; I didn't profile why.
- **Memory:** 3.0 GiB private per QuickUMLS worker against 0.84 GiB; 46.9 GiB private over 24 QuickUMLS workers.
- **Same work:** mentions 731,750 against 731,343 (discharge) and 86,088 against 85,968 (radiology); distinct CUIs 21,895 against 21,764 and 6,266 against 6,272. Notes with identical output: 686 of 1,000 radiology reports, 0 of 1,000 discharge summaries. With about 730 mentions per discharge summary, nearly every one differs somewhere; the task's measure (whole-note digests) can't show how small the differences are, and a mention-level comparison would.
- **Cold or warm:** the first QuickUMLS probe, with its database not yet cached, took 996 s; warm, 947 s. Both gave the same hash. The warm run is the one reported.
- **Full-run projection:** 111 core-hours, divided by QuickUMLS's measured speedup at 24 workers (7.8×): about 14.2 hours, against Mantis Extractor's measured 0.85.
- **QuickUMLS can't share one install between processes.** The first runs at 4, 8 and 24 workers used one install and found only 10–35% of the mentions of a single worker, with no error and a different hash at each worker count; 24 workers even looked slower than 8. pysimstring returns no candidates when another process has the same database files open (seen within one process in M8b; it happens across processes too). With one copy of the install per worker (`--index-copies`, 24 copies of 4.5 GiB, deleted afterwards), every worker count gave the 1-worker hash exactly. The set-aside runs are in `target/mimic/runs/invalid-shared-index-*` and aren't reported.

## Deviations

Checked against the task file:

- **Preferred names come from MRCONSO, not the index.** The bindings have no lookup from a CUI to its preferred name, and the index's `preferred` flag is per term (`ISPREF = Y`), so a CUI has several. `report.py` reads the UMLS preferred name: the first English MRCONSO row with `TS = P`, `STT = PF`, `ISPREF = Y`. Semantic-type names come from MRSTY.
- **The UMLS folder:** `MANTIS_EXTRACTOR_UMLS_DIR` wasn't set. `report` used the 2026AB folder named in M10a's decision 1, passed as `--umls-dir`, only for names.
- **`nlp.pipe` check on a blank pipeline**, with a matching 24-worker pool run on the same pipeline, because `medspacy.load()` pipelines can't use `n_process > 1` on Windows (above).
- **Step 6 reduced** by the maintainer's decision: the probe sample at 1, 4, 8 and 24 workers for both engines, no QuickUMLS full run or scaling-sample sweep, so `quickumls-manifest.json` has a projection instead of full-run numbers and no full-run agreement. The 1-worker row is the pinned probe for both engines.
- **QuickUMLS needed one copy of its install per worker**, which the task didn't foresee (`--index-copies`).
- **Throughput by file** is reported as worker time per note and tokens per second per core, not as wall time per file: both files ran in one job, so there is no separate wall time for each.
- **The tool changed after the Mantis Extractor runs:** `--sample`, `--index-copies` and run names that include the base pipeline were added for step 6. The measured code paths (reading, batching, matching, aggregation) didn't change, and `report` was rerun on all runs with the final code.
- **No `--estimate` warning fired:** each step finished under its estimate, except the QuickUMLS probe (996 s against my guess of 6–7 minutes from M10a's ratio) and the first `nlp.pipe` check (hung). I reported both to the maintainer as they happened.

## Questions

1. Should the migration guide (M6.5) mention that `medspacy.load()` pipelines can't use `nlp.pipe(n_process > 1)` on Windows and macOS, and point to a worker pool like this one?
2. Should the README carry a short "MIMIC-IV in 51 minutes" line linking to `tools/mimic/results/summary.md`?

## Suggested next steps

- **A filtered run** (`accepted_categories`, for example MedMentions' st21pv types, or a clinical source subset) for a concept distribution that reads as clinical findings, and for a second throughput number: fewer candidates may also be faster.
- **Mention-level agreement** with QuickUMLS on the probe sample (shared `(start, end, CUI)` tuples), to replace the whole-note digest comparison for long notes.
- **Per-worker memory:** find where the 860 MiB private per worker goes; it sets the machine size for many workers.
- **Short-note cost:** radiology reports cost almost twice as much per token as discharge summaries; profile the per-call overhead.
- **The M8b speed-ups** (merging sorted lists instead of sorting, trimming per-query cost) would apply directly here; at 0.9 the fixed per-query cost matters more than at 0.7.
- **Linux:** spaCy's `nlp.pipe(n_process)` forks there up to Python 3.13, so the medspaCy pickling problem doesn't apply; from 3.14 the default is forkserver, which is likely affected ([X1a notes](X1a-n-process-investigation.md)).
