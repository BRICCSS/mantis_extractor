# X3: Faster trigram lookup, and a prefix and signature filter

**Status:** Approved 2026-12-18 for one unattended overnight run. Part A changes library code. Parts B and C are an experiment and don't. Not part of the release plan.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's i9-12900K machine, which holds UMLS, the MIMIC samples and the saved runs).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [notes/X3-prefix-signature-proposal.md](../notes/X3-prefix-signature-proposal.md): the idea, the prototype's results and how to reproduce them
- [decisions.md](../decisions.md): D4, D5, D13; [requirements.md](../requirements.md): R8.6, R12
- [notes/X2-threshold-speed.md](../notes/X2-threshold-speed.md), [notes/M10b-default-threshold.md](../notes/M10b-default-threshold.md) (C2 and C3) and [tools/mimic/README.md](../../tools/mimic/README.md): the benchmarks Part C repeats

## Goal

1. **Part A:** make trigram lookup faster in the library, with no change to results, the public API or the index format.
2. **Part B:** decide whether the filter generalizes, and whether its index data should serve thresholds from 0.7, 0.8 or 0.9 upward.
3. **Part C:** if it generalizes, repeat the existing benchmarks with it.

The output is a working tree and a report for the maintainer to review in the morning. The maintainer makes every commit.

## Working unattended

- **Don't wait for an answer.** When something needs the maintainer, write the question in the notes file, skip what depends on it, and go on to the next independent step. This replaces AGENTS.md's "stop" for the length of the run; its scope rules still hold.
- **Eight hours of timed runs at most,** counted from the first one. Start no run whose estimate ends after that. Leave the rest for another night and say so.
- **Every run has a time limit and progress output.** Probe each step on a few documents before its full run, on every build. Log start, end and exit code to `target/x3/status.log`, so that a later session can resume after a restart.
- **A run that passes 1.5× its estimate** is noted in the log. One that reaches its limit is stopped and reported as incomplete, never extrapolated.
- **Timed runs go one at a time,** with no build, test or other work alongside. Check the CPU load before each one. Repeat a run if its repeats differ by more than 5%.
- **Stop only processes this task started.**
- **Write the notes as you go,** after each step, not at the end.

## Setup

1. **Preflight, while the maintainer is still there.** Run every kind of command this task needs once on 3–5 documents (builds, both conda environments, pinned runs, the MIMIC and QuickUMLS harnesses), so that missing files and permission prompts show up early. Then say that it's safe to leave.
2. **Rebuild the UMLS index** into `target/x3/mantis/` (about 100 s). Version 0.0.2 refuses M10a's index, which 0.0.1 built. Leave `target/m10a` as it is. `MANTIS_EXTRACTOR_UMLS_DIR` isn't set on this machine; use the folder named in [tools/retrieval-eval/README.md](../../tools/retrieval-eval/README.md#real-umls-m10a) and note it. Rebuild the synthetic indexes there too, if Part C needs them.
3. **Three builds,** from clean source copies under `target/x3/`:

   | Build | Contents |
   |---|---|
   | `base` | the commit this task starts from |
   | `lookup` | `base` and Part A |
   | `filter` | `lookup` and the experimental filter |

4. **Don't change the conda environments.** Install each build's wheel with `pip install --no-deps --target target/x3/site-<build>` and select it with `PYTHONPATH`. Check in every process that `mantis_extractor` was imported from the intended folder.

## Part A: trigram lookup (library code)

Replace the query's string trigrams, and the binary search over strings, with packed integer keys and a fast lookup. The prototype's `fast_grams` path shows the idea.

- **Files:** `crates/core/src/ngrams.rs`, `retrieve.rs` and `index/` only.
- **Results unchanged,** including repeated trigrams, padding, non-ASCII text and damaged indexes (an error, never a panic).
- **Cost of opening:** a trusted open takes 0.3 ms and adds 3.9 MiB private memory today. If a lookup table adds more than 25 ms or 10 MiB on UMLS, use packed keys with binary search instead. Report both variants.
- **Tests:** the existing exhaustive oracle, plus a test that the new lookup equals the old one for every trigram in the synthetic vocabularies and for trigrams that aren't in them.
- **Keep it only if it is faster** at 0.9 and 1.0 and no slower at 0.7 and 0.8. Otherwise revert it and report.
- Run the nine AGENTS.md commands. Save the change as `target/x3/part-a.patch` too, so that it can be committed separately.

## Part B: does the filter generalize?

Only in the copy under `target/x3/`. Nothing in the repository's `crates/` or `python/` changes.

Turn the prototype into something the existing Python tools can run:
- filter data in its own memory-mapped file beside the index, shared between processes, chosen by an environment variable;
- one set of filter data per index, not one global;
- the filter data is optional: with none, matching uses CPMerge and gives the same results (decision 5);
- no work counters in timed builds.

Then, in this order:

1. **Exactness.** The oracle tests for all four measures, with thresholds exactly at attainable scores and the exact values just above and below them. CPMerge keeps serving Overlap and thresholds under the floor. **If any result differs and can't be fixed, stop Parts B and C.**
2. **Full check from term text,** instead of the prototype's 1,305 MiB list. Keep whichever is faster overall, counting its size.
3. **Floors 0.7, 0.8 and 0.9.** Build the data cut to each floor. Report file size, build time, and speed at 0.7, 0.8, 0.9 and 1.0 for Jaccard, and at 0.7 and 0.9 for Dice and Cosine, on 50 abstracts. Define what the floor means for each measure. Include the variant with one signature per term at the chosen floor.
4. **Choose the floor:** 0.7 if its speed at Jaccard 0.9 is within 10% of the 0.9 floor's; otherwise the lowest floor that is.
5. **Threads and processes:** 1, 8 and 24, on the chosen floor.
6. **Memory:** private and resident per process, open time, and the first match on a cold cache, with and without the filter data. This shows what leaving it out saves. One check that results are the same without it is enough; don't repeat the other steps or Part C that way.
7. **MIMIC:** X2's cells B and C at 0.7, 0.9 and 1.0, `base` against `filter`, from the saved samples.

**The filter generalizes if** results are identical to `base` everywhere above, and at Jaccard 0.9 it is at least 3× faster than `base`:
- in matching time on abstracts, at 1, 8 and 24 threads;
- in component time on both MIMIC cells, at 1, 8 and 24 workers.

If it doesn't, skip Part C and write up what limits it.

## Part C: repeat the benchmarks

Only if the filter generalizes. Same settings and protocol as the originals; only the build changes. Run in this order, and stop at the eight-hour limit:

| # | Benchmark | Builds | Estimate | From |
|---|---|---|---:|---|
| C1 | X2, all three cells and seven thresholds | `base`, `lookup`, `filter` and QuickUMLS | 1.8 h | X2: 87 min for both engines with repeats, 11 min per extra series |
| C2 | X1 probe and scaling sample, 1–24 workers | `filter`; `base` at 1 and 24 | 45 min | X1: 25 min |
| C3 | M7 accuracy, Mantis Extractor runs | `filter` | under 1 h (assumed) | M7: 104 min before the retrieval tuning |
| C4 | M10b's Part C series | `filter` and QuickUMLS | 2.2 h | M10b: 130 min |
| C5 | X1 full run, all of MIMIC-IV-Note | `filter` | 50 min | X1: 51 min |

- **Compare within the night.** Speedups use runs of the same night, because M10b found this machine's speed varies between days. C3 reuses M7's saved QuickUMLS runs for accuracy only, not for a speedup.
- **Same results:** compare output hashes and mention counts with `base` from the same night, not with X1's hash: the default entry order has changed since. C3's scores must equal `base`'s on a 400-document check.
- **C5 needs the MIMIC folder.** The maintainer gives it when starting the run; pass it as `--mimic-dir`. Don't write it in any file that could be committed. Without it, skip C5 and say so.
- **QuickUMLS in parallel** needs one index copy per worker. This task doesn't run it in parallel.
- **GeoNames (M9) is left out:** its data isn't on this machine, and its numbers come from another one.

**Published results stay as they are.** New numbers go in new files labeled X3, because the published ones describe code that users can install. The README, guides and older results change only when the filter is in the library.

## Results

- `docs/notes/X3-prefix-signature.md`: the report (below).
- `tools/retrieval-eval/results/x3.md`: Parts A and B.
- `tools/threshold-speed/results/x3/`: C1, in the same format as `results/x2/`.
- `tools/retrieval-eval/x3-prefix-signature.patch`: updated to the final experimental code.
- Anything else stays under `target/x3/`.

Aggregates only (R12, D5, the MIMIC rules in X1 and X2). Run `tools/mimic/check_results.py` and `tools/compare/check_no_umls.py` on everything that could be committed.

## Allowed dependencies

None new.

## Allowed tool changes

Small options in `tools/threshold-speed`, `tools/mimic`, `tools/accuracy`, `tools/compare` and `tools/retrieval-eval` for choosing a build, an engine or an output folder. Defaults stay the same, each with an offline test.

## Out of scope

- Putting the filter in the library, or changing the index format. That is a milestone of its own if this passes, with changes to D4 and D13.
- A cache of queries across documents.
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `docs/plan.md`, `AGENTS.md`, CI, `pyproject.toml`, versions or published results.
- Any git commit, push, branch, tag or reset.

## Done when

- Part A is in the working tree with the nine commands passing, or reverted with the reason given.
- Part B has a floor and a clear yes or no on whether the filter generalizes.
- Part C's runs are finished, or listed with the reason they weren't run.
- No process started by this task is still running.

## Notes file

`docs/notes/X3-prefix-signature.md`: **Summary** (readable on its own: did it generalize, which floor, how much faster, what didn't finish), **Setup**, **Part A**, **Part B**, **Part C**, **Deviations** (check `git diff` against this file), **Questions**, **Suggested next steps** (an outline of the library milestone if it passed, including the option in decision 5), and two draft commit messages: one for Part A and one for the experiment. Then stop.

## Decisions (maintainer, 2026-12-18)

1. The extra index size is acceptable (estimated at 0.5–1.4 GiB).
2. The floor is chosen by the 10% rule in Part B, step 4.
3. Part A goes ahead in the same run.
4. The machine can run for hours, and all other benchmarks can be repeated if the filter generalizes. The maintainer reviews before any commit.
5. In the library, the filter data will be a build option, on by default. Users who don't want the extra disk space or memory can leave it out and get CPMerge's speed with the same results. That path needs only light testing.

Proposed when the task was written, for the maintainer to confirm by starting it:

6. Eight hours of timed runs at most.
7. Part C writes new files and leaves the published results alone.
