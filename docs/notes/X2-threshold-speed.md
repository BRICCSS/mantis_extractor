# X2 notes: speed against the Jaccard threshold

Task: [docs/tasks/X2-threshold-speed.md](../tasks/X2-threshold-speed.md). Proposal: [X2-threshold-speed-proposal.md](X2-threshold-speed-proposal.md). Results: [tools/threshold-speed/results/x2/summary.md](../../tools/threshold-speed/results/x2/summary.md), with every number in `manifest.json` beside it.

Steps 1–4 are done. Step 3 hit two of the task's stop rules: a mention-count gap over 1% at 0.70–0.80, and two short repeats over 2%. The maintainer accepted both on 2026-12-13 (see **Repeats and same work**), and the results were then written with `collect.py --force`, which lists both in `summary.md`. At the maintainer's request, a second Mantis Extractor series with `--compat` was then run (see **Compat series**); it agrees with QuickUMLS's mention counts within 0.21% everywhere.

## Summary

![Speedup against threshold](../../tools/threshold-speed/results/x2/speedup.svg)

**The speedup rises with the threshold in every cell.** In each cell the slope of log(speedup) against the threshold has a 95% interval well above zero:

| Cell | 0.70 | 0.85 | 1.00 | Rise, 0.70 → 1.00 | Factor per 0.05 (95% interval) |
|---|---:|---:|---:|---:|---:|
| A: MedMentions abstracts, 400 | 3.22× | 3.84× | 5.22× | 1.6× | 1.08 (1.07–1.09) |
| B: MIMIC-IV radiology reports, 750 | 3.68× | 4.96× | 9.30× | 2.5× | 1.18 (1.17–1.19) |
| C: MIMIC-IV discharge summaries, 250 | 6.77× | 14.82× | 34.17× | 5.0× | 1.34 (1.33–1.34) |

The rise is steady on abstracts (5–13% per step) and steepest on discharge summaries (22–43% per step up to 0.95). The curves flatten from 0.95 to 1.00 in B and C (×1.12 and ×1.14, after ×1.35 and ×1.43), as the proposal's fixed-cost model predicts. QuickUMLS barely speeds up past 0.9 on discharge summaries (838 → 774 ms per note), while Mantis Extractor keeps halving (40 → 23 ms).

**Length explains most of the MIMIC gap, and its share depends on the threshold.** B and C share a corpus and harness and differ mainly in length; A and B are about the same length but differ in corpus and harness. Splitting the log of the gap between discharge summaries and abstracts (C / A) into C / B and B / A:

| Threshold | C / A | C / B (length) | B / A (corpus and harness) | Length's share of log(C / A) |
|---:|---:|---:|---:|---:|
| 0.70 | 2.10× | 1.84× | 1.14× | 82% |
| 0.85 | 3.86× | 2.99× | 1.29× | 81% |
| 0.90 | 4.92× | 3.40× | 1.45× | 77% |
| 1.00 | 6.55× | 3.67× | 1.78× | 69% |

So length accounts for roughly 70–80% of it, and the rest grows with the threshold. Within cells the same direction holds: in C, notes of 2.5k–5k tokens give 38.8× at 1.00 against 24.7× for 1k–2.5k; in B, 250–1k tokens give 9.5× against 6.7× under 250. At 0.70, radiology reports (3.68×) track abstracts (3.22×), as hypothesis H2 expected. At high thresholds they don't (9.30× against 5.22× at 1.00), so the corpus and harness matter there too. Possible reasons, not measured: radiology reports have a long tail of length (mean QuickUMLS time 1.6× its median), and cell B times the whole medspaCy component while cell A times the matcher alone.

These speedups are larger than X1's at 0.9 (B 6.16× against 4.6×, C 20.95× against 14.9×) because X2 times the component only (`comp_ns`), as the task says, while X1's figures were wall time, including the tokenizer, which both engines share.

**With `--compat` the shape is the same, and the speedups are 4–24% lower.** Mantis Extractor with QuickUMLS's span and entry-order rules does the same work as QuickUMLS (mentions within 0.21%) and is 5–32% slower than with its defaults, most on discharge summaries. The speedup still rises with the threshold in every cell: 2.88× → 4.50× on abstracts, 3.17× → 7.73× on radiology reports, 5.43× → 25.92× on discharge summaries. When quoting a like-for-like figure, use these; the default-options numbers are what users get.

## Setup

- **Machine:** 12th Gen Intel Core i9-12900K (16 cores, 24 logical CPUs), 127.8 GiB RAM, Windows 11 Pro build 26300. Every run used one worker pinned to logical CPU 2 (a P-core), on an otherwise idle machine (load 0% before starting, no other heavy process).
- **Build:** commit `45b2751` (the working tree differed only in `tools/` and `docs/notes/`). The release wheel `mantis_extractor-0.0.1-cp311-abi3-win_amd64.whl` (SHA-256 `56b1b476…3dc8`) was rebuilt (cargo found nothing to recompile) and installed into both environments with `pip install --no-deps --force-reinstall`.
- **Environments:** `mantis-compare` (cell A): Python 3.11.9, spaCy 3.8.7, en_core_web_sm 3.8.0, QuickUMLS 3.2 (the `medspacy_quickumls` distribution), pysimstring 1.3.0, nltk 3.10.4. `mantis-compare-p6` (cells B and C): Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1, QuickUMLS 3.2, pysimstring 1.3.0, nltk 3.10.4.
- **Indexes:** M10a's `target/m10a/mantis/umls-2026AB.mantis` and `target/m10a/quickumls-index`, UMLS 2026AB. Sizes and hashes per file are in `target/x2/setup.json`; the manifest has a summary per index.
- **Settings:** as the task: every semantic type, window 5, minimum length 3, overlap criterion `score`, best match, syntax rules, lowercase index, `keep_uppercase` off, QuickUMLS's 180 stopwords, Mantis Extractor's defaults (no `--compat`, decision 3), `PYTHONHASHSEED=0`, an untimed warm-up in every process.
- **Timed quantity:** cell A, the match time `tools/accuracy/run.py` records per document; cells B and C, the component time per note (`comp_ns`).
- **Session:** 2026-12-13 04:19–05:46 UTC, 1.46 hours of runs (the pilot estimated 2.74). No run passed 1.5× its estimate (the largest ratio was 1.42×), and none came near the time limit.

## Pilot

From the saved M7 runs (4,392 abstracts, at 0.7 and 0.9) and X1's probe runs (1,000 notes of each file, at 0.9), 2,000 random subsets per n, seed 20261212. Half-width = half the 2.5–97.5 percentile range over the speedup of all saved documents.

| Cell, threshold | Speedup, all saved | n = 100 | 200 | 300 | 400 | 600 | 800 | Smallest n ≤ 5% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A, 0.7 | 3.23× | 3.6% | 2.5% | 2.1% | 1.7% | 1.4% | 1.2% | 100 |
| A, 0.9 | 4.18× | 11.1% | 7.1% | 5.6% | 4.9% | 3.7% | 3.2% | 400 |
| B, 0.9 | 5.20× | 14.0% | 8.8% | 6.9% | 5.4% | 3.6% | 2.3% | 600 |
| C, 0.9 | 18.66× | 7.9% | 5.0% | 3.9% | 3.1% | 2.1% | 1.3% | 200 |

- **Chosen sizes:** A 400 (the larger of 0.7 and 0.9); B 750 and C 250 (×1.25, rounded up to a multiple of 50). The proposal guessed 400, 300 and 150; radiology reports vary much more per note than expected.
- **Order check, cell A:** the first 400 abstracts give 3.27× at 0.7 (random range 3.17–3.28) and 4.32× at 0.9 (3.95–4.37), both inside, so `--count` needed no seeded sample.
- **Finite-population correction:** subsets of n from only N = 1,000 saved notes vary less than a new sample of n would, by sqrt((N − n) / (N − 1)). Corrected, B never reaches 5% below n = 1,000 and the sizes would be A 600, B 1,000, C 400, with an estimate of 4.05 hours. `pilot.py` reports both; the choice follows the task's rule (maintainer's decision).
- **Estimate:** 2.74 hours with the chosen sizes, under the 3-hour limit. It used M7's per-threshold cost factors for both engines, which turned out much too high for QuickUMLS on discharge summaries: 7.8 minutes at 0.70 against an estimate of 27.8.
- **Achieved precision:** the bootstrap half-width is at most 5% at every threshold in C and up to 0.90 in A and B. It is wider at the highest thresholds, where Mantis Extractor's times are a few milliseconds: A 4.4% at 0.95 and 5.5% at 1.00; B 6.0% at 0.95 and 6.5% at 1.00. The pilot only measured 0.7 and 0.9, so it couldn't see this.

## Measurements

The full tables, with mean and median time per document per engine, the 95% interval and the median per-document speedup, are in [summary.md](../../tools/threshold-speed/results/x2/summary.md). Speedups (95% interval):

| Threshold | A: abstracts | B: radiology | C: discharge |
|---:|---:|---:|---:|
| 0.70 | 3.22× (3.19–3.24) | 3.68× (3.64–3.72) | 6.77× (6.63–6.92) |
| 0.75 | 3.40× (3.38–3.43) | 3.92× (3.86–3.98) | 8.29× (8.07–8.51) |
| 0.80 | 3.59× (3.54–3.64) | 4.27× (4.19–4.37) | 10.52× (10.21–10.86) |
| 0.85 | 3.84× (3.76–3.91) | 4.96× (4.82–5.13) | 14.82× (14.30–15.33) |
| 0.90 | 4.26× (4.18–4.33) | 6.16× (5.91–6.46) | 20.95× (20.15–21.80) |
| 0.95 | 4.61× (4.40–4.80) | 8.29× (7.86–8.86) | 29.92× (28.56–31.25) |
| 1.00 | 5.22× (4.89–5.46) | 9.30× (8.73–9.94) | 34.17× (32.53–35.76) |

Cell A is close to M7 (an earlier build, same settings): 3.22× at 0.7 here against 3.23× in M7 over all 4,392 abstracts, and 4.26× against 4.17× at 0.9.

Of the 42 runs, all 42 finished within their limit with exit code 0 and no failed notes. The run order (shuffled with seed 20261212) and each run's start, end and duration are in the manifest.

## Trend

Least-squares slope of log(speedup) on the threshold, over the 7 thresholds, with a 95% bootstrap interval (2,000 resamples of documents, the slope refitted each time):

| Cell | Slope | 95% interval | S(0.75)/S(0.70) | S(0.80)/S(0.75) | S(0.85)/S(0.80) | S(0.90)/S(0.85) | S(0.95)/S(0.90) | S(1.00)/S(0.95) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 1.59 | 1.42 to 1.73 | 1.057 | 1.055 | 1.070 | 1.110 | 1.082 | 1.132 |
| B | 3.32 | 3.13 to 3.52 | 1.065 | 1.090 | 1.162 | 1.242 | 1.345 | 1.121 |
| C | 5.79 | 5.68 to 5.90 | 1.224 | 1.270 | 1.408 | 1.413 | 1.429 | 1.142 |

H1 (the speedup rises with the threshold in every cell) holds. The slope is steeper for longer documents (C > B > A, with intervals that don't overlap), which supports the first half of H2. A straight line in log space is only a summary: the step ratios show B and C accelerating up to 0.95 and then flattening.

## Length

![Speedup by document length](../../tools/threshold-speed/results/x2/length.svg)

Speedup by spaCy-token bucket (en_core_web_sm tokens in cell A, medspaCy's tokenizer in B and C), all three cells pooled:

| Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---:|---:|---:|---:|
| under 250 | 665 | 3.38× | 4.06× | 6.10× |
| 250–1k | 478 | 3.48× | 4.53× | 7.73× |
| 1k–2.5k | 136 | 5.67× | 11.00× | 24.16× |
| 2.5k–5k | 117 | 7.17× | 16.37× | 38.71× |

Left out for having fewer than 10 documents: the pooled 5k-and-over bucket (4 discharge summaries) at every threshold. In the by-cell table (in `summary.md`), also cell B 2.5k–5k (1 note) and cell C 250–1k (5) and 5k and over (4). Cell B's 1k–2.5k bucket has only 11 notes, so its numbers (16.9× at 1.00) are noisy. The pooled under-250 and 250–1k buckets mix abstracts and radiology reports, which differ at high thresholds (5.05× against 6.73× under 250 at 1.00), so the per-cell table is the cleaner read.

## Repeats and same work

**Repeats.** 0.70, 0.85 and 1.00 were run again for every cell and engine after the 42 runs (18 runs). Mention counts were identical in every repeat. Total time changed by less than 1% in 16 of the 18 repeats, and by 1.32% in a third (Mantis Extractor, cell A at 1.00, 1.7 s in total). Two QuickUMLS repeats went over the task's 2% rule: cell A at 1.00, +3.06% (8.8 s total), and cell B at 1.00, +3.59% (23.3 s total). They are the two shortest QuickUMLS runs, so the change is 0.3–0.8 s; the speedups move from 5.22× to 5.31× and from 9.30× to 9.72×, inside those points' bootstrap intervals. The maintainer accepted single runs on 2026-12-13. The results use the first runs; the repeats are in the manifest.

**Same work.** At 0.85 and above, the engines' mention counts agree within 0.5% in every cell (cell C at 0.85: 0.50%). At 0.70–0.80 Mantis Extractor finds fewer mentions than QuickUMLS, by more than the task's 1%: 1.07–2.19% in A, 1.07–2.28% in B, and 1.32–3.12% in C (largest at 0.70).

- **Cause, checked with an untimed diagnostic:** today's wheel with `--compat` (QuickUMLS's span and entry-order rules) on the same 400 abstracts finds 45,215 mentions at 0.70 against QuickUMLS's 45,211 (+0.01%), and exactly 40,379 at 1.00. So the gap comes from the default options of decision 3, not lost matches. M7's saved default-options runs, made before `rank_by_similarity` became the default (commit `bbda69c`), were within 0.04% at 0.7 on the same documents. With similarity-first ranking, the `score` overlap criterion prefers different spans among overlapping candidates; at low thresholds there are more such candidates.
- **It changes the speed too:** the diagnostic gave 2.81× instead of 3.22× on cell A at 0.70. The compat series below measures this in every cell.
- The maintainer accepted the default-options runs as the results on 2026-12-13, with the gap recorded, and asked for the compat series as a like-for-like comparison.

## Compat series

![Speedup with --compat](../../tools/threshold-speed/results/x2/speedup-compat.svg)

Mantis Extractor again with `--compat` (`stop_at_invalid_middle` and `rank_by_similarity` off) in every cell at every threshold: 21 runs, shuffled with seed `20261212-compat`, on the same documents with the same pinned setup and build, paired with the same QuickUMLS runs. 2026-12-13 16:13–16:24 UTC, 10.8 minutes of runs (estimated 19), no alerts. One run per point, no repeats. Mention counts agree with QuickUMLS within 0.21% at every point (largest at 0.90 in each cell), so the 1% rule passes.

| Threshold | A: defaults | A: compat (95%) | B: defaults | B: compat (95%) | C: defaults | C: compat (95%) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 3.22× | 2.88× (2.86–2.89) | 3.68× | 3.17× (3.14–3.21) | 6.77× | 5.43× (5.31–5.54) |
| 0.75 | 3.40× | 3.08× (3.06–3.10) | 3.92× | 3.45× (3.40–3.50) | 8.29× | 6.70× (6.53–6.87) |
| 0.80 | 3.59× | 3.27× (3.23–3.30) | 4.27× | 3.77× (3.70–3.86) | 10.52× | 8.63× (8.35–8.90) |
| 0.85 | 3.84× | 3.51× (3.46–3.56) | 4.96× | 4.43× (4.31–4.59) | 14.82× | 12.14× (11.69–12.55) |
| 0.90 | 4.26× | 3.84× (3.77–3.90) | 6.16× | 5.32× (5.10–5.57) | 20.95× | 16.96× (16.28–17.66) |
| 0.95 | 4.61× | 4.41× (4.25–4.54) | 8.29× | 6.91× (6.56–7.31) | 29.92× | 23.48× (22.42–24.48) |
| 1.00 | 5.22× | 4.50× (4.28–4.68) | 9.30× | 7.73× (7.28–8.26) | 34.17× | 25.92× (24.76–27.15) |

- **Cost of the compat rules:** Mantis Extractor's total time with `--compat` over its time with the defaults is 1.05–1.16 in A, 1.12–1.20 in B and 1.22–1.32 in C, so the defaults save more on long notes. Most of this is likely `stop_at_invalid_middle`, which stops extending a window at a token that can't be inside a match; it wasn't measured apart from `rank_by_similarity`.
- **Trend:** slopes of log(speedup) are 1.58 (95% 1.43–1.70) in A, 3.15 (2.98–3.35) in B and 5.62 (5.53–5.72) in C, a factor of 1.08, 1.17 and 1.33 per 0.05. These are close to the default-options slopes, so H1 and the ordering by length hold either way.
- **The compat series and the diagnostic:** cell A at 0.70 gave 2.88× in the series against 2.81× in the earlier diagnostic run. Both are single runs; the 2.5% difference is larger than the main repeats showed at 0.70 (under 0.4%), and wasn't explained. The series is the one to use.

## Deviations

From `git diff` against the task file (which this work didn't change):

1. **Time limit per run: 45 minutes, not 30.** The pilot put QuickUMLS on discharge summaries at 0.70 near 30 minutes; the maintainer raised the limit. In the end, the longest run took 7.8 minutes.
2. **Sizes by the task's rule; B is 750.** When asking the maintainer to choose, I quoted B as 500 by misreading the pilot table; the rule the maintainer chose gives 750 (n = 600 at 0.9, ×1.25). The total estimate was 2.74 hours rather than the 2.6 quoted. `pilot.py` also reports the finite-population-corrected half-width, which the task didn't ask for.
3. **Stop rules overridden with the maintainer's agreement:** the mention gap at 0.70–0.80 and two repeats over 2% (above). `collect.py` refuses to write results when a rule fails; the results were written with `--force --accepted "..."`, and `summary.md` and `manifest.json` list what failed and who accepted it.
4. **Tools the task didn't name:** `tools/threshold-speed/measure.py` (step 3's runner: work folders, setup record, shuffled runs, time limits, overrun alerts, resume) and `common.py` (code shared by the three scripts). `collect.py tokens` counts cell A's spaCy tokens from the saved parse, because accuracy runs don't record them.
5. **`threshold --file`:** `tools/mimic/run.py threshold` takes `--file`, so that cells B and C each run in their own process, as the task's one process per (cell, engine, threshold) requires. Run names then include the file: `threshold-discharge-mantis-j0.85`.
6. **Work folders:** the probe samples were copied to `target/x2/mimic/samples`, so the threshold sample and its runs live under `target/x2` rather than `target/mimic`.
7. **A compat series beyond the task**, at the maintainer's request after the first results: 21 Mantis Extractor runs with `--compat`. This added `--compat` to `tools/mimic/run.py` (run names `...-mantis-compat-...`), `--series compat` to `measure.py`, a compat section, `speedup-compat.csv` and two charts to `collect.py`, and `--suffix` to `plot.py`. No repeats for this series.
8. **One diagnostic run beyond the plan:** Mantis Extractor with `--compat` on cell A at 0.70 and 1.00, in `target/x2/diagnose`, to find the mention gap's cause. It was run after the timed session and is not part of the results.
9. **Manifest:** the QuickUMLS index has thousands of files, so the manifest gives each index's file count, total bytes, SHA-256 over all file hashes, and its three largest files. `target/x2/setup.json` keeps each file's size and SHA-256.
10. **Fixed during the work:** `measure.py` first recorded `ools/mimic/run.py` as an uncommitted change outside `tools/` (it trimmed the first status column of `git status --porcelain`). Fixed, and the field in `setup.json` corrected; it is empty.

Results check: `collect.py` runs `tools/mimic/check_results.py`'s checks plus CSV columns and the 10-document bucket minimum on `results/x2`; it passes, and `check_results.py tools/threshold-speed/results/x2` passes too. The nine AGENTS.md commands pass, as do `uv run pytest tools/mimic/tests` and `uv run pytest tools/threshold-speed/tests` (62 tests).

## Questions

1. **Which series to quote?** The default-options series is what users get; the compat series does the same work as QuickUMLS. The compat speedup is 4–24% lower (largest on discharge summaries at 1.00: 34.2× against 25.9×). Quoting both, or the compat one for like-for-like claims, avoids overstating.
2. **The 1% mention rule and decision 3.** With similarity-first ranking as the default, the rule can't be met below about 0.85 on these corpora. Should the rule compare against `--compat` instead, or allow a wider gap at low thresholds?
3. **Precision at high thresholds:** B at 0.95 and 1.00 and A at 1.00 are wider than ±5%. If those points matter, the sample should be sized at 1.00 rather than 0.9.

## Suggested next steps

- If the radiology-versus-abstract gap at high thresholds matters, time cell B's matcher alone (as cell A does) to separate harness from corpus.
- Update the proposal's charts, or link this result from the README's performance section, once the maintainer has reviewed it.
- QuickUMLS's floor on long notes (774 ms per discharge summary at 1.00, where Mantis Extractor takes 23) is the main source of the large ratios. Explaining it was out of scope here (decision 2).

## Citations

Cells B and C use MIMIC-IV-Note: Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. https://doi.org/10.13026/1n74-ne17; and PhysioNet: Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. https://doi.org/10.1038/s44360-026-00096-z. Cell A uses MedMentions (Mohan and Li, 2019, CC0). The vocabulary is the UMLS Metathesaurus, release 2026AB, used under the UMLS license from the U.S. National Library of Medicine.
