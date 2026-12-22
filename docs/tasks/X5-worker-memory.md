# X5: Memory per worker process, QuickUMLS against Mantis Extractor

**Status:** Reduced to a first pass on 2026-12-21: Part B only, with peaks and no code change (see [Reduced scope](#reduced-scope-for-the-first-pass)). The rest of this file is the plan for a later, fuller version. Not part of the release plan.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine, which holds UMLS 2026AB and MIMIC-IV-Note 2.2). Two parts: A changes tool code and stops for review; B runs only after the maintainer has committed A.
**Notes:** write [notes/X5-worker-memory.md](../notes/X5-worker-memory.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R2.4, R12
- [decisions.md](../decisions.md): D4 (memory-mapped index shared between processes), D5
- [tools/mimic/README.md](../../tools/mimic/README.md): the harness, its rules, and why QuickUMLS needs one copy of its database per worker
- `run_job` and `process_memory` in [tools/mimic/run.py](../../tools/mimic/run.py)

## Reduced scope for the first pass

Decided by the maintainer on 2026-12-21. Where this section and the rest of the file differ, this section applies.

- **No Part A, no code change.** The run uses `run.py` as it is and reports **peaks**: `per_worker_peak_private`, `per_worker_peak_working_set` and the sampled totals in `sessions.json`. The per-worker peaks are the operating system's own peak counters (`GetProcessMemoryInfo`), so they are exact however often the tool samples. There is no `--memory-interval` option and no steady-state sampling. Peaks are also what has to be provisioned.
- **Worker counts:** 1, 4, 8 and 24 (X1's set), for both engines, on the probe sample. No `--base blank` series.
- **Inputs:** Mantis Extractor's UMLS index from the setup session (`target/m10a/mantis/umls-2026AB.mantis`). QuickUMLS's install from [X6](X6-index-build-comparison.md)'s build on the same night, copied 24 times under `target/x5/quickumls-copies`. The copies are deleted afterwards.
- **Results:** `tools/mimic/results/x5-worker-memory.md`, written by hand, and `x5-worker-memory.csv` for the figure. A short standard-library script under `target/x5/` makes the CSV from the runs' `sessions.json` and `config.json`, and the notes quote it. There's no `memory.py` and no `.json`. The columns are the ones listed for `memory.py` in Part A, with peaks in place of the steady-state values.
- **The .md file explains:**
  - that QuickUMLS's peak per worker falls as each worker matches fewer notes, so it depends on the text matched (give notes per worker beside it);
  - that summed working set counts Mantis Extractor's shared mapped index pages many times;
  - the ~830 MiB medspaCy pipeline baseline.
- **Checks:** as under Part B, except "each worker has at least 3 samples after warm-up", which needs Part A.
- **Night:** after X6 and X4's run 8, at the same commit (`dd71e2f`).

**Answers to the questions:**
1. No `--base blank` series.
2. The old `target/` folder is gone. Everything is rebuilt.
3. Run now, at `dd71e2f`.
4. Results go in `tools/mimic/results/` with an `x5-` prefix.

**Done when, for this pass:** the runs pass the checks; the two results files are written and pass `check_results.py` and `check_no_umls.py`; the AGENTS.md commands pass. The notes give actual times against estimates, deviations, the CSV script, and a draft commit message.

## Goal

Measure how much private memory each worker process uses when several processes match in parallel, for both engines. Mantis Extractor's workers share one memory-mapped index file (D4). QuickUMLS's workers each need their own copy of the database. A figure will compare the two.

## What the tools record today

`run.py scale` already runs both engines at several worker counts, and `--index-copies` gives each QuickUMLS worker its own copy. For every run, `run_job` samples each worker once a second with `GetProcessMemoryInfo` and writes to `sessions.json`:

- each worker's **peak** private bytes and **peak** working set (`per_worker_peak_private`, `per_worker_peak_working_set`);
- the largest **total** private bytes and working set over all workers at one sample (`max_total_private_sampled`, `max_total_working_set_sampled`).

The current values are sampled and summed, but then thrown away. The last batch's report from each worker also holds its current values, but only its peaks are kept.

**So it records peaks, not memory at steady state.** That matters for QuickUMLS. X1's committed runs ([quickumls-manifest.json](../../tools/mimic/results/quickumls-manifest.json), probe sample, version 0.0.1) show each worker's peak private memory falling as workers are added, because each worker matches fewer notes:

| Workers | QuickUMLS, peak private per worker | Mantis Extractor, peak private per worker | QuickUMLS, largest total private |
|---:|---:|---:|---:|
| 1 | 3,026 MiB | 857 MiB | 3,025 MiB |
| 4 | 2,452–2,481 MiB | 848–849 MiB | 9,871 MiB |
| 8 | 2,234–2,287 MiB | 844–846 MiB | 18,043 MiB |
| 24 | 1,949–2,041 MiB | 839–842 MiB | 47,982 MiB |

QuickUMLS's memory seems to grow with the text it has matched, so a single peak doesn't tell steady state apart from growth. Mantis Extractor's is flat, and nearly all of it is the medspaCy pipeline: opening the index adds about 4 to 11 MiB of private memory (M10a, M11).

The task therefore needs a small change (Part A) before the run (Part B). These X1 numbers are from 0.0.1, before the prefix filter, and are context only: Part B measures again.

## Part A: record memory at steady state (tool code only)

The smallest change, in `tools/mimic/` only. No library or CLI code changes.

1. **Keep the samples after warm-up,** in `run_job`'s `sample_memory`. A worker counts as warmed up once it has returned its first batch (`init_worker` has already matched the warm-up text three times by then). From then on, keep that worker's current private bytes and working set at each sample.
2. **A sampling interval option,** `--memory-interval` (seconds, default 1.0, so existing runs don't change). Mantis Extractor's 24-worker run on the probe sample lasts about 9 s, 4.8 s of it start-up, so 1 s gives too few samples. Part B uses 0.25.
3. **New fields in `sessions.json`,** under `memory_mib`, beside the existing peaks:
   - per worker, sorted like the peaks: private and working set at the first sample after warm-up, the median of the samples after warm-up, and the last sample;
   - the number of samples after warm-up for each worker;
   - for the totals over all workers: the median and the largest sum of current private bytes, and of working set, counting only samples where every worker has warmed up.

   Each worker's last batch report also holds its current values; use them as one more sample, so every worker has at least one. A worker with fewer than 3 samples is named in a warning on stderr.
4. **A small script, `tools/mimic/memory.py`,** using only the standard library. It reads the named runs' `sessions.json` and `config.json` and writes one table as JSON and CSV. Each row is one engine and worker count, with:
   - notes per worker;
   - private and working set per worker after warm-up, at the median and at the end (median, minimum and maximum over the workers);
   - the existing peaks;
   - the median and largest total private memory over all workers;
   - the index's size on disk (pointer and data file for Mantis Extractor, the install folder for QuickUMLS) and the wall time.

   Aggregates only: no PIDs, paths or identifiers. `check_results.py` must accept the output; if it doesn't, the change to `check_results.py` stays as small as possible and gets its own test.
5. **Tests,** in `tools/mimic/tests`, on the synthetic CSV and index the tests already use:
   - a scale run with 2 workers writes the new fields, with one value per worker, and the median after warm-up is no larger than the peak (Windows only; skipped elsewhere, where `process_memory` returns nothing);
   - off Windows, the new fields are empty and nothing fails;
   - `memory.py` writes the expected columns from hand-written `sessions.json` files, and `check_results.py` accepts its output.
6. **README:** a short "Memory per worker (X5)" section with the commands from Part B.

Run every command in [AGENTS.md](../../AGENTS.md), then **stop for the maintainer's review.** The maintainer commits Part A before Part B, so the results name a commit with no uncommitted changes.

Estimate: 1 to 2 hours, no timed runs.

## Part B: the measurement

### Setup (untimed, before the run)

- **The commit:** `git status` shows no changes under `crates/`, `python/`, `tools/mimic/`, the Cargo files, `pyproject.toml` or `uv.lock`. Build the release wheel from it and install it in `mantis-compare-p6`. Record the commit and the wheel's SHA-256.
- **Indexes,** UMLS 2026AB English, as in the other comparisons:
  - Mantis Extractor: `target/m10a/mantis/umls-2026AB.mantis`, built with the default settings, so with the prefix filter. Every index built before commit `0517a13` must be rebuilt, because that commit changed the magic bytes ([X4](X4-benchmark-reruns.md#what-changed-since-the-committed-results)). That takes about 2.5 minutes; record its size on disk (3,486 MiB in M11).
  - QuickUMLS: the M10a install `target/m10a/quickumls-index` (4,640 MiB in M11), reused if it is on the machine, otherwise built again (17–25 minutes, 15.6 GB peak). Then 24 copies under `target/x5/quickumls-copies`, about 108 GiB in all. **Check the free disk space first.**
- **Samples:** a separate work folder, `target/x5/mimic`, so these runs don't mix with X1's and M11's (whose run names they would share). Use `run.py prepare --work target/x5/mimic` and check that the probe sample's hashes equal the committed [manifest.json](../../tools/mimic/results/manifest.json).
- **The machine:** Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro. Nothing else heavy running; the maintainer closes other programs and pauses Windows Update before the night.

### Runs

The probe sample (1,000 discharge summaries and 1,000 radiology reports), the same notes for both engines. The medspaCy pipeline and settings are X1's, at Jaccard 0.9: window 5, minimum length 3, score overlap criteria, best match, lowercase index, QuickUMLS's 180 stopwords, `doc.ents`. One run at a time, from one driver script kept under `target/x5/` (git-ignored).

```console
I="--mantis-index target/m10a/mantis/umls-2026AB.mantis"
Q="--engine quickumls --quickumls-index target/m10a/quickumls-index --index-copies target/x5/quickumls-copies"
W="--work target/x5/mimic --sample probe --memory-interval 0.25"
python tools/mimic/run.py scale $I $W --workers 1 2 4 8 16 24
python tools/mimic/run.py scale $Q $W --workers 1 2 4 8 16 24
uv run python tools/mimic/memory.py --work target/x5/mimic --out tools/mimic/results/x5-worker-memory
```

| Run | Estimate | From |
|---|---:|---|
| Mantis Extractor, 1 to 24 workers | 2 to 3 minutes | M11: 34 s at 1 worker, 9 s at 24, plus start-up |
| QuickUMLS, 1 to 24 workers | about 40 minutes | M11: 935 s at 1 worker, 308 s at 4, 197 s at 8, 128 s at 24; 2 and 16 interpolated |
| Copying QuickUMLS's install 24 times | 10 to 20 minutes, untimed | 108 GiB |

Each run keeps the tool's time limit. Pass `--estimate` for each QuickUMLS run, so a run 1.5 times over its estimate is reported. All six QuickUMLS worker counts fit easily in one night; if that is not so, keep 1, 4, 8 and 24, which X1 ran.

### Checks

- At every worker count, the output digest equals the 1-worker digest for that engine. For Mantis Extractor, it also equals M11's for the probe sample. If QuickUMLS's digest changes with the worker count, its workers didn't each have their own copy: stop.
- Mentions equal M11's: Mantis Extractor 731,343 (discharge) and 85,968 (radiology); QuickUMLS 731,750 and 86,088.
- Each worker has at least 3 samples after warm-up.

### Results

- `tools/mimic/results/x5-worker-memory.json` and `.csv` from `memory.py`, for the figure.
- `tools/mimic/results/x5-worker-memory.md`, written by hand from them:
  - one table per engine, with private and resident (working set) memory per worker after warm-up, the total private memory over all workers, and the index size on disk;
  - the setup: commit, wheel SHA-256, commands, input versions (UMLS 2026AB English; MIMIC-IV-Note 2.2 and the files' SHA-256; Python, spaCy, medspaCy, medspacy_quickumls and pysimstring versions), machine, Windows build and date.
- **What the numbers mean,** said in the file:
  - Private memory belongs to one process. Summing it over workers gives real memory use.
  - Resident memory (working set) includes Mantis Extractor's mapped index pages, which all workers share, so a sum of resident memory over workers counts them many times. Say this next to every resident total, or give no such total.
  - Both engines' private memory includes the medspaCy pipeline. State that baseline (from Mantis Extractor's numbers and the index's own cost from M10a and M11), so a reader can see how much is the matcher's.
  - Whether QuickUMLS's memory still grows after warm-up, from its first and last samples. If it grows, say that its memory per worker depends on how much text each worker has matched, and give the notes per worker next to it.
- Aggregate numbers only. Run `check_results.py` and `tools/compare/check_no_umls.py --meta <META>` on the three files.
- Delete `target/x5/quickumls-copies` after the runs.

## Out of scope

- Library, CLI or Python package code, and any tool outside `tools/mimic/`.
- Changing what `run.py` already records, X1's and M11's committed results, or `report.py`.
- The Rust-only `retrieval-eval processes` measurement, other vocabularies and other thresholds.
- Updating the README, guides or other results with the new numbers.

## Done when

- Part A is reviewed and committed, and every command in AGENTS.md passes.
- Part B's runs pass the checks, and the three results files are written and pass both checkers.
- The notes give the actual times against the estimates, any deviation, and a draft commit message for each part (plain description, no attribution).

## Questions for the maintainer

1. **Pipeline.** The plan uses X1's medspaCy pipeline, so the numbers compare with the committed MIMIC results, but about 830 MiB per worker is the pipeline in both engines. A second series with `--base blank` (`spacy.blank("en")` and the component; `run.py` already supports it) would show the matcher's own memory more directly, for about 40 more minutes, nearly all QuickUMLS. Add it tonight, or leave it?
2. **Tonight's prerequisites.** This clone has no `target/` folder: the QuickUMLS install, the MIMIC samples and a Mantis Extractor index readable by the current code all have to be built or copied in, plus 108 GiB for QuickUMLS's copies. Is the old `target/` folder (from before the rename) on this machine, and may its QuickUMLS install be reused? See [X4's question 3](X4-benchmark-reruns.md#questions-for-the-maintainer).
3. **Version.** This measures the commit that includes Part A: version 0.0.3 plus the rename, which no tag names. If X4 later reruns everything at a tag, the Mantis Extractor half of this task takes 3 minutes to repeat there, but QuickUMLS would have to run again on the same night to keep the comparison on one night. Is that acceptable, or should X5 wait for X4's version?
4. **Where the results go.** The plan puts them in `tools/mimic/results/` with an `x5-` prefix, next to the MIMIC results they come from. Is that the place you want?
