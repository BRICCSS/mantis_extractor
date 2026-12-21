# M8b notes: Profiling the matcher on full UMLS

Status: steps 1–5 done, measured on 2026-12-10. No library code changed.

Results: [tools/retrieval-eval/results/umls-2026AB-profiling.md](../../tools/retrieval-eval/results/umls-2026AB-profiling.md). How to reproduce: [tools/retrieval-eval/README.md](../../tools/retrieval-eval/README.md#profiling-on-real-umls-m8b).

## Summary

- **Retrieval dominates matching.** At Jaccard 0.7, `retrieve_ids` is 98.1% of matching. Rescoring is 0.7%, building entries 0.6%, and span generation, normalization, tokenizing and selection together are under 0.5%.
- **Inside retrieval at 0.7, the cost is merging posting lists, not candidates:**
  - Sorting the merged postings of the shortest lists takes 42% of all time.
  - Probing the longer lists takes about 33%.
  - Deduplicating the sorted postings takes about 8%.
  - A span merges a mean of 14,628 postings to find a mean of 0.94 candidates. Common trigrams are in about 150,000 terms each (median over query grams).
- **At Jaccard 1.0, fixed cost per query dominates.** Retrieval is still 88%, but almost none of it is merging:
  - allocating and freeing: 23%
  - checking each of the index's 1,077 term sizes against the threshold: 13%
  - building the query's trigram set: 12%
  - looking up each trigram by binary search: 10%
- **Mantis Extractor doesn't retrieve more candidates than QuickUMLS; it is faster per query.** On exactly the same 31,888 queries, SimString and CPMerge return the same candidate count for every query at 0.7 and 1.0. SimString's total time is 1.7–2.7 times CPMerge's.
- **Why the speedup is about 2×, not 10–50×:** QuickUMLS spends 95% of its matching time at 0.7 inside SimString's compiled search, and only about 5% in Python. Removing the Python could save at most about 5%. The rest of the gain has to come from a faster search, and CPMerge is about 2× faster than SimString per query. M10a's P3 assumed the reverse split.
- **SimString misses some candidates whose score is exactly the threshold.** At Jaccard 0.9 it returns fewer candidates than CPMerge for 182 of 31,888 queries (212 candidates in all), and at 0.8 for 3. It never returns more. This is most likely floating-point rounding in its minimum-overlap formula. Not checked term by term.
- **Group mode is not slower than ents mode.** Over 200 abstracts pinned to one core: 169.4 against 169.7 ms per abstract. Over 2,000 not pinned: 164.2 against 165.2. M10a's gap of about 45 ms per document doesn't reproduce. Group mode's only extra cost is writing 4 times as many spans: 0.8 ms per document, in `_write`.
- **The best gains are exact, and cheap to try first** (see [Possible improvements](#possible-improvements)):
  - Replacing the sort with a merge of the already-sorted lists targets roughly 50% of matching time at 0.7.
  - Trimming the fixed per-query cost targets about 55% at 1.0.

## Setup

- **Machine:** Intel Core i9-12900K (8 performance and 8 efficiency cores, 24 threads), 128 GB RAM, Windows 11 Pro, as in M10a.
- **Commit:** `9e7d152`. Library, bindings, CLI and component unchanged.
- **Rust:** rustc 1.100.1. `tools/retrieval-eval` release build; its release profile already keeps line tables (`debug = "line-tables-only"`), so `Cargo.toml` didn't change.
- **Python:** the `mantis-compare` environment (Python 3.11.9, spaCy 3.8.7, medspacy_quickumls 3.2, pysimstring 1.3.0) with the M10a wheel (mantis_extractor 0.0.1).
- **Profilers:**
  - samply 0.13.1, with the Windows Performance Toolkit 10.1.26100 from the Windows ADK, recorded in an administrator shell by the maintainer.
  - py-spy 0.4.4 for Python stacks.
  - Both were installed for this task with the maintainer's approval. samply is a cargo install; py-spy is a uv tool.
- **Indexes:** reused from M10a, not rebuilt: `target/m10a/mantis/umls-2026AB.mantis` and `target/m10a/quickumls-index`. Step 2's replay builds an in-memory index from the same MRCONSO and MRSTY with the same options, and checks that it finds exactly what the file index finds.
- **Text and options:**
  - The first 50 MedMentions abstracts. Step 4 uses 200 and 2,000 abstracts after a warm-up of 20.
  - QuickUMLS's stopwords (`target/m10a/stopwords.json`), window 5, minimum length 3, score overlap criteria, syntax rules.
- **Core pinning:**
  - The timed runs in the results file were pinned to logical CPU 2, a performance core. See [Deviations](#deviations).
  - The two samply recordings weren't pinned. They report shares only.
- **Outputs:** under `target/m8b` (git-ignored). The query dump there holds text from the abstracts; it isn't committed.

## Where the time goes

Matching speed, pinned: 161.9, 62.8, 17.5 and 6.4 ms per abstract at Jaccard 0.7, 0.8, 0.9 and 1.0. This matches M10a (149, 55, 16 and 6.0 ms median through Python).

Shares of samples, from [profile_stages.py](../../tools/retrieval-eval/profile_stages.py). Stages under 0.5% at both thresholds are left out:

| stage | Jaccard 0.7 | Jaccard 1.0 |
|---|---:|---:|
| retrieval (`retrieve_ids`) | 98.1% | 88.0% |
| rescoring (`reported_similarity`) | 0.7% | 2.4% |
| building entries (concept links, strings) | 0.6% | 3.7% |
| query normalization | 0.2% | 2.8% |
| span generation and syntax rules | 0.1% | 1.6% |
| tokenizer | 0.0% | 0.6% |

Inside retrieval, as shares of all samples:

| inside retrieval | Jaccard 0.7 | Jaccard 1.0 |
|---|---:|---:|
| sorting the merged postings (`sort_unstable`) | 41.8% | 3.2% |
| probing the longer lists (`retain_mut` and `seek`, lines 175–179) | 29.5% + 3.4% | 10.7% + 0.6% |
| deduplicating the sorted postings (lines 162–165) | 8.5% | 0.5% |
| allocating and freeing | 4.1% | 23.2% |
| checking each term size against the threshold (line 130) | 0.6% | 13.4% |
| query trigrams (`retrieval_grams`) | 0.5% | 11.6% |
| gram lookup by binary search (line 119) | 0.7% | 9.7% |
| runs by size (`next_of_size`) | 0.8% | 4.8% |
| copying the shortest lists (`append_to`) | 1.4% | 0.9% |

Line numbers are in `crates/core/src/retrieve.rs`. The two halves of the probing row are the inlined `retain_mut` and `seek` calls, and the closure's own lines.

## Candidate volume

From the replay (`retrieval-eval candidates`), per span, at Jaccard 0.7, 0.8, 0.9 and 1.0:

| per span (mean) | 0.7 | 0.8 | 0.9 | 1.0 |
|---|---:|---:|---:|---:|
| query grams | 16.1 | 16.1 | 16.1 | 16.1 |
| term sizes that can reach the threshold | 11.7 | 7.3 | 3.4 | 0.9 |
| postings merged (shortest lists) | 14,628 | 5,071 | 996 | 87 |
| candidates retrieved | 0.94 | 0.41 | 0.25 | 0.22 |
| concept links built | 1.45 | 0.80 | 0.55 | 0.52 |
| entries in the group | 1.17 | 0.70 | 0.53 | 0.52 |

- **The distributions are long-tailed.** At 0.7 the median span merges 3,509 postings and the p99 span 106,357. The median span retrieves no candidate; the largest retrieves 915.
- **There are 638 spans per abstract** (31,888 in all), and 15% of them repeat a normalized query already made in the same abstract.
- **The step 2 field "kept after rescoring against the threshold" doesn't exist in the matcher.** It keeps every candidate with a nonzero reported score and doesn't compare that score with the threshold again. The replay reports both counts; they differ by at most one candidate per abstract.
- **Every query visits all 1,077 term sizes** (1 to 2,862 trigrams). On average only 0.9 to 11.7 of them can reach the threshold.

## Against QuickUMLS

**The same queries.** `simstring_same_queries.py` sends the matcher's own normalized queries to QuickUMLS's SimString database. Pinned:

| Jaccard | SimString ms per abstract | CPMerge ms per abstract (replay) | ratio | candidate counts equal |
|---|---:|---:|---:|---:|
| 0.7 | 352.5 | 203.4 | 1.73 | 31,888 of 31,888 |
| 0.8 | 131.7 | 79.1 | 1.66 | 31,885 |
| 0.9 | 38.9 | 19.1 | 2.03 | 31,706 |
| 1.0 | 15.8 | 5.8 | 2.73 | 31,888 |

- **Both engines handle a similar number of candidates per span; CPMerge handles each query faster.** The ratio is a lower bound. The replay's CPMerge (in-memory index) is slower than the matcher's own retrieval: 203 against about 159 ms per abstract at 0.7, from 98% of 161.9 ms. See [Questions](#questions).
- **SimString's misses.** Where the counts differ (0.8 and 0.9), CPMerge always has more. CPMerge's results equal an exhaustive search in the core's tests (D13). So SimString leaves out some terms that reach the threshold, most likely those exactly at it, such as 18 shared trigrams of 20 at 0.9.

**QuickUMLS's own steps**, pinned, on its own spans (28,840, from spaCy's tokens):

| Jaccard | ms per abstract | SimString search | concept lookup | rescoring | other Python |
|---|---:|---:|---:|---:|---:|
| 0.7 | 308.6 | 95.2% | 1.6% | 1.0% | 2.2% |
| 0.8 | 119.8 | 91.9% | 2.3% | 1.1% | 4.7% |
| 0.9 | 40.3 | 82.3% | 4.1% | 1.7% | 11.9% |
| 1.0 | 20.5 | 69.6% | 6.2% | 2.7% | 21.5% |

"Other Python" here is everything outside the three timed steps, including span generation and selection. Against the matcher's pinned speed, QuickUMLS is 1.9× slower at 0.7 and 3.2× slower at 1.0. That is close to M10a's 2.2× and 3.9× (medians, not pinned). QuickUMLS's time excludes its spaCy parse.

## Group mode

`spacy_modes.py`: a blank pipeline with only the component, `nlp.pipe` at batch size 1,000. The component's Rust call and its `_write` are timed separately.

| run | mode | ms per abstract | Rust call | `_write` | spaCy |
|---|---|---:|---:|---:|---:|
| 200 abstracts, pinned | ents | 169.7 | 168.0 | 0.45 | 1.22 |
| 200 abstracts, pinned | group | 169.4 | 167.0 | 1.23 | 1.23 |
| 2,000 abstracts, not pinned | ents | 165.2 | 163.7 | 0.48 | 1.02 |
| 2,000 abstracts, not pinned | group | 164.2 | 162.0 | 1.24 | 0.97 |

- **The difference between the modes is in the component**, in `_write` (about 0.8 ms per abstract, for 4 times as many spans). None of it is in the bindings or spaCy.
- **py-spy agrees.** On the pinned runs, the Rust call is 99% of the Python samples in both modes. Group mode triggers more garbage collections (556 against 330 over 200 abstracts), with no measurable cost.
- **Why M10a saw a gap:** M10a's batch runs did every ents run first, then every group run, without pinning. I didn't find the cause. My guess is that the group runs landed on efficiency cores or shared the machine with something else. Not tested.

## Possible improvements

All are **exact**: the candidate set for every query and the match results stay the same (R8, D13). They're ranked by the time they target at the default threshold, 0.7.

1. **Merge the shortest lists without sorting.**
   - *What would change:* the shortest lists are already sorted. A k-way merge (a small heap, or pairwise merges), counting repeats as it goes, would replace `append_to`, `sort_unstable` and the dedupe loop.
   - *Targets:* sorting 41.8%, deduplicating 8.5% and copying 1.4% at 0.7: about 52%. At 1.0, about 5%.
   - *Estimated gain:* 1.4–1.7× at 0.7, about 1.3× at 0.8, little at 1.0.
   - *Basis:* if the merge does half to a third of the sort's work, 25–35% of all time goes. Per size there are about 1,250 postings from a few lists, so a merge needs about N·log k comparisons against the sort's N·log N. Not measured.
   - *Can it change results?* No. It yields the same (term, count) pairs in the same order.
2. **Trim the fixed per-query cost.** Four independent changes:
   - *What would change:*
     - Visit only the term sizes that can reach the threshold. For Jaccard, sizes from ⌈t·q⌉ to ⌊q/t⌋ for a query of q grams, with known bounds for the other measures. Find the window by binary search in the size list and keep the exact `min_overlap` check inside it.
     - Reuse the per-call buffers (`lists`, `slices`, `merged`, `candidates`, `found`) across the spans of one call.
     - Build query trigrams without one `String` per trigram, for example as sorted fixed-size keys.
     - Cache gram lookups within a call, since overlapping windows repeat the same words.
   - *Targets:* at 1.0, the size check 13.4%, allocating 23.2%, trigrams 11.6% and lookup 9.7%: about 58%. At 0.7, about 6%.
   - *Estimated gain:* 1.8–2.2× at 1.0, about 1.3× at 0.9, about 5% at 0.7.
   - *Basis:* those shares, assuming the size check and allocations mostly go and the lookup and trigram costs halve.
   - *Can it change results?* No. The size window only skips sizes for which `min_overlap` returns `None`.
3. **Probe the longer lists less.**
   - *What would change:* a different way to count hits in the longer lists, for example merging instead of galloping when candidates are dense, or a skip-based merge (Li, Lu and Lu 2008, MergeSkip and DivideSkip) that never copies the short lists at all.
   - *Targets:* probing, 33% at 0.7, 11% at 1.0.
   - *Estimated gain:* uncertain, 1.1–1.3× at 0.7.
   - *Basis:* the share alone. Step 2 didn't count candidates after the merge, before probing, and the right choice depends on that number. A counter in the replay could measure it, but it needs the posting lists themselves (about 6 GB for these queries).
   - *Can it change results?* No, if exact. A skip-based merge would replace both 1 and 3, so it's worth weighing against them together.
4. **Retrieve each distinct query once per call.**
   - *What would change:* keep the candidates of each normalized query for the rest of the document.
   - *Targets:* the 15% of spans whose query repeats.
   - *Estimated gain:* up to 1.15× at every threshold.
   - *Basis:* the repeat rate. Repeated queries may be cheaper or costlier than average; not measured.
   - *Can it change results?* No: the same query gives the same candidates.
5. **Everything outside retrieval.** Rescoring, entries, normalization, spans, tokenizing and selection are 1.6% at 0.7 and 11.4% at 1.0. Not worth tuning before 1 and 2.

If 1 and 2 hold up, Jaccard 0.7 would go from about 162 to about 100–120 ms per abstract, roughly 2.6–3.1× QuickUMLS. Jaccard 1.0 would go to about 3 ms.

**Group mode needs no work.** The migration guide (M6.5) can treat the two modes as equally fast.

## Deviations

- **Profiler setup.**
  - samply on Windows needs `xperf` from the Windows Performance Toolkit and an administrator shell. The maintainer installed the ADK and ran the recordings from `target/m8b/record.ps1`.
  - samply didn't load the tool's PDB: the executable names it by a relative path, and samply was started from another folder. [profile_stages.py](../../tools/retrieval-eval/profile_stages.py) resolves addresses itself with Windows' `dbghelp.dll`, inlined frames and source lines included.
  - I also installed rustup's `llvm-tools` component while looking for a symbolizer. It turned out not to be needed; `rustup component remove llvm-tools` removes it.
- **Two rounds of recordings.** The first pair ran while the 2,000-document step 4 run was using another core. I then rebuilt the tool, so they no longer matched its PDB. The second pair, recorded with nothing else running, gives the tables above. Both pairs give the same shares within one percentage point.
- **Pinning.** Not asked for. I added it after a first unpinned replay ran at 271 ms per abstract and the matcher at 162, which suggested an efficiency core. Pinned runs are in the results file; the first unpinned 2,000-document step 4 run is kept there and labeled.
- **Step 2 used a replay instead of counters in the library.** The core's public API (`load_rrf_files`, `InvertedIndex`, `CandidateRetriever::retrieve`, `SpanRules::visit_spans`, `BuildOptions::normalize_query`, `Measure::reported_similarity`, `ConceptStore::concepts`) was enough. So no library change, and no stop-and-ask, was needed. The replay copies two private helpers into the tool (`retrieval_grams`, `min_overlap`) to count posting-list lengths, and its groups are checked against `Matcher` at every threshold.
- **Step 3 goes further than asked.** `candidates --dump` writes the normalized queries to `target/m8b`, so SimString can be timed on exactly the matcher's queries. The dump holds text from the abstracts and isn't committed.
- **QuickUMLS runs one threshold per process.** With timers wrapped around its SimString reader, a second `QuickUMLS` matcher in the same process found no candidates at all. The cause is in pysimstring: with no QuickUMLS involved, a second reader opened on the same SimString file while the first is still alive silently returns nothing. M10a's grid wasn't affected; its later option sets found groups normally.
- **Step 4 was profiled with timers and py-spy's Python stacks.** `py-spy --native` panicked on Windows. The timers already split the time between the Rust call, `_write` and spaCy.
- **Files changed:** `tools/retrieval-eval/src/main.rs` (two commands registered) and `tools/retrieval-eval/README.md` (a new section).
- **Files added:**
  - in `tools/retrieval-eval`: `src/profile.rs`, `profile_stages.py`, `quickumls_profile.py`, `simstring_same_queries.py` and `spacy_modes.py`
  - the results file
  - these notes
- **Long runs:** no run took over half an hour. The longest was the replay, at about 4 minutes.

## Questions

1. **Which improvements should the tuning task include?** I'd start with 1 and 2. They're exact and local to `retrieve_ids`, and together they target roughly 50% of matching time at 0.7 and over 50% at 1.0. Then measure again before choosing between 3 and a skip-based merge. Item 4 is small and independent.
2. **Should SimString's missed candidates at exact thresholds be recorded as a deviation from QuickUMLS?** Mantis Extractor finds slightly more at 0.8 and 0.9 (182 of 31,888 queries at 0.9). The agreement tests at those thresholds would show it as Mantis Extractor-only matches. This could go in `docs/reference/quickumls-behavior.md` or D12, which I didn't edit.
3. **Two independent opens of one index file in one process: should a test cover them?** The pysimstring failure above was silent. Our existing tests cover other processes opening a file, threads sharing one `Matcher`, and reload. None opens the same file twice in one process with both alive and queries both. The same goes for two spaCy pipelines with the component on one index, since the component shares one `Vocabulary` per path. A small follow-up task could add these to Rust, Python and the component's tests. Benchmark tools should also check that each timed cell found a sensible number of groups, since a silent empty result looks like a speedup.
4. **Should future benchmarks pin cores?** M7's and M6.5's numbers would be steadier pinned, or with the runs being compared interleaved. M10a's group-mode gap may be this effect.
5. **The replay is about 1.3× slower than the matcher's own retrieval** (203 against 159 ms per abstract at 0.7, both pinned) on the same byte layout and code. I didn't find out why. It doesn't affect the counts or the shares, only the SimString ratio, which is therefore conservative.
