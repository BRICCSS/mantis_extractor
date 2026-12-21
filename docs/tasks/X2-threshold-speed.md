# X2: Speed against the Jaccard threshold, Mantis Extractor and QuickUMLS

**Status:** Done (2026-12-13); notes in [notes/X2-threshold-speed.md](../notes/X2-threshold-speed.md). Not part of the release plan; nothing waits on it. Decisions at the end.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine, which holds MIMIC-IV-Note, MedMentions, the UMLS indexes and the saved M7 and X1 runs).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R8.6, R12
- [decisions.md](../decisions.md): D5
- [notes/X2-threshold-speed-proposal.md](../notes/X2-threshold-speed-proposal.md): why this is measured, what the existing numbers show, and the cost estimates
- [notes/X1-mimic-iv-throughput.md](../notes/X1-mimic-iv-throughput.md) and [tools/mimic/README.md](../../tools/mimic/README.md): the MIMIC harness and its rules
- [tools/accuracy/README.md](../../tools/accuracy/README.md) and the docstring of `tools/accuracy/run.py`: the MedMentions harness
- [tools/threshold-speed/README.md](../../tools/threshold-speed/README.md): the plotting script

## Goal

Measure how Mantis Extractor's speed advantage over QuickUMLS changes with the Jaccard threshold, at **7 thresholds: 0.70, 0.75, 0.80, 0.85, 0.90, 0.95 and 1.00**. Measure it on three corpora that separate document length from corpus and harness, using the smallest document samples that give each speedup to within ±5%. End with charts of speedup and of time per document against the threshold, and of speedup against document length.

The existing numbers ([proposal](../notes/X2-threshold-speed-proposal.md)) show the speedup rising from 3.2× at 0.7 to 5.1× at 1.0 on MedMentions abstracts. They also show 13× at 0.9 on MIMIC-IV, where long discharge summaries seem to drive the gap. This task measures both effects on one build, one machine and the same settings.

This is measurement only. It changes no library code.

## Constraints

- **MIMIC stays on the maintainer's machine**, under the PhysioNet data use agreement, as in X1. The folder comes from `MANTIS_EXTRACTOR_MIMIC_DIR` or `--mimic-dir`. No path from the maintainer's machine goes in code, results or notes.
- **UMLS files and indexes stay on the maintainer's machine** (D5). Use the M10a indexes: `target/m10a/mantis/umls-2026AB.mantis` and `target/m10a/quickumls-index`.
- **Never in committed files, logs or error messages** (R12): note or abstract text, matched strings, MIMIC identifiers (`note_id`, `subject_id`, `hadm_id`, ...), or CSV row positions. Per-document times stay under `target/x2/`, which git ignores.
- **Aggregate numbers only** in committed results: times, ratios, intervals, counts, slopes, and length buckets of at least 10 documents each. No per-document rows from MIMIC, not even without text.
- **Same machine for every number**, reported with CPU, RAM, OS and versions. The machine stays idle during timed runs.
- **Long runs:** every run has a time limit (30 minutes) and progress on stderr. Give an estimate for each step before starting it, and alert the maintainer as soon as a step passes 1.5× its estimate. If the whole measurement (step 3) is estimated at more than 3 hours, stop and report before starting.

## The three cells

| Cell | Documents | Harness | Environment |
|---|---|---|---|
| A | MedMentions abstracts (title and abstract, about 250 spaCy tokens) | `tools/accuracy/run.py`, matcher only, over the saved `en_core_web_sm` tokens, engines `quickumls` and `mantis` | `mantis-compare` (as M7) |
| B | MIMIC-IV radiology reports (about 250 tokens) | `tools/mimic/run.py`, the X1 medspaCy pipeline | `mantis-compare-p6` (as X1) |
| C | MIMIC-IV discharge summaries (about 2,600 tokens) | as B | as B |

Both engines run on the same documents in every cell (a paired design).

**Settings in every cell,** as M7 and X1: UMLS 2026AB, every semantic type (`--filter none` in cell A), window 5, minimum length 3, overlap criterion `score`, best match, syntax rules, lowercase index, `keep_uppercase` off, QuickUMLS's stopwords. Mantis Extractor uses its defaults for `stop_at_invalid_middle` and `rank_by_similarity` (no `--compat`), as in X1 (decision 3). `PYTHONHASHSEED=0`. Install a release wheel built from one commit in both environments, and record the commit.

**Timing:** one process per (cell, engine, threshold), with an untimed warm-up, the one worker pinned to logical CPU 2 (a P-core), as the X1 probe was. In cell A the timed quantity is the match time that `run.py` records per document. In cells B and C it is the component time per note (`comp_ns`). Totals use the same quantity for both engines.

## Steps

### 1. Tool changes

Each comes with offline tests on synthetic data (made-up text, `C9000001`-range concepts) in the tool's `tests/` folder.

1. **`tools/mimic/run.py`:**
   - Put the threshold in run names, so that runs at different thresholds don't overwrite each other. Keep the names of the existing X1 runs readable: `report` must still find them.
   - Add a sample named `threshold`: a subset of the existing probe sample drawn with seed 20261212, with the sizes step 2 picks (pass them as arguments). It must not read the full CSV files again.
   - Run it with one worker pinned to logical CPU 2, as `probe` does, at any `--threshold`.
2. **`tools/accuracy/run.py`:** nothing needed. `--thresholds` and `--count` (the first N documents, written under `--work/probe`) already exist. Use a separate `--work` folder under `target/x2/` with M7's saved parse copied into it, so the token digest matches M7's.
3. **New `tools/threshold-speed/pilot.py`** (step 2): reads the saved per-document times of both engines from the existing M7 runs (`target/m7/runs`, "same tokens" runs, all index, no filter) and X1 probe runs (`target/mimic/runs/probe-*`).
4. **New `tools/threshold-speed/collect.py`** (step 4): reads the new runs from both tools and pairs each document's two times. It writes the aggregate CSVs that `plot.py` reads, plus `manifest.json` and `summary.md`.
5. **`tools/threshold-speed/plot.py`:**
   - Optional `ci_low` and `ci_high` columns (the speedup's interval), drawn as whiskers on `speedup.svg`.
   - A third chart, `length.svg`: speedup against document length bucket, one line per threshold, from a separate CSV. At most three thresholds on that chart (0.70, 0.85, 1.00), to stay within the three-color limit.
   - Keep it standard library only, and drawing `existing.csv` exactly as now.

### 2. Pilot: choose the sample sizes (no new runs)

The quantity reported per threshold is the **speedup**: Σ QuickUMLS time / Σ Mantis Extractor time over the same documents.

- For each cell, take the saved paired times. Cell A uses M7 at 0.7 and at 0.9. Cells B and C use the X1 probe at 0.9, the only threshold X1 ran.
- For n = 50, 100, 150, 200, 300, 400, 600 and 800 (and up to 1,000 for B and C), draw 2,000 random subsets of n documents without replacement (seed 20261212). Compute the speedup of each subset.
- **Half-width at n** is half the 2.5–97.5 percentile range of those speedups, divided by the speedup over all saved documents.
- **Pick the smallest n with a half-width of at most 5%.** For cell A, use the larger n of 0.7 and 0.9. For B and C, multiply the chosen n by 1.25 and round up to a multiple of 50, because 0.7 wasn't measured there.
- **Cell A only:** also compute the speedup of the first n documents in saved order (what `--count` runs). If it falls outside the random subsets' 2.5–97.5 range, stop and report: `run.py` would then need a seeded random sample.
- From the chosen sizes and the per-threshold cost model in the proposal, estimate step 3's time. Write sizes and estimate to `target/x2/pilot.json`, and summarize them in the notes file. If the estimate is over 3 hours, stop and report.

The proposal's guess, to compare with: about 400 abstracts, 300 radiology reports, 150 discharge summaries; about 1 hour of QuickUMLS time.

### 3. Measure

- Every (cell, engine, threshold): 3 × 2 × 7 = 42 runs. Run them in an order shuffled with seed 20261212, so that drift over the session doesn't line up with threshold or engine.
- **Repeats:** after the 42 runs, run 0.70, 0.85 and 1.00 again for every cell and engine (18 runs). If any repeat's total time differs from the first by more than 2%, stop and report before writing results.
- **Same work:** record mentions per run. At every threshold the two engines' mention counts in a cell must be within 1% of each other. If not, stop and report.
- Use QuickUMLS's single install. Each run is one process with one worker, so the per-worker copies X1 needed aren't required.

### 4. Collect and chart

`collect.py` writes, per cell and threshold:
- total time per engine, documents, mean and median ms per document;
- the speedup, with a 95% bootstrap interval: 2,000 resamples of documents, pairs kept together, seed 20261212;
- the median per-document speedup;
- mention counts per engine.

Per cell:
- **Trend:** the slope of log(speedup) against the threshold, by least squares over the 7 thresholds. Give its 95% bootstrap interval by resampling documents and refitting. Also give each step's ratio S(t + 0.05) / S(t).
- **Length:** the speedup by spaCy-token bucket (under 250, 250–1k, 1k–2.5k, 2.5k–5k, over 5k; the same buckets as X1) at 0.70, 0.85 and 1.00, over all three cells. Leave out buckets with fewer than 10 documents and say which were left out.

Charts, from `plot.py`, in `tools/threshold-speed/results/x2/`: `speedup.svg` (three cells, with intervals), `times.svg` (three cells, both engines), `length.svg`. Render each one and look at it for label collisions before finishing. Leave `existing.csv` and the charts in `results/` as they are, because the proposal links to them.

## Results

Committed, in `tools/threshold-speed/results/x2/`:

| File | What it is |
|---|---|
| `speedup.csv` | One row per cell and threshold, in `plot.py`'s format plus the interval, mention and median columns |
| `length.csv` | Speedup by length bucket and threshold, with the document count per bucket |
| `manifest.json` | Every committed number, plus the setup: machine, OS, both environments' Python, spaCy, medspaCy, QuickUMLS and pysimstring versions, the commit, index file sizes and SHA-256, pilot sizes, seeds, run order, start and end times (UTC) |
| `summary.md` | The tables and charts, for reading: speedup per threshold per cell, slopes, step ratios, length table, repeats |
| `speedup.svg`, `times.svg`, `length.svg` | The charts |

Run `tools/mimic/check_results.py`, or an equivalent check added to `collect.py`, against `results/x2/` before finishing. It must fail on identifier-like keys, text columns, local paths, and buckets under 10 documents.

Local only, under `target/x2/`: per-document times, pilot output, logs.

## Tests

- `uv run pytest tools/mimic/tests` (updated for the run-name and sample changes) and `uv run pytest tools/threshold-speed/tests` (new: pilot sizes on synthetic times with a known answer, pairing, bootstrap determinism under a seed, slope sign, bucket minimum, and `plot.py` drawing a CSV with and without intervals).
- No library code changes, so the nine AGENTS.md commands should still pass unchanged.

## Allowed dependencies

None new. The Python standard library (`random`, `statistics`, `csv`, `json`, `math`) and the two existing conda environments as they are. No numpy, scipy or matplotlib in the uv environment. If something else seems needed, stop and write the question.

## Out of scope

- Thresholds below 0.70 (decision 1).
- Explaining QuickUMLS's fixed cost: candidate counts, retrieval profiles, the F + V(t) fit (decision 2).
- Measures other than Jaccard, parallel workers, other corpora or machines, accuracy scores.
- Any change to the core, bindings, CLI or spaCy component.
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `docs/plan.md`, `AGENTS.md`, CI or `pyproject.toml`.
- Any git commit, push or branch.

## Done when

- Steps 1–4 are done, or the notes file says which step stopped and why.
- The results check passes on `tools/threshold-speed/results/x2/`.
- The tool tests and the nine AGENTS.md commands pass.

## Notes file

Write `docs/notes/X2-threshold-speed.md` with these sections: **Summary** (does the speedup rise with the threshold in each cell; how much of the MIMIC gap length explains), **Setup**, **Pilot**, **Measurements**, **Trend**, **Length**, **Repeats and same work**, **Deviations** (check `git diff` against this file), **Questions**, **Suggested next steps**. Then stop.

## Decisions (2026-12-12, maintainer)

1. **Thresholds 0.70–1.00 in steps of 0.05.** 0.60 and 0.65 are left out because they're unlikely to be used in practice.
2. **No mechanism measurements.** The main question (is there a trend, and where does the 10× come from) is what matters; why QuickUMLS's floor is high is not needed.

Proposed when the task was written, for the maintainer to confirm before assigning:

3. **Mantis Extractor's default options**, not `--compat`, in every cell: that is what users get, and what X1 measured. Mention counts must still agree within 1% (step 3).
4. **Committed results are aggregates only**, with the X1 rules for MIMIC; length is reported in buckets of at least 10 documents.

## Citations

Results that use MIMIC cite MIMIC-IV-Note and PhysioNet as [tools/mimic/README.md](../../tools/mimic/README.md#citations) does, and name the UMLS release (2026AB) and the UMLS license.
