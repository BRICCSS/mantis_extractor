# M8 notes: Retrieval algorithms and performance

Status: step 1 done, waiting for review and commit before step 2. The full set of sections the task asks for comes at the end of the task.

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
- `Damaged` was `pub(crate)`. It is now a public unit error type (`speed_metal_oxide::Damaged`, with `Display` and `std::error::Error`), so a public trait can name it. Its message matches `MatchError::DamagedIndex`, and the existing `From<Damaged> for MatchError` is unchanged.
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
