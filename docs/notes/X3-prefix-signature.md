# X3: a prefix and signature filter, tested on the full benchmarks

Task: [docs/tasks/X3-prefix-signature.md](../tasks/X3-prefix-signature.md). Proposal: [X3-prefix-signature-proposal.md](X3-prefix-signature-proposal.md). Run unattended on the night of 2026-12-18.

**The filter is now in the library** ([M11](M11-prefix-filter.md)). This file and [the patch](../../tools/retrieval-eval/x3-prefix-signature.patch) stay as the record of the experiment.

## Summary

**Update, 2026-12-19:** the maintainer decided that the 3× rule shouldn't stop the filter and accepted the larger index, so Part C was run that day and is complete (see **Part C**). Results are identical everywhere they were compared. All 2.65 million MIMIC-IV notes take 24.8 minutes on 24 workers, against 51.1 in X1. At Jaccard 0.9 the spaCy component is 22× as fast as medspaCy's on UMLS, against about 5× in M10b. The rest of this summary describes the first night.

**The filter doesn't generalize by the task's rule, so Part C wasn't run that night.** It missed on one of the required comparisons: component time on MIMIC discharge summaries with 8 and 24 workers. Everything else passed.

| Requirement at Jaccard 0.9: at least 3× base | 1 | 8 | 24 | |
|---|---:|---:|---:|---|
| Matching time on abstracts, by threads | 8.2× | 7.5× | 6.8× | passes |
| Component time, radiology reports, by workers | 4.4× | 3.8× | 3.7× | passes |
| Component time, discharge summaries, by workers | 3.3× | **2.90×** | **2.55×** | **fails** |
| Results identical to base | yes | yes | yes | passes |

- **What limits it:** the rest of the spaCy component, not the filter. With the filter, the trigram lookup is only about 30% of the component's time on a discharge summary at 24 workers. Even a lookup that took no time would give about 3.8× there.
- **The floor is 0.7.** One 1,476 MiB file, built in 10.5 s, serves Jaccard from 0.7. At Jaccard 0.9 it is 9.1% slower than the 0.9 floor, within the 10% rule but close to it.
- **Matching alone is much faster,** pinned to one core: 16.5× at 0.7, 13.8× at 0.8, 8.2× at 0.9 and 4.7× at 1.0.
- **Part A is in the tree.** The faster trigram lookup is 1.05× to 2.11× base with the same results and index format, and the nine commands pass.
- **Timed runs took 1 h 24 min of the 8 hours.** Nothing was stopped at a limit or skipped for time.

The decision for the maintainer is Question 1: whether this rule should stop the filter, given where the time goes.

## Setup

- **Start commit:** `a008db7`, with a clean tree.
- **Machine:** Intel i9-12900K, 24 logical CPUs, 128 GB, Windows 11. Single-process timings are pinned to logical CPU 2 (a performance core).
- **Index:** UMLS 2026AB, English, rebuilt with the start commit in 111 s: 8,463,997 terms, 143,217 trigrams, 341,988,166 postings, 1,988 MiB. `target/m10a` was only read (QuickUMLS's index).
- **Builds:** `base` (start commit), `lookup` (Part A), `filter` (Part A and the experimental filter), `lookupb` (Part A's binary-search variant, for its comparison only), and `split` (the filter with timers, for the breakdown in Part B only). Every eval tool has the same release settings as the wheels (thin LTO, one codegen unit).
- **Selecting a build:** each wheel is installed in its own folder, first on `PYTHONPATH`. A start-up guard in every Python process stops it with exit code 97 if `mantis_extractor` would come from any other folder.
- **Run rules:** one timed run at a time, each after a check of the CPU load, with a time limit and an alert at 1.5× its estimate. Log: `target/x3/status.log`.
- **Preflight:** every step ran on 3–5 documents, with every build it uses. One cell was not completed: Overlap at 0.9 on a text of 15 abstracts, which takes minutes per text on full UMLS (315 s in M10b).

## Part A: a faster trigram lookup

**Kept.** The query's trigrams are now integers (three characters of 21 bits each), and a hash table built when the index opens maps each one to its postings. Only `crates/core/src/ngrams.rs`, `retrieve.rs` and `index/` changed. The index format and the results are the same.

Time per abstract on 50 MedMentions abstracts, Jaccard, one pinned core. Each number is the median of two processes of four passes each, run in opposite orders:

| Threshold | base | Hash table (kept) | Binary search on integer keys |
|---:|---:|---:|---:|
| 0.7 | 132.0 ms | 126.2 ms (1.05×) | 127.0 ms (1.04×) |
| 0.8 | 46.3 ms | 42.4 ms (1.09×) | 43.5 ms (1.07×) |
| 0.9 | 12.8 ms | 10.2 ms (1.26×) | 10.9 ms (1.18×) |
| 1.0 | 4.89 ms | 2.32 ms (2.11×) | 3.02 ms (1.62×) |
| Opening (median of 10) | 0.2 ms, 3.9 MiB private | 5.3 ms, 7.9 MiB private | 3.9 ms, 6.1 MiB private |

- The two processes of each build differ by 3.1% at most. A digest of every match group, in order, is the same for all three.
- The hash table adds 5.1 ms and 4.0 MiB to opening UMLS, under the task's limits of 25 ms and 10 MiB, so the binary-search variant isn't needed.
- **Damaged indexes:** a trigram in the file that can't be read makes matching return an error. It doesn't panic.
- **Tests added:** the new lookup equals the old one for every trigram of the synthetic vocabularies and for absent ones; packing and parsing trigrams; an unreadable trigram. The old lookup stays in the test build as the reference.
- The nine commands of AGENTS.md pass with Part A in the tree. The change alone is saved as `target/x3/part-a.patch`.
- **One test has less margin now.** `test_matching_releases_the_gil` allows the longest pause in another thread to be half of the call's time. Part A makes the call about 2.5× shorter on the test's small vocabulary, while the part that holds the GIL stays as it was. The longest pause in 40 tries was 33% of the call, against 21% for base. The test failed once, while a release build was running beside it, and passed 20 of 20 times alone with each build. It could fail occasionally on a busy CI machine.

## Part B: does the filter generalize?

**No, by the task's rule.** Every number is in [tools/retrieval-eval/results/x3.md](../../tools/retrieval-eval/results/x3.md). The code is [x3-prefix-signature.patch](../../tools/retrieval-eval/x3-prefix-signature.patch), which includes Part A. Nothing from Part B is in the repository's `crates/` or `python/`.

**How it is built.** The filter data is a separate memory-mapped file beside the index, tied to it by checksum and length. `MANTIS_EXTRACTOR_X3_FILTER=<tag>` selects it. Each index has its own, and without the variable matching uses CPMerge.

1. **Exactness: no difference found.** Oracle tests on synthetic vocabularies cover the four measures, floors 0.3, 0.7, 0.8 and 0.9, and every variant, with thresholds exactly at attainable scores and at the next representable value on each side. On UMLS, every timed comparison also gave the same digest as base.
2. **Full check from term text: kept.** It is as fast as stored lists (within 3% in every cell) and the file is 1,369 MiB smaller.
3. **Floors.** A floor is a Jaccard threshold f. The equivalent is 2f / (1 + f) for Dice and √f for Cosine, so floor 0.7 serves Dice from 0.824 and Cosine from 0.837. A query under the floor goes to CPMerge, and so does every Overlap query. Dice and Cosine at 0.7 therefore gain nothing at any of the three floors.
4. **Chosen floor: 0.7.** On 400 abstracts at Jaccard 0.9 it takes 1.526 ms, against 1.399 ms for floor 0.9 (9.1% more). One signature per term halves the file (722 MiB) but is 1.8× slower at 0.9 and 3.3× slower at 0.7.
5. **Threads and processes:** the gain holds under load, at 6.8× with 24 threads and 6.5× with 24 processes.
6. **Memory:** 2.9 MiB more private memory per open index than Part A alone. The file's pages are shared between processes. A process matching 500 abstracts has 519 MiB resident against 627 MiB without the data, because it reads fewer pages. The first match on a cold cache takes 411 ms against 604 ms. Leaving the data out saves 1,476 MiB of disk and gives the same results at CPMerge's speed.
7. **MIMIC:** on one worker, 12.4×, 4.4× and 2.6× for radiology and 8.5×, 3.3× and 2.2× for discharge, at 0.7, 0.9 and 1.0. With more workers at 0.9, discharge falls below 3×.

**What limits it.** A discharge summary needs about 3,000 lookups and gives about 715 entities. With the filter and 24 workers, its component time divides like this:

- 30%: the lookup the filter speeds up;
- 28%: the rest of the Rust matcher (making candidate spans, scoring, choosing among overlaps);
- 25%: building spaCy spans and entities in Python;
- 16%: everything else in the component, including converting matches to Python objects.

The last three take as long with the filter as without it, or nearly. They also slow down more than CPMerge's lookup does when all 24 logical CPUs are busy: 2.6× from 1 to 24 workers, against 1.7×. So base loses less than the filter does, and the ratio shrinks. Setting the lookup's time to zero would give 5.0×, 4.4× and 3.8× at 1, 8 and 24 workers.

**How firm the verdict is.** At 24 workers it is clear: four runs of each build, within 2% of each other, all give about 2.5×. At 8 workers it is narrow (2.90×, with runs up to 2.7% apart). X1's larger sample gives 3.0× and 2.4×.

**For whole jobs** the gain is smaller, because the component is only part of the work. On X1's probe sample at 0.9, notes per second rose 2.2×, 1.7× and 1.3× with 1, 8 and 24 workers.

## Part C

Not run on the first night, because the filter missed the 3× rule. Started on 2026-12-19, after the maintainer dropped that rule.

### C1: speed by threshold

X2's three cells and seven thresholds, with `base`, `lookup`, `filter` (floor 0.7) and QuickUMLS in one shuffled order: 120 runs in 1 h 56 min, one pinned core, then 13 reruns in 13 min. Results: [tools/threshold-speed/results/x3/summary.md](../../tools/threshold-speed/results/x3/summary.md).

| Filter's speedup at Jaccard | 0.7 | 0.8 | 0.9 | 1.0 |
|---|---:|---:|---:|---:|
| **Over base:** abstracts | 12.5× | 9.4× | 5.1× | 2.8× |
| Radiology reports | 12.0× | 8.9× | 4.6× | 2.7× |
| Discharge summaries | 8.6× | 6.2× | 3.5× | 2.2× |
| **Over QuickUMLS:** abstracts | 40× | 33× | 24× | 15× |
| Radiology reports | 46× | 40× | 28× | 26× |
| Discharge summaries | 60× | 67× | 73× | 76× |

- **Same results as `base`** in all 21 cells and thresholds, for both `lookup` and `filter`.
- **The trend over QuickUMLS changes.** With `base`, the speedup rises with the threshold everywhere, as in X2. With the filter it falls on abstracts and radiology reports, because the filter gains most at low thresholds, and it rises only slightly on discharge summaries.
- **Seven points were rerun.** The machine was in use for part of the run, and six repeats differed by more than 5%: `lookup` on discharge at 0.7 (+29%), `base` on abstracts at 0.85 (+7%) and radiology at 0.7 (+5%), and QuickUMLS on radiology at 0.85 (−18%) and abstracts at 1.0 (−9%) and 0.7 (−5%). Both runs of each were repeated on the idle machine, and so was `lookup` on abstracts at 0.75, which has no repeat and had come out slower than `base` (0.96×, now 1.04×). Every repeat is now within 5% (largest: 4.8%). The filter's runs weren't among them. The largest change is QuickUMLS on radiology at 0.85: 65.2 ms instead of 80.2, which lowers the filter's speedup there from 39× to 32×.
- **Mention counts against QuickUMLS** differ by 1.1–3.1% at 0.70–0.80, as in X2, where the cause is explained.
- `collect.py` stops on both of these differences, so the results were written with `--force`.

### C2: MIMIC with 1 to 24 workers

X1's scaling sample (10,000 discharge summaries and 20,000 radiology reports) at Jaccard 0.9, in medspaCy's pipeline, not pinned. Wall time of the whole job, start-up included:

| Workers | base | filter | Speedup | Notes per second, base | filter |
|---:|---:|---:|---:|---:|---:|
| 1 | 685.2 s | 284.1 s | **2.4×** | 44 | 106 |
| 2 | | 150.9 s | | | 199 |
| 4 | | 84.2 s | | | 356 |
| 8 | | 55.7 s | | | 538 |
| 16 | | 41.9 s | | | 715 |
| 24 | 64.4 s | 37.4 s | **1.7×** | 466 | 803 |

- **Same results:** every run, of both builds and at every worker count, has the output hash X1 published for this sample (`bb3d2bedaa17ea40…`).
- **Component time** falls from 542 to 145 s on one worker (3.7×) and from 1,055 to 388 s over 24 workers (2.7×). By note type at 24 workers, that is 2.5× for discharge summaries and 3.6× for radiology reports, as on the first night.
- **The gain at 24 workers is larger than the first night's 1.3×,** because that sample was 15 times smaller, so start-up took a larger share of its time.
- **The filter build scales less well,** 7.6× from 1 to 24 workers against 10.6× for `base`. The job is shorter, so start-up, the tokenizer and the parent process weigh more. Going from 16 to 24 workers saves only about 11%.
- **Memory** hardly changes at 24 workers: 20.1 GiB private over all workers against 19.9.
- **X1's probe** (1,000 notes of each type, one pinned worker): component time per note falls from 40.4 to 12.1 ms for discharge summaries (3.3×) and from 7.2 to 1.5 ms for radiology reports (4.9×).
- **Repeats:** `base` at 24 workers is the median of three runs (64.0–65.4 s), the filter at 24 the median of four and at 16 of three (40.6–42.0 s). The filter's first run at 24 took 44.8 s and the other three 36.2–37.6 s. The slow run is included in the median; its cause wasn't found.

### C3: MedMentions accuracy

M7's seven Mantis Extractor configurations at Jaccard 0.7, 0.8, 0.9 and 1.0, all 4,392 documents, with the filter build (28 runs, 21 min). `base` ran on the first 400 documents.

- **Accuracy is unchanged.** Every match group in every document is the same as in the saved CPMerge runs: M7's for `--compat`, and M7a-B's (made with today's entry order) for the other configurations. So every score is the same too. The filter also equals `base` on the 400 documents in all 28 runs.
- **M7's published table shows lower scores** for the default options at 0.7 to 0.9, because it predates `rank_by_similarity`. That isn't an effect of the filter.

| Match time, filter over base, first 400 documents | 0.7 | 0.8 | 0.9 | 1.0 |
|---|---:|---:|---:|---:|
| Same tokens, all sources, no type filter | 12.7× | 9.4× | 5.1× | 3.2× |
| Own tokenizer, all sources, no type filter | 16.1× | 13.1× | 7.0× | 3.8× |
| Range over all seven configurations | 11.7–16.2× | 8.5–13.3× | 4.9–7.4× | 3.2–4.3× |

With the filter, matching all 4,392 documents takes 30.1, 14.0, 7.9 and 5.7 s at the four thresholds (same tokens, all sources, no type filter). The sources-only index needed its own filter file.

### C4: M10b's series at 0.9

M10b's Part C steps with the filter build and QuickUMLS, in 2 h 1 min. No step failed. The steps without a QuickUMLS side also ran with `base`.

**Against QuickUMLS,** both engines on the same day. M10b's ratios are from 2026-12-13:

| Measurement | Filter build | M10b |
|---|---:|---:|
| spaCy component against medspaCy's, UMLS, P7 and P6 | **22.0× and 22.4×** | 5.06× and 4.77× |
| Whole pipeline, UMLS, P7 and P6 | 2.80× and 2.45× | 2.15× and 2.02× |
| spaCy component, M6 synthetic, 10k terms, P7 and P6 | 16.8× and 17.8× | 6.5× and 6.4× |
| spaCy component, M6 synthetic, 100k terms, P7 and P6 | 9.6× and 12.1× | 6.2× and 6.7× |
| Matcher, Cosine (titles, abstracts, long) | 19–37× | 2.9–3.2× |
| Matcher, Dice | 133–147× | 11.6–13.0× |
| Matcher, Overlap (titles and abstracts; served by CPMerge) | about 5× and 3× | about 5× and 3–4× |
| Matcher, M8 synthetic, 100k and 1M terms | 25–35× | 4.9–5.9× |

**Against `base`,** same day:

| Measurement | Filter over base |
|---|---:|
| Threads, UMLS: 1 and 24 | 8.2× and 7.5× |
| Threads, synthetic 1M terms: 1 and 24 | 5.9× and 4.9× |
| Processes, synthetic 1M terms: 1 and 24 | 5.3× and 5.9× |
| New process, 50 abstracts, trusted open: UMLS and synthetic 10M terms | 5.7× and 4.0× |
| Component per abstract, UMLS (P9): matching and total | 6.9× and 5.7× (`ents`) |
| `nlp.pipe` over 2,000 abstracts, any batch size | 4.1–4.5× |
| Component per note, M6 synthetic, 10k terms: matching and total | 3.4× and 3.1× (`ents`) |
| Component per note, M6 synthetic, 100k terms: matching and total | **1.7× and 1.7×** (`ents`) |

- **Agreement with QuickUMLS is unchanged.** The report on 1,000 abstracts is identical to M10b's: no unexplained differences, 995 rounding differences with best match and 1,197 without. Entity counts in all six pipeline runs also equal M10b's.
- **Whole pipelines gain far less than the component.** On UMLS the component is now 7.0–8.5% of the pipeline's time, so a faster matcher would hardly change the total.
- **The gain is smallest on the 100k-term synthetic vocabulary:** 1.7× over `base`. The cause wasn't investigated. In `group` mode, writing 17,773 spans per note takes longer than matching, and the total gains only 1.3×.
- **Overlap is still too slow for full UMLS:** a median of 0.9 s per title, 14 s per abstract and 4 minutes per long document. The filter doesn't serve it.
- **Cost of opening:** a trusted open of the UMLS index takes 5.1 ms instead of 0.3, and 10.8 MiB of private memory instead of 3.9. Pipeline worker memory doesn't change.

### C5: all of MIMIC-IV-Note

All 2,653,149 notes at Jaccard 0.9 in medspaCy's pipeline, 24 workers, filter build. `base` wasn't run on the full corpus, so the comparison is with X1's run of 2026-12-11:

| | X1 | Filter | |
|---|---:|---:|---:|
| Wall time, start-up included | 51.1 min | **24.8 min** | **2.1×** |
| Notes per second | 865 | 1,780 | 2.1× |
| Component time over all workers | 58,837 s | 19,468 s | 3.0× |
| Discharge summaries | 27,628 s | 10,575 s | 2.6× |
| Radiology reports | 31,209 s | 8,894 s | 3.5× |
| Tokenizer time over all workers | 8,321 s | 8,449 s | |
| Peak private memory over all workers | 21.3 GiB | 21.4 GiB | |

- **The output is the same as X1's:** the same hash over every note's mentions (`e18175f06f787504…`), 431,761,665 mentions, 128,157 distinct CUIs, and no note raised an error. The task expected the hash to differ, because the default entry order has changed since.
- **The two days are comparable.** The tokenizer, which is the same in both, took within 2% of X1's time. Part of the speedup comes from Part A's lookup and other changes since X1, not from the filter alone: on C2's sample, `base` took 64.4 s against X1's 67.
- **The component is now 58% of the workers' time,** down from 81%.

## Checks at the end

- **Part A:** the nine commands of AGENTS.md pass, as do the tool tests of `mimic`, `accuracy` and `threshold-speed`.
- **The patch** applies to a clean copy of `a008db7`, its Rust tests pass there, and `tools/retrieval-eval` builds.
- **`check_results.py`** passes on everything that could be committed. **`check_no_umls.py`** reports only everyday phrases in code and comments ("out of range", "most of the time"), no vocabulary content.
- **No process started by this task is still running.** `target/x3/` holds 23 GB (git-ignored): the indexes, filter data and raw outputs of every part.

## Deviations

- **UMLS folder:** `MANTIS_EXTRACTOR_UMLS_DIR` isn't set, so the folder named in `tools/retrieval-eval/README.md` was passed directly.
- **Checking the build:** done by a start-up guard (`sitecustomize`) instead of a change to each tool.
- **Two extra builds,** `lookupb` and `split`, as described in Setup. No reported speed uses `split`.
- **MIMIC with several workers:** `run.py` runs X2's cells on a single worker only. The first runs used X1's probe sample, which contains them. Because the verdict depended on it, the exact cells were then run through a small script under `target/x3/`. The verdict uses the exact cells.
- **Repeats above 5%:** base varied by up to 17% at 1 thread and 11% at 24, because unpinned threads can land on slower cores. Those runs were repeated, the spread stayed, and the medians are reported. The same holds for the per-term variant at 0.9 (7.5%) and the filter on radiology with 24 workers (7.3%). None is near its limit of 3×.
- **The stored-list variant** was timed at floors 0.7 and 0.8 only. Its file was built at all three.
- **The patch replaces the prototype's.** The reproduction commands in the [proposal](X3-prefix-signature-proposal.md) need the older version: `git show 2157c7c:tools/retrieval-eval/x3-prefix-signature.patch`.
- **C4 also ran `base`** on the steps that have no QuickUMLS side, for a same-day comparison. That added about 8 minutes.
- **C5 is compared with X1,** not with a same-day `base` run, which would take about 50 more minutes.

## Questions

1. **Should the 3× rule on component time stop the filter?** Decided on 2026-12-19: no. The larger index is also accepted. As asked: it fails because of the component's other work, which no lookup can speed up. Matching itself is 6.8× to 8.2× faster. If matching time is what should decide, the filter passes and Part C can run as written. If whole pipelines should decide, speed up the component first (below), then measure again.
2. **Is 1.3× at 24 workers worth 1.5 GiB per index for MIMIC-sized jobs?** Decided on 2026-12-19: the size is accepted. C2 since measured 1.7× on a larger sample. As asked: at 0.7 the gain is much larger (8.5× to 12.4× on one worker), so the answer may depend on the thresholds people use.

## Suggested next steps

1. **Commit Part A.** It stands on its own.
2. **Speed up the rest of the component,** which helps with or without the filter. The two largest parts are the matcher outside the lookup and building spans in Python. They need a profile first; this run measured only their totals.
3. **Then repeat the two failing cells.** At 24 workers, the component has to drop from 31.3 to 26.5 ms per discharge summary to reach 3× today's base. At 8 workers, 0.7 ms less is enough.
4. **If the filter goes ahead,** the library milestone would:
   - store the data as optional index sections, as a build option that is on by default (decision 5), with CPMerge when it is absent;
   - use floor 0.7, the full check from term text, and the signature beside each posting;
   - keep CPMerge for Overlap and for thresholds under the floor;
   - change D4 (the file format) and need existing indexes to be rebuilt;
   - report damaged filter data as an error, as for the rest of the index.
5. **Not tried:** using the filter for only some term sizes when a threshold is just under the floor.

## Draft commit messages

Part A (`crates/core/src/ngrams.rs`, `retrieve.rs`, `index/layout.rs`, `index/layout_tests.rs`):

```
Look up query trigrams by integer key

Pack each trigram into an integer and find its postings through a hash
table built when the index opens, instead of a binary search over
strings. Results and the index format don't change.

On UMLS 2026AB, matching takes 5% less time at Jaccard 0.7 (1.05x) and
half the time at 1.0 (2.11x). Opening takes 5 ms and 4 MiB more.
```

The experiment (`docs/notes/X3-prefix-signature.md`, `tools/retrieval-eval/results/x3.md`, `tools/retrieval-eval/x3-prefix-signature.patch`):

```
Report the prefix and signature filter experiment (X3)

With the filter, matching on UMLS 2026AB is 8.2x faster at Jaccard 0.9
and 16.5x at 0.7, with the same results, for 1.5 GiB more per index.
It misses the task's rule: component time on MIMIC discharge summaries
is 2.9x faster with 8 workers and 2.55x with 24, where 3x was required.
The rest of the spaCy component limits it. Part C was not run.
```
