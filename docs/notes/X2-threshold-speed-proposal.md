# X2 proposal: how the speed gap with QuickUMLS depends on the threshold

Status: proposal, 2026-12-12. Nothing run yet. No library code changed. The maintainer kept thresholds 0.70–1.00 and dropped the mechanism part; the runs are now task [X2](../tasks/X2-threshold-speed.md).

Question from the maintainer: Mantis Extractor's lead over QuickUMLS looked like 3–5× at Jaccard 0.7 and about 10× at 0.9. Is there a trend with the threshold? If so, measure speed at five or more thresholds, with the smallest set of documents that still gives a strong analysis, and draw the relationship.

## What the existing numbers already show

Everything here comes from results already committed. The data is in [tools/threshold-speed/existing.csv](../../tools/threshold-speed/existing.csv), and the charts were drawn from it by [tools/threshold-speed/plot.py](../../tools/threshold-speed/plot.py).

![Speedup against threshold, existing measurements](../../tools/threshold-speed/results/speedup.svg)

![Time per document against threshold, existing measurements](../../tools/threshold-speed/results/times.svg)

| Series | Source | 0.7 | 0.8 | 0.9 | 1.0 |
|---|---|---:|---:|---:|---:|
| MedMentions abstracts, matcher only, 4,392 documents | M7 | 3.23× | 3.53× | 4.17× | 5.10× |
| MedMentions long documents, matcher only, 20 documents | M10a | 2.23× | 2.53× | 3.28× | 6.88× |
| MIMIC-IV, medspaCy pipeline, 1,000 discharge + 1,000 radiology notes | X1 | | | 13.2× | |
| … discharge summaries only | X1 | | | 14.9× | |
| … radiology reports only | X1 | | | 4.6× | |

**Yes, there is a trend, but it's smaller than it looked.** Two separate effects were mixed together:

1. **The threshold effect is real but moderate.** Every series measured at several thresholds rises steadily: on MedMentions abstracts, 3.2× at 0.7 up to 5.1× at 1.0, about 1.6× more advantage across that range. Both engines get faster as the threshold rises, and Mantis Extractor gains more: from 0.7 to 1.0, QuickUMLS gets 14× faster and Mantis Extractor 22× faster.
2. **The 10× figure comes from a different corpus, not the higher threshold.** At 0.9 the gap is 4.2× on MedMentions but 13× on MIMIC. MIMIC was only ever run at 0.9, so the "0.7 vs 0.9" comparison set MedMentions at 0.7 against MIMIC at 0.9.

**Document length is the likely hidden variable.** Radiology reports (about 250 spaCy tokens) are close to MedMentions abstracts in length, and their 4.6× at 0.9 is close to the abstracts' 4.2×. Discharge summaries (about 2,600 tokens) give 14.9×. On long MedMentions documents the gap also widens fastest at high thresholds (3.3× → 6.9× from 0.9 to 1.0). That fits a cost model where each engine's time per document is a fixed floor plus a part that shrinks as the threshold rises:

  time(t) = F + V(t)

  speedup(t) = (F_QuickUMLS + V_QuickUMLS(t)) / (F_Mantis Extractor + V_Mantis Extractor(t))

At low thresholds, candidate retrieval (V) dominates and the speedup tends to the ratio of retrieval costs (about 2–3×). At high thresholds V shrinks, the fixed costs dominate, and the speedup tends to F_QuickUMLS / F_Mantis Extractor. QuickUMLS's floor is large and grows with length: on long documents its time barely falls from 0.9 to 1.0 (771 → 623 ms) while Mantis Extractor's drops 2.6× (235 → 91 ms). This is a hypothesis built from four-point curves. The experiment below tests it.

## Hypotheses

- **H1, trend:** on every corpus, the speedup rises with the threshold.
- **H2, length:** the slope is steeper for long documents, and length explains most of the gap between MIMIC discharge summaries and MedMentions.
- **H3, mechanism:** each engine's time fits F + V(t), where V(t) follows the number of candidates SimString returns. If so, the curve flattens near 1.0 rather than climbing without limit.

## Design

### Factors

- **Threshold, 9 levels:** 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00. The core is 0.70–1.00 in steps of 0.05 (7 levels, all at or above QuickUMLS's default 0.7). 0.60 and 0.65 show the low end and are the most expensive; drop them if the budget is tight and 7 levels still clear the five asked for. For short terms, nearby thresholds can give the same candidate sets because Jaccard over trigrams takes few distinct values; steps in the curve are real, not noise.
- **Corpus, 3 cells, chosen to vary length:**

  | Cell | Documents | Length (spaCy tokens) | Harness, same as before |
  |---|---|---:|---|
  | A | MedMentions abstracts | about 250 | `tools/accuracy/run.py`, matcher only, same saved spaCy tokens for both engines |
  | B | MIMIC-IV radiology reports | about 250 | `tools/mimic/run.py`, medspaCy pipeline, one pinned worker |
  | C | MIMIC-IV discharge summaries | about 2,600 | as B |

  A and B have the same length but different corpus and harness; B and C have the same corpus and harness but different length. If H2 holds, B tracks A and C stands apart.
- **Engine:** QuickUMLS and Mantis Extractor on the **same documents** (a paired design). Pairing removes most document-to-document variation from the ratio, which is why a small sample suffices.

Everything else is fixed as in M7 and X1: UMLS 2026AB, every semantic type, the M10a indexes, window 5, minimum length 3, overlap criterion `score`, best match, QuickUMLS's stopwords, lowercase, one wheel built from one commit, `PYTHONHASHSEED=0`, untimed warm-up, one process per (engine, threshold), pinned to logical CPU 2 (a P-core), machine idle.

### Sample size: the smallest set that gives a strong answer

The quantity reported is the **ratio of total times** at each threshold, Σ QuickUMLS / Σ Mantis Extractor over the same documents, with a 95% bootstrap interval (resampling documents, keeping pairs together).

**Target:** a half-width of at most ±5% of the ratio at each threshold. Adjacent levels 0.05 apart differ by roughly 5–10% on abstracts, and the trend test pools all levels, so ±5% resolves the slope with room to spare.

**Step 0, a pilot that needs no new runs:** the per-document times of both engines are already saved on the benchmark machine. M7 keeps every document's `seconds` under `target/m7/runs`, and the X1 probe runs keep each note's `comp_ns` under `target/mimic/runs`. Bootstrap the ratio at n = 50, 100, 200, 400 and 800 from those files, and take the smallest n that meets ±5% at 0.7 and at 0.9, for each cell.

**Expected answer, to plan with:** abstracts give the same total and median ratio to within 1–3% over 4,392 documents, so per-document ratios vary little. My estimate is **400 abstracts, 300 radiology reports and 150 discharge summaries**, about 2% of the M7 corpus and less than half of the X1 probe. The pilot replaces these numbers. Draw the documents with a fixed seed from the existing sets: MedMentions documents in their saved order, and MIMIC notes from the X1 probe sample, so no new note text leaves its folder.

### Repeats and order

- Run order: shuffle the (cell, engine, threshold) runs with a fixed seed, so that drift over the session (temperature, background work) doesn't line up with the threshold.
- Run-to-run noise: repeat three levels (0.70, 0.85, 1.00) of every cell once. If repeats differ by less than 2%, single runs are enough for the rest; otherwise repeat everything and report the median of the repeats.
- Same work: record mention counts per run. The two engines must stay within 1% of each other at every threshold, as in M7 and X1, or the speed comparison isn't like for like.

### Mechanism (optional, 50 documents)

For H3, count the candidates SimString returns at each threshold for the same queries, and time retrieval apart from everything else. The tools exist from M8b: `retrieval-eval candidates --thresholds ...` and `quickumls_profile.py --threshold ...` ([tools/retrieval-eval/README.md](../../tools/retrieval-eval/README.md)). Run them at all 9 thresholds on 50 abstracts and 50 discharge summaries. Then fit F and the slope on candidates for each engine by least squares and check that the fitted ratio follows the measured one.

## Analysis

1. **Per cell and threshold:** total time per engine, the ratio with its 95% bootstrap interval, median per-document ratio, mention counts.
2. **H1:** regress log(speedup) on the threshold within each cell. Report the slope with a bootstrap interval (resampling documents and refitting). H1 holds if the interval is above zero in every cell. Also report each step's ratio S(t + 0.05) / S(t), to show where the curve is steep or flat.
3. **H2:** compare slopes between cells (C against B, B against A). As a check that uses no new runs, fit per-document log(speedup) against log(token count) within cell C at each threshold.
4. **H3:** as above, if the mechanism runs are done.

**Charts:** `plot.py` draws both charts from a CSV with one row per (cell, threshold). The final version adds the bootstrap intervals as whiskers (new `ci_low` and `ci_high` columns) and, for H2, a third chart of speedup against document length.

## Cost

Estimates for one pinned core on the benchmark machine. QuickUMLS's time at each threshold is scaled from its M7 MedMentions times, relative to 0.9: 0.7 is 7.4×, 0.8 2.9×, 1.0 0.54×. Levels in between are interpolated, and 0.6 is guessed at 20×.

| Cell | n | QuickUMLS, core 7 levels | QuickUMLS, all 9 | Mantis Extractor, all 9 |
|---|---:|---:|---:|---:|
| A abstracts | 400 | 6 min | 15 min | 4 min |
| B radiology | 300 | 4 min | 11 min | 2 min |
| C discharge | 150 | 42 min | 1.9 h | 10 min |
| Repeats (3 levels) | | +10 min | +10 min | +2 min |
| **Total** | | **about 1 hour** | **about 2.5 hours** | **about 20 min** |

Add start-up per process: about 1 s for QuickUMLS and seconds for medspaCy. Discharge summaries at 0.60 are the riskiest run. Give each run a time limit (`--budget` or `--time-limit`) of 30 minutes, and report a run stopped by the limit as incomplete rather than extrapolating it.

## Tool changes needed

These are small, and belong to a task file if the maintainer approves:

1. `tools/mimic/run.py`: put the threshold in run names (today `probe-<engine>` would be overwritten at each threshold), and add a sample named `threshold`, drawn as a seeded subset of the probe sample with the pilot's n.
2. `tools/accuracy/run.py`: nothing needed. `--thresholds` and `--count` already exist. `--count` takes the first N documents in saved order. A seeded random subset would be better if the pilot shows that order is related to length.
3. A new `tools/threshold-speed/collect.py`: reads the saved runs from both tools, pairs documents, and computes totals, ratios, bootstrap intervals and slopes. It writes the CSV that `plot.py` reads, aggregates only.
4. A new `tools/threshold-speed/pilot.py` for step 0, on the saved M7 and X1 runs.
5. `plot.py`: whiskers for intervals, and the length chart.

## What this won't answer

- Other measures (cosine, Dice, overlap): Jaccard only, as in M7 and X1.
- Parallel workers: one core only. X1 already shows the ratio holds at 4 and 8 workers and drops at 24 (13.1× → 10.8×).
- Why QuickUMLS's floor is so high on long notes, beyond splitting retrieval from everything else. A profile of QuickUMLS's Python code would be a separate task.
- Results from other machines: one machine, as in M7 and X1.

## Questions for the maintainer

1. Include 0.60 and 0.65 (about 1.5 hours more, mostly discharge summaries), or keep the 7-level core?
2. Run the mechanism part (H3) now, or only if H1 and H2 hold?
3. Should this become a task file (`docs/tasks/X2-...`) for an agent to implement the tool changes and run it?
