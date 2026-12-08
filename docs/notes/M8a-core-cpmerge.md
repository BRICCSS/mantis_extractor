# M8a: exact CPMerge retrieval in the core

## Summary

`InvertedIndex` retrieval now uses exact CPMerge over postings grouped by term size. The old counting retriever is kept unchanged as a test-only oracle. The two retrievers return identical term-ID lists in 178,560 randomized cases and in 10,000 timed queries against synthetic vocabularies of up to 1,000,000 terms.

On a 1,000,000-term synthetic vocabulary, the median query time at Jaccard 0.7 fell from 6.6 ms to 26 µs (258×). The 99th percentile fell from 18.2 ms to 143 µs. The M3.5 matching steps on 500 MedMentions documents fell from about 35 minutes to 36 seconds (tokenizer-eval) and from about 20 minutes to 24 seconds (spaCy tokens), and all five match files are byte-for-byte identical to the M3.5 outputs.

The public API, the `CandidateRetriever` trait and matching behavior are unchanged. No dependencies were added. All nine AGENTS.md commands pass.

## Design

**Layout.** Each gram maps to a `Postings` value with two vectors:

- `ids`: the term IDs containing the gram, sorted by (term size, term ID).
- `runs`: one (size, start) pair per distinct term size in that list, in ascending size order.

To find the terms of size `l` in a gram's list, the retriever binary-searches `runs` and takes the slice that runs until the next run starts. Within the slice, IDs are ascending, so the remaining lists can be checked by binary search. The index also keeps the sorted distinct term sizes of the vocabulary (29 in the synthetic vocabularies).

I chose this layout over keying lists by (size, gram) for two reasons:

- It keeps one hash lookup per query gram. The per-size step is a binary search over a short `runs` vector (17 entries per gram on average at 1M terms).
- It adds only 16 bytes per (gram, size) pair. Keying by (size, gram) would store a gram string per pair, which costs more memory, or would need an interned gram ID.

The build pushes IDs in ascending order and then applies a stable sort by size. Each run therefore stays sorted by ID with no second sort.

**Retrieval.** `threshold <= 0` still returns every term ID. Otherwise, for a query with `|X|` grams (the same occurrence-numbered multiset as before, reference §2), the retriever does the following for each distinct term size `l`:

1. `τ` is the smallest `c` in `1..=min(|X|, l)` with `Measure::retrieval_from_counts(c, |X|, l) >= threshold`. If `c = min(|X|, l)` fails, the size is skipped and none of its postings are read. NaN, infinite and above-one thresholds skip every size.
2. The query's lists for size `l` are sorted by length. Missing grams and missing sizes count as empty lists.
3. The shortest `|X| − τ + 1` lists are concatenated, sorted and run-length counted into (ID, count) candidates. By pigeonhole, every term with at least `τ` hits appears in one of them.
4. Each remaining list is checked by binary search. A candidate is dropped as soon as `count + lists left < τ`.
5. Every surviving candidate is rechecked with the full count, using the same function and comparison as the old code (`score >= threshold`).

Results from all sizes are collected and sorted by term ID. The query grams are sorted before use, so hash-map order never affects list order. That order could not change the result set anyway, because the algorithm is exact.

Exactness does not depend on the measures being monotone in the overlap count. `τ` is defined as the first passing count, so any count below it fails by construction, and every accepted ID is rechecked with its exact count.

**No panics.** Postings stay `usize`, so no term-count limit or narrowing check is needed. Slicing uses run boundaries the build computed, and `query_size − τ + 1` is safe because `1 ≤ τ ≤ |X|`.

## Equivalence testing

All of these tests live in `crates/core/src/retrieve.rs`:

- `postings_equal_exhaustive_search`: the existing test, unchanged. It compares against direct `retrieval_similarity` over every term.
- `cpmerge_equals_oracle_on_random_vocabularies`: three seeded vocabularies of 200, 1,000 and 3,000 terms, built with a hand-written SplitMix64 generator.
  - The alphabet includes `é`, a combining acute, `猫`, `😀`, the pad mark U+0001 and the digit `2`, so that gram suffixes collide.
  - Terms are repeated-letter runs, multi-word terms, short terms (empty up to three characters) and longer words.
  - Queries: 620 in total. Each set includes the empty string, vocabulary terms, one-character substitutions, insertions and deletions, random short strings, and random terms.
  - Every query is tested with all four measures and 18 thresholds per measure:
    - fixed values: 0, 0.1, 0.5, 0.7, 0.9, 1.0, 2/3, 0.75, 1/3 and 0.8
    - out-of-range values: −1, 1.5, NaN and +∞
    - four thresholds placed exactly at achievable scores for that query, computed with `retrieval_from_counts`.
  - That gives 178,560 cases, all identical to the oracle. The test asserts that more than a quarter of the cases return some but not all terms. It runs in about 1 s in a debug build.
- **Mutation check (manual, not committed):** I introduced each of three off-by-one bugs in turn:
  - merging one list too few
  - pruning with `>` instead of `>=`
  - starting the `τ` search at 2

  Both tests failed for each one.
- The timing test below also asserts that the retrievers' results are equal for every timed query (10,000 queries, 2 vocabularies × 5 settings).
- All M1, M2 and M3 tests pass unchanged.

## Timing

Command: `cargo test --release -p speed-metal-oxide --lib -- --ignored --nocapture timing` (Windows x64, release build, one thread).

**Workload:**

- **Vocabulary:** seeded synthetic terms of 1–4 words, each word 1–4 two-letter syllables from a list of 77, so trigram sharing is heavy.
- **Queries:** a fixed set of 1,000:
  - 40% vocabulary terms
  - 40% one-character edits of vocabulary terms
  - 20% new random terms

  Times are per `retrieve` call. "Old" is the oracle.

The vocabulary generator can repeat a term, which inflates the hit counts slightly. Because the old and new retrievers see the same vocabulary, the comparison is unaffected.

**100,000 terms** (4,130 grams, 1,204,397 postings, 78,412 size runs)

| Measure | Threshold | Old median µs | Old p99 µs | New median µs | New p99 µs | Median speed-up | Mean hits |
|---|---:|---:|---:|---:|---:|---:|---:|
| Jaccard | 0.7 | 567.1 | 1,533.5 | 7.6 | 37.5 | 74.6× | 4.7 |
| Jaccard | 0.9 | 575.7 | 1,624.5 | 3.7 | 11.6 | 155.6× | 4.5 |
| Dice | 0.7 | 577.1 | 1,562.4 | 13.0 | 48.6 | 44.4× | 4.8 |
| Cosine | 0.7 | 573.3 | 1,528.6 | 14.2 | 66.6 | 40.4× | 5.1 |
| Overlap | 0.7 | 568.3 | 1,579.1 | 30.2 | 138.5 | 18.8× | 22.6 |

**1,000,000 terms** (5,508 grams, 12,071,102 postings, 95,125 size runs)

| Measure | Threshold | Old median µs | Old p99 µs | New median µs | New p99 µs | Median speed-up | Mean hits |
|---|---:|---:|---:|---:|---:|---:|---:|
| Jaccard | 0.7 | 6,598.8 | 18,249.0 | 25.6 | 143.1 | 257.8× | 30.5 |
| Jaccard | 0.9 | 6,417.8 | 17,534.2 | 6.1 | 26.6 | 1,052.1× | 30.3 |
| Dice | 0.7 | 6,525.4 | 17,691.9 | 72.2 | 427.2 | 90.4× | 31.1 |
| Cosine | 0.7 | 6,548.7 | 17,850.7 | 84.3 | 501.7 | 77.7× | 33.7 |
| Overlap | 0.7 | 6,516.9 | 17,909.1 | 243.4 | 1,558.2 | 26.8× | 182.1 |

Index build time rose from 1.65 s to 1.86 s at 1M terms because of the per-gram sort. The old retriever's time is flat across measures and thresholds, because it reads every posting of every query gram. The new retriever's time tracks how narrow the size range and `τ` are. Overlap gains least because its denominator is `min(|X|, l)`, so every larger term size stays reachable.

**M3.5 rerun** (500 MedMentions documents, 74,259-row vocabulary, QuickUMLS defaults, `target/m35` from the M3.5 run):

| Step | M3.5 (README) | M8a |
|---|---:|---:|
| 3: tokenizer-eval, B and two A tokenizers, syntax and ignore-syntax runs | about 35 min | 36.0 s |
| 4: `match_tokens`, spaCy tokens | about 20 min for both | 11.4 s + 12.2 s |

I compared `matches.{b,a-whitespace,a-bert,spacy,spacy-nopos}.json` and the three Rust token files with `cmp` against copies saved before the rerun, and all of them are identical. I restored `timing.rust.json`, the tokenization-only timing, from the copy so that the M3.5 numbers stay as recorded. `target/` is git-ignored, so the repository is unaffected.

## Memory

These estimates come from allocated capacities in the timing test. They count posting and size vectors, gram strings and hash-table slots, but not hash control bytes or allocator overhead.

| Vocabulary | Old | New |
|---|---:|---:|
| 100,000 terms | 13.6 MiB | 12.7 MiB |
| 1,000,000 terms | 149.2 MiB | 109.7 MiB |

The layout itself adds about 16 bytes per size run (1.5 MiB at 1M terms), 24 bytes per gram for the larger table value, and the sorted distinct sizes. The net drop comes from calling `shrink_to_fit` on each list after the build, which removes the growth slack the old `Vec::push` build left behind. The postings themselves are unchanged: 8 bytes × 12.07M = 92 MiB at 1M terms.

## Deviations

- The oracle is a separate test-only type, `OracleIndex`, rather than a second method on `InvertedIndex`. Its build and `retrieve` code is the old code, unchanged. It needs its own posting map because the new index stores its lists in a different order, and keeping the old build means the test also checks the new index build.
- The timing harness is an `#[ignore]`d test inside `retrieve.rs`, not a core `examples/` program. It needs the private oracle and the index internals for memory counts.
- Postings were not narrowed to `u32`. See question 1.
- `git diff` touches `crates/core/src/retrieve.rs` and adds this file. After the task, at the maintainer's request, it also updates the step times in `tools/tokenizer-eval/README.md`, adds an M8a row to `docs/plan.md`, and adds a revision note to the draft `docs/tasks/M8-retrieval-and-performance.md`. Nothing else listed as out of scope was changed.

## Questions

1. **`u32` postings.** Narrowing would halve posting memory (about 92 MiB to 46 MiB at 1M terms). `InvertedIndex::new` returns `Self`, so there is no error path for a vocabulary over 4,294,967,295 terms without an API change. Should this wait for the D4 on-disk format, where the limit can be checked at build time?
   **Maintainer answer (2026-12-07):** yes. TODO after D4: consider `u32` postings, with the term-count limit checked when the index is built. Possibly a good win.
2. **M3.5 README timings.** `tools/tokenizer-eval/README.md` still says steps 3 and 4 take about 35 and 20 minutes. I left it as written, as a record of M3.5. Should it be updated?

## Suggested next steps

- **TODO (after D4):** consider `u32` postings (question 1). Check the limit when the index is built and report it as an error, not a panic.
- With matching now under a minute per 500 documents, the full 4,392-document MedMentions run (M7, and the M3.5 note's suggestion) is practical.
- In M8, use this retriever as the CPMerge implementation behind the trait. The randomized test and the `OracleIndex` can serve as the equivalence harness for the Faerie-style retriever.
- Profiling candidates if more speed is needed: the merge step (sort of concatenated lists) dominates at low `τ`, especially for Overlap, and a heap-based k-way merge or a per-query reusable count buffer could help.
