# M8 notes: Retrieval algorithms and performance

Status: done, apart from one item of step 5 (see Questions). Step 1 was reviewed on its own; steps 2–4 decided D13 and Faerie was removed; steps 6 and 7 were measured on 2026-12-09 with CPMerge only.

## Step 1: retriever interface

### The trait

`CandidateRetriever` (`crates/core/src/retrieve.rs`) now reports a damaged index:

```rust
pub trait CandidateRetriever {
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64)
    -> Result<Vec<u32>, Damaged>;
}
```

- The result is term IDs in ascending order without repeats. The query is already normalized. All implementations must be exact (D13), so they return the same IDs.
- `Damaged` was `pub(crate)`. It is now a public unit error type (`mantis_extractor::Damaged`, with `Display` and `std::error::Error`), so a public trait can name it. Its message matches `MatchError::DamagedIndex`, and the existing `From<Damaged> for MatchError` is unchanged.
- CPMerge is one implementation: `CpMerge<'a>(&'a Index)` (crate-private) wraps `retrieve_ids`, which is otherwise unchanged. The public `InvertedIndex` delegates to `CpMerge`, so it now returns `Result<Vec<u32>, Damaged>` too (always `Ok` for an index built in memory).
- No per-document entry point yet. Step 2 decides whether Faerie needs one.

### How `Matcher` chooses a retriever

A value stored in `Matcher`, not a field of `MatchOptions`:

- New public enum `RetrievalAlgorithm` with one variant, `CpMerge` (the default). It is `#[non_exhaustive]`, so adding `Faerie` in step 2 isn't a breaking change.
- `Matcher` has a `retrieval: RetrievalAlgorithm` field, set to the default by every constructor. `Matcher::with_retrieval(self, RetrievalAlgorithm) -> Self` changes it, and `Matcher::retrieval()` reads it. `Matcher` stays non-generic.
- `match_tokens` turns the enum into a retriever over the current index once per call (`CpMerge(&index)`), and `match_span` calls it through `&dyn CandidateRetriever`. One virtual call per span costs nothing measurable next to the retrieval itself.

Why in `Matcher` rather than `MatchOptions`:

- The algorithm describes how an index is searched, not what a match means. If Faerie needs a structure built at open time (step 2 allows one), it belongs with the index in `Matcher` and must be rebuilt on `reload()`. A per-call option would have to build it lazily or for every algorithm.
- `MatchOptions` is built with full struct literals in the CLI (`crates/cli/src/main.rs`, `crates/cli/examples/match_tokens.rs`) and the Python bindings. A new field would touch all of them and add a conflict point with M5, which also works in this area. The builder method touches none of them.
- No Python or CLI option was added, as the task says. Step 4 can open the same index twice with different algorithms.

### Tests

- Existing retrieval tests (`postings_equal_exhaustive_search`, `cpmerge_equals_oracle_on_random_vocabularies`, the ignored timing tests) and `index_matches_brute_force_on_vocabulary` updated to the new return type. The test-only `OracleIndex` implements the new trait. The test-only `Opened` wrapper in the timing test was replaced by `CpMerge`.
- New `matcher::tests::retrieval_algorithm_is_chosen_by_value`: the default is CPMerge, and choosing it explicitly gives identical groups.
- All nine AGENTS.md commands pass. `tools/index-eval` also compiles and its tests build (`cargo test --no-run` in that folder).

### Files changed

- `crates/core/src/retrieve.rs`: trait signature, `RetrievalAlgorithm`, `CpMerge`, `InvertedIndex` delegation, test updates.
- `crates/core/src/matcher.rs`: `retrieval` field, `with_retrieval`, `retrieval()`, `match_span` calls the trait, new test.
- `crates/core/src/index/layout.rs`, `crates/core/src/index/mod.rs`: `Damaged` made public, with `thiserror::Error`.
- `crates/core/src/lib.rs`: exports `Damaged` and `RetrievalAlgorithm`.
- `crates/core/tests/core_matcher.rs`: new return type.
- `tools/index-eval/src/main.rs`, `tools/index-eval/src/tests.rs`: two call sites adapted to the new return type so the isolated tool still builds. No behavior change.

### Deviations so far

- `tools/index-eval` was edited (two lines each) only to follow the public trait change. The task doesn't list it as in scope or out of scope.
- `Damaged` became public API. The task allowed "`Damaged` (or an equivalent)". This was the smallest option.

## Step 2–4: Faerie and the retrieval decision

### Summary

- **Faerie is implemented, exact, and slower everywhere we measured.** On the 100k-term vocabulary it took 1.9–5.4 times CPMerge's time (geometric mean per text type) and was faster in 1 of 96 cells. On the 10M-term vocabulary it took 11–42 times as long and was never faster. The gap widens as the vocabulary grows and as the threshold drops.
- **Decision (D13, 2026-12-09):** CPMerge is the only retriever. Faerie won on no workload, so it was removed. Its last version, with the `bench` command that compared the two, is in commit `3477f16`.

### Faerie retriever

- `crates/core/src/faerie.rs`, over the unchanged M4 layout. Nothing is built at open time; per-document state is freed when the call returns.
- One pass over a whole document's gram lists per term size: spans grouped by their minimum overlap `tau`, one min-heap per group, lazy-count pruning with galloping seeks (MergeSkip). The module comment has the details.
- Identical normalized queries in one document are answered once.

### Retriever interface (changes since step 1; removed with Faerie, see below)

- `CandidateRetriever` gained `retrieve_all(&self, queries: &[&str], measure, threshold) -> Result<Vec<Vec<u32>>, Damaged>`: one answer per query, each identical to `retrieve`. The default implementation calls `retrieve` per query; Faerie overrides it.
- `RetrievalAlgorithm` gained `Faerie` (documented as experimental). `per_document()` (crate-private) says whether the engine hands an algorithm a whole document's spans at once.
- **After merging M5:** the algorithm is chosen per `Vocabulary` (`Vocabulary::with_retrieval`; `Matcher::with_retrieval` delegates). `RetrievalAlgorithm::over` is the one place an algorithm becomes a retriever. In `extractor::run`, a per-document source collects its `(span, query)` pairs during span generation and calls `retrieve_all` once after it; per-span sources still match span by span. Output order is unchanged, because each source's groups are kept in generation order before overlap resolution.

### Tests

- `retrieve::tests::faerie_documents_equal_oracle`: Faerie's per-document answers equal the oracle's for every query, on three seeded vocabularies (200, 1,000 and 3,000 terms) with 90 documents in all, for all four measures and thresholds 0, 0.3, 0.5, 2/3, 0.7, 0.75, 0.8, 0.9 and 1.0, plus thresholds placed exactly on score boundaries.
- `index::layout_tests`: on the clean file, `Matcher` with Faerie gives exactly CPMerge's groups. Faerie also runs over every hostile and damaged file case, trusted and validated, and none panics.
- `matcher::tests::retrieval_algorithm_is_chosen_by_value`: `Matcher` with Faerie gives CPMerge's groups.
- `extractor::tests::several_sources_with_faerie_equal_each_source_alone` (added with the M5 merge): 2–4 sources, about half of the vocabularies on Faerie, mixed with CPMerge and sometimes shared. Output equals the pre-M5 oracle for 600 calls.
- The long-running `threads_share_one_matcher` and `reload_while_matching` tests in `crates/core/tests/parallel.rs` run both retrievers (ignored by default; see the tool README).

### Measurements

Machine: 12th Gen Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro, rustc 1.100.1, release build. One thread, after an untimed warm-up pass (warm page cache). Default options apart from measure and threshold. Full tables: [tools/retrieval-eval/results/benchmark-100000.md](../../tools/retrieval-eval/results/benchmark-100000.md) and [benchmark-10000000.md](../../tools/retrieval-eval/results/benchmark-10000000.md).

**Synthetic 100,000 terms.** Geometric mean of Faerie ÷ CPMerge time over 16 cells (4 measures × thresholds 0.7, 0.8, 0.9, 1.0):

| Text | Length | Faerie ÷ CPMerge | Cells where Faerie is faster |
|---|---|---:|---:|
| MedMentions | title | 1.86 | 1 |
| MedMentions | abstract | 2.32 | 0 |
| MedMentions | long | 2.07 | 0 |
| synthetic | title | 3.62 | 0 |
| synthetic | abstract | 5.35 | 0 |
| synthetic | long | 4.44 | 0 |

**Synthetic 10,000,000 terms** (MedMentions text only):

| Text | Length | Cells | Faerie ÷ CPMerge | Cells where Faerie is faster |
|---|---|---:|---:|---:|
| MedMentions | title | 16 | 11.09 | 0 |
| MedMentions | abstract | 16 | 20.52 | 0 |
| MedMentions | long (Jaccard, Dice) | 8 | 42.41 | 0 |

Where the gap is smallest and largest:
- **Smallest at threshold 1.0** (1.2–3.0 times at 100k, 2.2–7.6 times at 10M) and with **Overlap** (1.0–1.9 times), where both algorithms read nearly the same lists. The one cell Faerie won is MedMentions titles, Overlap 1.0 (61.9 against 63.4 ms p50).
- **Largest at thresholds 0.7–0.8 with Jaccard, Dice and Cosine**: up to 16 times at 100k and over 130 times at 10M, Not profiled. A likely cause is that CPMerge's per-span pruning skips most of each long gram list, while Faerie's shared pass reads every list an active span uses.

**Memory and cold cache (100k terms).** Opening costs the same for both (0.07 MiB private). Matching adds about 12 MiB private for both. On a cold cache, the first match took 58 ms with CPMerge and 89 ms with Faerie; warm, 8 and 22 ms.

**Not completed.** The 1M-term benchmark and the 10M-term synthetic-text run stopped partway (the process ended overnight) and wrote no report; their logs and the 1M and 10M indexes were deleted. They are not needed for the decision: the 100k and 10M results point the same way, with Faerie further behind at 10M. Rebuild with the README's commands if wanted.

**QuickUMLS (step 5)**, with the default retriever: [tools/retrieval-eval/results/quickumls.md](../../tools/retrieval-eval/results/quickumls.md). On synthetic 100k and 1M vocabularies, Mantis Extractor matched abstracts 3.8–4.2 times as fast and long documents 4.3–4.6 times as fast as QuickUMLS's `_match`, with a smaller index on disk.

### Recommendation

- **Default: CPMerge.** It is faster in 95 of 96 cells at 100k terms and in every cell at 10M, with equal memory.
- **Faerie: removed.** It wins clearly on no workload, so D13's condition for keeping it as an option isn't met. The maintainer decided to remove it within M8, overriding the task's out-of-scope note.

### Faerie removal

After commit `3477f16` (the last commit with Faerie):
- Deleted `crates/core/src/faerie.rs`, the `RetrievalAlgorithm::Faerie` variant, `CandidateRetriever::retrieve_all`, `RetrievalAlgorithm::per_document` and the per-document path in `extractor::run`. `retrieve.rs`, `extractor.rs`, `matcher.rs`, `lib.rs`, `index/mod.rs` and `index/layout.rs` are again identical to `main`, as are their tests and the `match_tokens` example (whose `--retrieval` flag is gone).
- `RetrievalAlgorithm` stays, with one variant, and stays `#[non_exhaustive]`, so `Vocabulary::with_retrieval` and `Matcher::with_retrieval` keep working and a future retriever is not a breaking change.
- `crates/core/tests/parallel.rs`: the threads and reload tests run CPMerge only.
- `tools/retrieval-eval`: the `bench` command and its helpers were removed; every other command runs CPMerge only. The README points to `3477f16` for reproducing the D13 tables.

### Deviations

- The per-document path moved from `Matcher::match_tokens` to `extractor::run` when M5 was merged in, because M5 made `Matcher` a one-source extractor.
- Only the 100k-term vocabulary has the full step 4 matrix; 1M is missing and 10M covers MedMentions text only (see "Not completed").

## Steps 6–7: parallel, long-running and large-index measurements

Measured on 2026-12-09 after Faerie was removed, so every number is CPMerge. Same machine as above (i9-12900K, 16 cores and 24 threads, 128 GB RAM, Windows 11 Pro, rustc 1.100.1, release build). Text: 50 MedMentions abstracts, Jaccard 0.7, default options, warm page cache. Real UMLS wasn't used (`MANTIS_EXTRACTOR_UMLS_DIR` isn't set on this machine), so step 7 uses the synthetic 10M-term vocabulary, as the task allows. Full tables: [build.md](../../tools/retrieval-eval/results/build.md), [parallel.md](../../tools/retrieval-eval/results/parallel.md), [python-threads.md](../../tools/retrieval-eval/results/python-threads.md) and [large.md](../../tools/retrieval-eval/results/large.md).

### Builds (R7.2)

| Requested terms | Distinct terms | Concepts | Generate s | Build s | File MiB | Peak resident MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1,000,000 | 876,105 | 400,241 | 3.3 | 8.9 | 269.3 | 1,109 |
| 10,000,000 | 8,320,195 | 4,000,790 | 38.8 | 105.5 | 2,449.0 | 9,642 |

Build time covers writing, flushing, fully validating and swapping in the file. The 100k-term index was kept from the D13 benchmark and not rebuilt, so it has no row.

### Parallel scaling (R7.1, R2.7), 1M terms

| Threads or processes | Rust threads, docs/s | Speed-up | Processes, docs/s | Speed-up | Python threads, docs/s | Speed-up |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 125.6 | 1.00 | 127.7 | 1.00 | 124.8 | 1.00 |
| 2 | 243.8 | 1.94 | 243.6 | 1.91 | 238.8 | 1.91 |
| 4 | 464.3 | 3.70 | 447.5 | 3.50 | 456.7 | 3.66 |
| 8 | 870.7 | 6.93 | 857.6 | 6.72 | 818.9 | 6.56 |
| 16 | 1,239.5 | 9.87 | 1,339.0 | 10.48 | 1,213.4 | 9.73 |
| 24 | 1,544.3 | 12.29 | 1,742.1 | 13.64 | 1,409.2 | 11.29 |

- **Near-linear to 8,** then flatter. Past 8 the machine's efficiency cores and hyper-threads take over, so 16 and 24 are not 16 and 24 full cores.
- **Every thread and process returned the single-thread results** (compared by digest).
- **Processes share the index.** Each process holds about 36 MiB resident and under 4 MiB private, whatever the count, because the mapped index pages are shared.
- **Python releases the GIL.** Threads calling `Matcher.match` scale almost as well as Rust threads; one Python thread matches at the same speed as one Rust thread.

### Large index (R7.3), 10M terms

Median of 3 new processes each.

| Open | Open ms | Private added by open, MiB | Docs/s | Private after matching, MiB | Resident after matching, MiB |
|---|---:|---:|---:|---:|---:|
| validated | 1,396.1 | 4.8 | 69.5 | 8.3 | 2,456.1 |
| trusted | 0.3 | 4.8 | 68.0 | 8.4 | 68.9 |

- **A trusted open is instant** and reads almost nothing: resident memory grows only with the pages matching touches. A validated open reads the whole 2.4 GB file, which is why its resident memory is the file size.
- **Matching speed on 10M terms** is about half the speed on 1M terms (68–70 against 126 documents/s), with the same text and options.

### Long-running tests

Run as the tool README describes. All pass.

- `threads_share_one_matcher`: 24 threads × 3 rounds × 240 cases in 6.6 s, all equal to the single-thread results.
- `processes_share_one_index_file`: 8 processes agree with the single-process results.
- `reload_while_matching`: 8 threads matched during a rebuild and `reload()`. Of 3,584 matches, 2,041 used the old index and 1,543 the new one; none failed, and none mixed the two.
- Python `test_threads_calling_match_overlap_in_time`: passes.

## Summary

- **Retrieval (D13):** CPMerge is the only retriever. A Faerie-style retriever was built, proven exact and benchmarked; it was slower in 95 of 96 cells at 100k terms and in every cell at 10M terms, so it was removed. Commit `3477f16` holds its last version.
- **Retriever interface:** `CandidateRetriever` returns `Result<Vec<u32>, Damaged>`. The algorithm is a `RetrievalAlgorithm` value chosen per `Vocabulary` (since M5), with one variant, `CpMerge`, and stays `#[non_exhaustive]`.
- **Parallel use works and scales:** about 7 times faster on 8 threads or processes, with identical results, a shared index across processes and the GIL released in Python.
- **Large vocabularies:** a 10M-term index builds in under 2.5 minutes with under 10 GB of RAM, opens trusted in 0.3 ms, and matches abstracts at about 70 documents/s.
- **QuickUMLS (step 5):** about 4 times as fast as QuickUMLS's `_match` on synthetic 100k and 1M vocabularies ([results](../../tools/retrieval-eval/results/quickumls.md)).

## Questions

1. **`performance-predictions.md`.** **Answered by the maintainer: fill in what the data allows.** Done on 2026-12-09: P4 held; P3 is provisionally wrong (about 4× against a 10–50× prediction); P1, P2 and P5 concern code M4 and M8a replaced and are marked accordingly.
2. **Real UMLS.** **Answered by the maintainer: required before the first release, on the current UMLS release, but not in M8.** Moved to M10 in [plan.md](../plan.md), to keep this milestone's scope to code.

## Suggested next steps

- Before the first release (M10): the large-index measurements and QuickUMLS comparison on the current UMLS release, which also settle P1, P3 and P5.
- M6 (the spaCy component) is next; its design brief is [tasks/M6-design-brief.md](../tasks/M6-design-brief.md). P6–P9 are measured there.
