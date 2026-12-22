# X4: Rerun the benchmarks on one version and one machine

**Status:** Reduced to a first pass on 2026-12-21: only run 8 is measured (see [Reduced scope](#reduced-scope-for-the-first-pass)). The rest of this file is the plan for a later full rerun. Not part of the release plan.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's i9-12900K machine, which holds UMLS 2026AB and MIMIC-IV-Note 2.2).
**Notes:** write [notes/X4-benchmark-reruns.md](../notes/X4-benchmark-reruns.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R8.6, R12
- [decisions.md](../decisions.md): D5, D12 (items 4 to 6), D13
- [notes/M11-prefix-filter.md](../notes/M11-prefix-filter.md), Part D: the last time most of these runs were repeated, and what went wrong
- The README of each tool used: [threshold-speed](../../tools/threshold-speed/README.md), [accuracy](../../tools/accuracy/README.md), [compare](../../tools/compare/README.md), [retrieval-eval](../../tools/retrieval-eval/README.md), [mimic](../../tools/mimic/README.md), [geonames](../../tools/geonames/README.md)

## Reduced scope for the first pass

Decided by the maintainer on 2026-12-21. Where this section and the rest of the file differ, this section applies. The rest stays as the plan for a later full rerun.

**Version:** the current commit, `dd71e2f` (0.0.3 plus the rename), with no tag (question 1).

**Measured:** run 8 (GeoNames) only, on one night together with [X6](X6-index-build-comparison.md) (one pair of builds) and [X5](X5-worker-memory.md) (peaks only). The night has one reference probe at the start of its timed runs and one at the end.

**Dropped, and what is cited instead:**

| Run | Decision |
|---|---|
| 1. Threshold-speed | Dropped. `pilot.py` reads saved M7 and X1 runs, which were deleted with the old `target/` folder. |
| 2. Accuracy | Dropped for now; may come back later. |
| 3. Agreement at 0.9 | Cite [umls-2026AB-agreement-j0.9.md](../../tools/compare/results/umls-2026AB-agreement-j0.9.md). M11 reproduced it line for line with the prefix filter ([spacy-m11.md](../../tools/compare/results/spacy-m11.md#agreement-with-quickumls)). |
| 4. spaCy component timing | Cite [spacy-m11.md](../../tools/compare/results/spacy-m11.md). |
| 5. Parallel scaling | Cite the threads tables in [retrieval-eval/results/m11.md](../../tools/retrieval-eval/results/m11.md#threads) (0.9, with the filter, median of three). `parallel.md` and `python-threads.md` (0.7, before the filter) are superseded and not cited. |
| 6. QuickUMLS on synthetic vocabularies | Dropped. |
| 7. MIMIC-IV-Note | Cite [mimic/results/m11.md](../../tools/mimic/results/m11.md) and [summary.md](../../tools/mimic/results/summary.md). |

The cited M11 files say they were measured with "uncommitted changes". Those changes are commit `13fc6ac`. Since then, the library has changed only by the rename (`0517a13`).

**Setup:** the old `target/` folder and conda environments were deleted after the rename, so a separate setup session builds everything fresh and records it in `target/setup/setup.md`. The QuickUMLS install comes from X6's build.

**Answers to the questions:**
1. Run now, at `dd71e2f`.
2. Keep the paths that have no milestone in their names, and write the three M11-named results under X4 names. For this pass only run 8 writes a result, over `tools/geonames/results/benchmark.md` and `benchmark.json`.
3. The old `target/` folder is gone. Everything is rebuilt.
4. Option (b), converting under `target/x4/`, if parallel scaling is ever rerun. Not needed for this pass.
5. Option (a), letting `report` replace X1's files, with no QuickUMLS probe comparison, since X5 measures that. Not needed for this pass.
6. The median of three runs is enough.
7. Continue even when a repeat differs by more than 5%, and report it for the maintainer to decide.

**Done when, for this pass:** run 8 is measured, checked and written with the record listed under "Rules for every run"; `check_no_umls.py` passes where it applies; the AGENTS.md commands pass. The notes list what was dropped and cited, the two reference probes, the places that quote replaced numbers, and a draft commit message.

## Goal

Every number a paper will report should come from one version of the code, measured on one machine. Today the committed results come from 0.0.1 to 0.0.3. Some were built from uncommitted changes, and some used older settings:

| # | Result replaced | Measured with |
|---|---|---|
| 1 | [threshold-speed/results/m11/](../../tools/threshold-speed/results/m11/summary.md) (`summary.md`, `builds.csv`, `manifest.json`) | 0.0.3, `dcd29df` plus uncommitted changes |
| 2 | [accuracy/results/medmentions-umls-2026AB.md](../../tools/accuracy/results/medmentions-umls-2026AB.md) | M7 on 0.0.1 (`84c2416`); M7a and M11 sections on later code |
| 3 | [compare/results/umls-2026AB-agreement-j0.9.md](../../tools/compare/results/umls-2026AB-agreement-j0.9.md) | the M10b change on `44074be`, before the prefix filter |
| 4 | [compare/results/spacy-m11.md](../../tools/compare/results/spacy-m11.md) | 0.0.3 plus uncommitted changes |
| 5 | [retrieval-eval/results/parallel.md](../../tools/retrieval-eval/results/parallel.md), [python-threads.md](../../tools/retrieval-eval/results/python-threads.md) | M8 code, Jaccard 0.7, before the filter |
| 6 | [retrieval-eval/results/quickumls.md](../../tools/retrieval-eval/results/quickumls.md) | M8 code, Jaccard 0.7, before the filter |
| 7 | [mimic/results/m11.md](../../tools/mimic/results/m11.md) | 0.0.3 plus uncommitted changes |
| 8 | [geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md), `benchmark.json` | 0.0.1 (`84c2416`), before the filter, on an i7-13620H laptop |

This task is measurement only: no library, CLI or tool code changes. Anything that needs a code change is a question at the end.

## What changed since the committed results

- **Every index must be rebuilt.** Commit `0517a13` (the rename) changed the index magic bytes from `\x89SMO\r\n\x1a\n` to `\x89MANTIS\n`, so current code can't open any index built before it. This covers the UMLS indexes from M10a and M7, the synthetic vocabularies and GeoNames. QuickUMLS's installs are in QuickUMLS's own format and aren't affected.
- **The version is still 0.0.3**, but the code is no longer `v0.0.3`: the tag is at `4f0064b`, and the rename came after it. See question 1.
- **Names changed.** The conda environments are now `mantis-compare` and `mantis-compare-p6` (they were `smo-compare` and `smo-compare-p6`), the package is `mantis_extractor` and work folders use `mantis`. Saved runs and folders from before the rename use the old names.
- **This clone has no `target/` folder and no downloaded data** (`tools/medmentions/data`, `tools/geonames/data`). Every work folder the tools expect has to be regenerated or copied in (question 3).
- **Matching code hasn't changed since M11's measurements,** apart from the names. Results should equal M11's, and the checks below test that.

## Rules for every run

- **Machine:** Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro. Both engines run on it, on the same night wherever a result compares them.
- **One timed run at a time on an idle machine.** Before a night, the maintainer closes other programs, pauses Windows Update, turns off sleep and keeps the same power plan as before. Runs go in sequence from one driver script, kept under `target/x4/` (git-ignored) and quoted in the notes. `measure.py run --wait-idle` (threshold-speed) waits for an idle CPU before each run.
- **Pinning as each tool already does it:** `--affinity 4` (logical CPU 2, a performance core) for one-core runs; the scaling runs aren't pinned.
- **Settings:** Jaccard 0.9 and indexes with the prefix filter (the defaults), except where a tool's comparison covers a range: threshold-speed (0.70 to 1.00 in steps of 0.05) and accuracy (0.7, 0.8, 0.9, 1.0). Other settings stay as each tool's README gives them, so the results compare with the committed ones.
- **A clean, recorded build.** Before building anything, `git status` shows no changes under `crates/`, `python/`, `Cargo.toml`, `Cargo.lock`, `pyproject.toml` or `uv.lock`. Build the release wheel and the release CLI once from that commit. Install the same wheel in both conda environments and record its SHA-256. If anything under those paths changes during the task, stop.
- **Each result file records:**
  - the commit (full hash) and tag, if any, and the wheel's SHA-256;
  - the commands, as run;
  - the input versions: UMLS 2026AB (English rows), MedMentions (the commit `fetch.py` pins), MIMIC-IV-Note 2.2 (the files' SHA-256, as `run.py prepare` records them), GeoNames (download dates and SHA-256) and GeoVirus (its pinned commit);
  - the software: Python, spaCy and model versions, medspaCy, medspacy_quickumls (QuickUMLS) and pysimstring, rustc;
  - the machine (CPU, RAM, Windows build) and the date of each night.
- **A reference probe each night.** At the start and end of each night, run `retrieval-eval profile-loop` on the UMLS index (50 abstracts, Jaccard 0.9, 30 s, pinned to logical CPU 2) and record its time per abstract in the notes. M11 found the machine 25–45% slower on one night than on others; the probe shows whether two nights compare.
- **Aggregate numbers only,** as each tool already enforces. Before staging any results file that comes from UMLS, run `tools/compare/check_no_umls.py --meta <META>` on it. For MIMIC, also run `tools/mimic/check_results.py`.
- **Figures.** Where a committed Markdown table will become a figure (threshold-speed, accuracy and parallel scaling), the result also goes into CSV or JSON. Threshold-speed already writes `builds.csv` and `manifest.json`, and accuracy writes `scores.json`. Parallel scaling writes Markdown only (question 4).
- **Time limits.** Every run keeps its tool's limit (below). Write an alert to the log as soon as a run passes 1.5 times its estimate. No night goes over 8 hours; if one would, stop and report.

## Before the first night (untimed)

None of this is timed, and none of it happens on a measurement night.

1. **Environments.** The two conda environments from [tools/compare](../../tools/compare/README.md), with NLTK's stopwords in each. Record their package versions. If the old `smo-compare` environments are reused under their old names, record that too (question 3).
2. **Builds.** `cargo build --release -p mantis-extractor-cli`, `cargo build --release` in `tools/retrieval-eval`, the release wheel (`uv run --no-sync maturin build --release --locked`) installed in both environments, and `uv sync`.
3. **Data.** `python tools/medmentions/fetch.py`. `python tools/geonames/fetch.py --all` and `python tools/geonames/synthtext.py tools/geonames/data/cities500.txt` (this is the only step that uses the network, apart from the MedMentions fetch). `python tools/mimic/run.py prepare`, then check that the sample hashes equal the committed [manifest.json](../../tools/mimic/results/manifest.json).
4. **UMLS indexes,** each wrapped in `measure_command.py`:
   - Mantis Extractor, all English sources: `target/m10a/mantis/umls-2026AB.mantis` (about 2.5 minutes; 140–148 s in M11).
   - Mantis Extractor, st21pv's sources (accuracy step 2): about 1 minute.
   - QuickUMLS, both installs: reused if question 3 allows it, otherwise rebuilt (17–25 minutes and 15.6 GB for all sources, 10 minutes for st21pv's sources).
5. **Synthetic vocabularies** (`retrieval-eval rrf` and `build`): 10,000 and 100,000 terms for run 4, 1,000,000 for run 5, and 100,000 and 1,000,000 for run 6. Each takes under a minute (12 s for 1,000,000 in M8).
6. **Saved runs and samples** that runs 1 and 2 read: accuracy step 1 (`map_cuis.py`, about 25 s) and step 3 (`run.py parse`, about 1 minute), threshold-speed's `pilot.py` and `measure.py prepare`, and `mimic/run.py threshold-sample`. `pilot.py` reads saved M7 and X1 runs, so it needs question 3's answer.

## The runs

Estimates come from the most recent run of each, mostly M11's (2026-12-19 and 2026-12-20). Mantis Extractor's times should be about the same as then, because matching hasn't changed since M11, and QuickUMLS's should be unchanged.

### 1. Threshold-speed: one core against QuickUMLS

`measure.py run --series builds` with one build (the clean wheel), as M11 did. It covers all three cells (A: 400 MedMentions abstracts, B: 750 MIMIC-IV radiology reports, C: 250 discharge summaries), every threshold from 0.70 to 1.00, both engines, in one shuffled order, plus the 18 repeats. Use `--wait-idle`. Then `collect.py builds --builds <name> --task X4`, writing `summary.md`, `builds.csv` and `manifest.json`, and the build's own X2-format report with `speedup.csv` and the charts. M11's summary links to that report (`lib/summary.md`), but it was never committed.

- **Estimate: about 2 hours.** QuickUMLS's match time in M11 sums to about 45 minutes over the 21 cells, plus about 21 minutes for its repeats. Mantis Extractor's is under 2 minutes. Process start-up takes the rest. Time limit: 45 minutes per run (the tool's default).
- **Check:** mention counts per cell equal M11's [manifest.json](../../tools/threshold-speed/results/m11/manifest.json). `collect.py` stops if a repeat differs by more than 2%. In M11, two repeats differed by 3.6% and 3.8%, and the results were written with `--force` (question 7).

### 2. Accuracy: MedMentions, both engines

Steps 1 to 6 of the [accuracy README](../../tools/accuracy/README.md#reproduce): the 10 configurations (both engines on the same spaCy tokens, the `--compat` runs and the built-in tokenizer), each at 0.7, 0.8, 0.9 and 1.0, so 40 runs, each pinned with `--affinity 4` and `--budget 3600`. Then `score.py`, `differences.py` and `check_no_umls.py`.

- **Write the results file again from `scores.md`,** in the committed file's structure: setup, CUI mapping, accuracy tables and speed. The M7a and M11 sections become history: say in one line what each one measured, and point to git for the old numbers. Copy `scores.json` to `tools/accuracy/results/` as a committed result, after checking that it holds only aggregates.
- **Estimate: 2.5 to 3 hours.** In M11, QuickUMLS's match time summed to about 97 minutes over its 12 runs (M7's QuickUMLS runs took 1 hour 54 minutes in all). Mantis Extractor's 28 runs summed to about 8 minutes of matching, and each run spends about a minute loading the saved Docs and the index.
- **Check:** every score equals the committed tables (M7a's for the default options, M7's for `--compat` and QuickUMLS). If the old saved runs are available, the match groups also equal them in all 4,392 documents, as M11 checked. A difference stops the run.

### 3. Agreement with QuickUMLS at 0.9

`agreement_umls.py run` for both engines with `--threshold 0.9 --count 1000 --budget 3600`, then `compare`, as in the [compare README](../../tools/compare/README.md#real-umls-m10a).

- **Estimate: about 10 minutes** (QuickUMLS 82 s, Mantis Extractor 22 s in M10b, plus parsing and loading).
- **Check:** the same report as M10b's, line for line, as in M11. A difference stops the night, because it means the rebuilt index or the wheel doesn't give the same results.

### 4. spaCy component timing at 0.9

`time_spacy.py --threshold 0.9`, the same series as [spacy-m11.md](../../tools/compare/results/spacy-m11.md):
- on UMLS (500 MedMentions documents): P7 `pipeline --base sm` and `split` in `mantis-compare`, P6 `pipeline --base rush-context` in `mantis-compare-p6`, and `batches` on 2,000 documents;
- on the synthetic vocabularies of 10,000 and 100,000 terms: P7, P9 (`split`) and `memory` in `mantis-compare`, and P6 in `mantis-compare-p6`.

Keep each run's JSON lines output beside the Markdown file.

- **Estimate: about 1 hour.** At 0.7 in M10a, the UMLS series took 6, 8, 3 and 47 minutes. M10b found 0.9 took a fifth of that or less, and M11's batches took about 10 s per batch size. Building the synthetic QuickUMLS indexes under `target/time-m6` adds a few minutes.
- **Check:** entity counts equal M11's (UMLS: 54,033 and 54,014 in P7, 51,171 and 51,148 in P6).

### 5. Parallel scaling at 0.9

`retrieval-eval threads` and `processes` with `--threshold 0.9`, and `python_threads.py <index> 0.9`:
- on the synthetic 1,000,000-term vocabulary, as before;
- on the UMLS 2026AB English index: `threads` and `processes` (M11 ran only `threads` on UMLS), and `python_threads.py`.

Run each three times and report the median and the range. M11 found that unpinned single-thread rates vary by up to 34% between runs (question 6). The results go in Markdown, and in CSV or JSON (question 4).

- **Estimate: 30 to 45 minutes.** Each series is a few minutes, three times, on two vocabularies.
- **Check:** each tool already compares every thread's and process's results with one thread's by digest.

### 6. QuickUMLS against Mantis Extractor on synthetic vocabularies (lower priority)

M8 step 5: `quickumls_timing.py` with `--grid m8-0.9`, both engines, on the 100,000- and 1,000,000-term vocabularies: index size, memory and speed.

- **Estimate: 15 to 20 minutes.** QuickUMLS's install took 11 s and 107 s in M8, and each engine matches 50 abstracts and 4 long documents per vocabulary. Time limit: `--budget 600`.
- Runs last, so it is the one dropped if a night runs short.

### 7. MIMIC-IV-Note: the full run and scaling

In `mantis-compare-p6`, as in the [mimic README](../../tools/mimic/README.md#reproduce):
- `run.py full --workers 24 --estimate 1536`;
- `run.py scale --workers 1 2 4 8 16 24`, with two runs at 1 worker and three at 24, as in M11;
- `run.py report`, then `check_results.py`.

`report` rewrites X1's `manifest.json`, `quickumls-manifest.json`, `semtypes.tsv` and `concepts.tsv.gz` (question 5).

**The new report stands on its own.** The paper shouldn't need [summary.md](../../tools/mimic/results/summary.md), so the report gives the corpus totals itself: notes per file and in all, characters, spaCy tokens and concept mentions, with distinct CUI and semantic-type counts. It contains no preferred names, no semantic-type names and no other UMLS strings, only counts (and CUI or TUI codes if a number needs one). Run `check_no_umls.py` and `check_results.py` on it.

- **Estimate: 1 to 1.5 hours.** The full run took 25.6 minutes in M11, and the scaling runs about 20 minutes with the repeats. `report` reads MRCONSO for the preferred names in the concept table, which takes a few minutes. The QuickUMLS probe comparison would add about 30 minutes, and needs 24 copies of its install, about 108 GiB of disk (question 5).
- **Check:** the output hash of the full run equals X1's (`e18175f06f787504…`), and the scaling sample's equals `bb3d2bedaa17ea40…` at every worker count. A difference stops the run.

### 8. GeoNames

`uv run python tools/geonames/bench.py`, with the data from `fetch.py --all` and `synthtext.py` (prepared before the night). This is the first GeoNames benchmark on this machine and with the prefix filter.

- **Estimate: about 20 to 30 minutes.** In M9 the four builds took about 4.5 minutes, allCountries' count check about 1 minute, and the slowest matching cell 12.6 s, plus one warm pass per cell. The filter makes the builds somewhat longer.
- **Check:** each index's concept count equals the independent count, as `bench.py` already checks. Group counts won't equal M9's, because GeoNames changes every day and the download is new.

## Order and nights

Two nights, each a little over half the 8-hour limit:

| Night | Order | Estimate | Why together |
|---|---|---:|---|
| 1 | probe, **3**, **1**, **2**, probe | 5 to 5.5 h | All three compare both engines on MedMentions and UMLS with the same indexes, so QuickUMLS and Mantis Extractor run on the same night. Run 3 goes first: it is the quickest check that the rebuilt index and the wheel give M11's results. |
| 2 | probe, **7**, **4**, **5**, **8**, **6**, probe | 3 to 3.5 h | Run 7 goes first, while the machine is fresh, and its hash check is the second correctness gate. Runs 4 and 5 compare both engines, or one engine with itself, within the run. 8 has one engine. 6 is the lowest priority and goes last. |

- **If a night must be split,** keep each run whole, and keep the QuickUMLS and Mantis Extractor halves of a comparison on the same night.
- **Run 2 can move to its own night** if night 1 runs long. Its QuickUMLS and Mantis Extractor runs then go together on that night.

## Out of scope

- Changing any library, CLI or tool code, or `pyproject.toml`, the workspace `Cargo.toml` or CI.
- New benchmarks or settings that the committed results don't have, apart from `processes` and `python_threads.py` on UMLS (run 5), which the maintainer asked for.
- The X2, X3, M10a and M10b results other than those replaced above, the 10,000,000-term `large` run and the cold-cache runs.
- Updating the README, the guides, `docs/decisions.md` (D12 item 6 still gives X2's speed gain) or links in other notes to the new numbers. List in the notes every place that quotes a replaced number, for the maintainer.
- The paper, which lives in its own repository.

## Done when

- Every run above (6 if time allowed) is measured, checked and written, with the record listed under "Rules for every run".
- The correctness checks pass: the agreement report, the accuracy scores and the MIMIC hashes equal the committed ones.
- `check_no_umls.py` and `check_results.py` pass on every new results file, and the commands in [AGENTS.md](../../AGENTS.md) pass (nothing under `crates/` or `python/` changed).
- The notes give, for each run: the estimate and the actual time, deviations, both nights' reference probes, and the places that quote replaced numbers. They end with a draft commit message (plain description, no attribution).

## Questions for the maintainer

These need an answer before the task is assigned. Questions 4 and 5, and possibly 6, ask for a code change, which this task doesn't plan; each would need its own small task first.

1. **When, and at which version?** The rerun measures the commit it is built from. M12 (the bundled sample index) and M13 (index versioning, which may change the header) are both due before the release. If the paper should report the released version, run after M13, at a new tag (0.0.4, or whatever M13 sets). Running now measures 0.0.3 plus the rename, which no tag names, and the indexes would need rebuilding again after M13.
2. **Same paths or new names?** Writing the new results over the old paths keeps every link working, and git keeps the old numbers. But three of them are named after M11 (`threshold-speed/results/m11/`, `mimic/results/m11.md`, `compare/results/spacy-m11.md`). Suggestion: keep the paths that have no milestone in their names, write the three M11 ones under X4 names, and delete the M11 files in the same change. Updating the links to them is left to the maintainer (out of scope).
3. **Old work folders.** Is the pre-rename `target/` folder still on the machine (in the old clone), and may it be used?
   - **QuickUMLS installs** (`target/m10a/quickumls-index` and `target/m7/quickumls-st21pv-sources`): reusing them saves about 35 minutes of setup and keeps the installs that every committed QuickUMLS number came from. Their SHA-256 would be recorded.
   - **Saved M7 and X1 runs:** `pilot.py` reads them, and the accuracy check can compare groups with them. Their file names use the old engine name, so they'd need copying under the new names into `target/` (never committed).
   - **The old conda environments**, under their old names, which would keep the package versions of the committed results. New environments from `environment.yml` may resolve to different versions.
   - **MIMIC samples:** `prepare` draws them again from the same seed, and their hashes are checked against the committed manifest, so they don't need copying.
4. **CSV or JSON for parallel scaling needs a code change.** `retrieval-eval threads` and `processes` and `python_threads.py` write Markdown only. Options: (a) a small task before X4 adds a `--json` output to the three; (b) this task's agent converts the Markdown tables to CSV with a script under `target/x4/`, which isn't the tool's own output. Suggestion: (a), since a figure will be drawn from them.
5. **MIMIC outputs.** `run.py report` writes to `tools/mimic/results/` with no option for another folder. It replaces X1's `manifest.json`, `quickumls-manifest.json`, `semtypes.tsv` and `concepts.tsv.gz`, which X1's `summary.md` cites. If the hash check passes, the concept tables are identical, but the timing fields in `manifest.json` change. Options: (a) let it replace them, and note in `summary.md` that its timings are X1's; (b) a small task adds an output-folder option first. Also: should the new report keep a QuickUMLS comparison on the probe sample (about 30 minutes, 108 GiB of disk for the copies), or leave that to run 1's cells B and C?
6. **Unpinned threads.** M11 found single-thread rates varying by up to 34%, which skews every speedup in a scaling table. This task plans three runs of each and reports the median and range, with no code change. Pinning each thread to its own core would need one. Is the median enough for the paper?
7. **When repeats disagree.** `collect.py` stops if a repeat differs by more than 2%. M11 used `--force` at 3.6% and 3.8%. May the agent use `--force` up to 5% and report it, as M11 did, or should such a run be repeated instead?
