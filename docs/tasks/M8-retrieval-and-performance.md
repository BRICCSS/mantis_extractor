# M8: Retrieval algorithms and performance

**Status:** Ready to assign. Revised 2026-12-08 after M4. Do step 1 first and stop for review (see step 1): M5 starts from that commit, because both tasks change `crates/core/src/matcher.rs`.
**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R2.4, R2.7, R5, R7, R8, R12
- [decisions.md](../decisions.md): D13 in full, plus D3, D4, D6 and D12
- [reference/quickumls-behavior.md](../reference/quickumls-behavior.md): §2, §3, §5, §6
- [notes/M8a-core-cpmerge.md](../notes/M8a-core-cpmerge.md) and [notes/M4-index-format.md](../notes/M4-index-format.md), especially their Measurements and Suggested next steps
- [notes/M3-comparison-harness.md](../notes/M3-comparison-harness.md) and [notes/performance-predictions.md](../notes/performance-predictions.md)
- The core's `retrieve.rs`, `matcher.rs` and `index/`

## Where things stand

M8a and M4 already did part of the original M8 plan:
- **CPMerge is done.** `retrieve_ids` in `crates/core/src/retrieve.rs` is exact CPMerge over the M4 layout, with postings split by term size, galloping `seek` and `u32` term IDs. It serves both an in-memory index and a mapped file.
- **The correctness oracle exists.** The test-only `OracleIndex` (the pre-M8a counting retriever) and a seeded randomized equivalence test live in `retrieve.rs` tests.
- **The trait exists but isn't used by `Matcher`.** `CandidateRetriever::retrieve` returns `Vec<usize>` with no error path. `Matcher` calls `retrieve_ids` directly (`match_span` in `matcher.rs`), which returns `Result<_, Damaged>` because a trusted mapped file can be damaged.

## Goal

Add a Faerie-style retriever, prove it returns exactly what CPMerge returns, benchmark the two, and recommend a default (D13). Add the long-running parallel and large-vocabulary tests R7 asks for. Matching results do not change.

## Decisions already made

- Both algorithms are exact. For the same index, query, measure and threshold they return identical candidate sets (D13).
- The benchmark winner becomes the default. The other stays only if it wins clearly on a stated workload, as a documented option; otherwise it is removed in a later task (D13). **This task recommends; the maintainer decides.** Don't remove either retriever here.
- Results are defined by the reference's per-span semantics, not by the algorithm. M1, M2, M3, M4 and M8a tests and the M3 comparison results must be unchanged. Overlap score stays as in D3; deviations stay as in D12.
- The M4 index format is fixed (D4). Version, layout and section contents don't change.
- **Assumption for R7 (open in requirements.md):** the long-running and large-vocabulary tests run locally on the maintainer's machine, not in CI. Real UMLS comes through a local path given by the `MANTIS_EXTRACTOR_UMLS_DIR` environment variable or a command-line flag, never committed. Only aggregate numbers are committed. If the work shows this is not workable, say so under Questions.

## Steps

1. **Retriever interface.**
   - Change `CandidateRetriever` so it can report a damaged index: return `Result<Vec<u32>, Damaged>` (or an equivalent) instead of `Vec<usize>`.
   - Make CPMerge (`retrieve_ids`) one implementation of it and make `match_span` call through the trait.
   - Keep `Matcher` non-generic. Choose the retriever with a value, for example an enum stored in `Matcher` or a field of `MatchOptions`. Say which you chose and why in the notes.
   - If Faerie needs a per-document entry point (see step 2), the trait may gain one, for example "candidates for all spans of one document". Per-span results must stay identical.
   - The default stays CPMerge in this task. No Python or CLI option to choose the retriever unless step 4 needs one for the benchmark; if added, mark it as experimental in the docstring and help text.
   - **Then stop for review.** Run the nine AGENTS.md commands, write a short "Step 1" section in the notes file (the trait, how `Matcher` chooses a retriever, files changed), and wait for the maintainer to commit before step 2. M5 builds on this change. If step 2 later needs a different interface (for example the per-document entry point), keep the change small and list it under Deviations.
2. **Faerie-style retriever** (Deng, Li, Feng 2011), over the same M4 index.
   - It answers the same queries as CPMerge: the candidate spans produced by the span rules (reference §5, §6), each normalized as today. It does not create new spans.
   - Faerie's advantage is sharing work across overlapping windows of one document. A per-span query alone would lose that, so a per-document entry point is expected. Document the interface you chose.
   - All four measures. Padding and multiset rules as in reference §2.
   - If it needs data the M4 format lacks, **stop and write the question**. Don't change the format. A structure built in memory at open time is allowed if you report its memory and build time.
3. **Equivalence tests.**
   - Reuse the seeded randomized harness and `OracleIndex`. For the M1 and M3 fixtures and for randomized vocabularies and queries (typos, short strings, repeated trigrams, non-ASCII), every retriever returns identical candidate sets for all four measures and several thresholds, including 1.0 and the lowest the options allow.
   - Edge cases: empty and very short strings, strings under three characters (padding, reference §2), duplicate trigrams (multiset, reference §2), and a query with no gram in the index.
   - End to end: `Matcher` with each retriever gives identical match groups on the M1 and M3 fixtures and on the M4 round-trip corpus (`crates/core/tests/index_file.rs`).
   - Damaged-file behavior: the Faerie retriever on a damaged trusted index returns an error, never a panic. Reuse M4's hostile-file cases.
4. **Benchmark tool** under `tools/retrieval-eval/`, an isolated crate like `tools/index-eval` (its own `Cargo.toml` and lockfile, not a workspace member).
   - Same index, text, machine and options for each retriever.
   - Report throughput and latency (p50, p99) by text length (a title, an abstract, a long clinical-length document), threshold (at least 0.7, 0.8, 0.9, 1.0), measure (all four) and vocabulary size (100k, 1M, 10M synthetic terms, and real UMLS English when available). Also report memory added per open.
   - Text: MedMentions abstracts through `tools/medmentions` (already fetched data, no new download code), plus synthetic text.
   - Include a cold-cache run (first open plus first query on the 1M index after the file leaves the page cache), as M4 suggested. If you can't drop the cache reliably on the machine, describe what you measured instead.
   - Report where each algorithm wins and loses, and the workload that explains it.
   - A README that reproduces every table.
5. **QuickUMLS comparison (R5.1).** Using the M3 environment in `tools/compare` (`environment.yml`), time QuickUMLS and Mantis Extractor (Python API, default retriever) on the same vocabulary, text, measure and threshold. Use real UMLS English through `MANTIS_EXTRACTOR_UMLS_DIR` if available, otherwise the largest synthetic vocabulary QuickUMLS can build in reasonable time. Fill in the "What happened" section of [notes/performance-predictions.md](../notes/performance-predictions.md) for P1–P5 only, without changing the predictions. P6–P9 need M6.
6. **Parallel and long-running tests (R7.1, R2.7).**
   - Many threads in one process sharing one `Matcher`, and several processes sharing one index file, matching at once. Results equal single-thread results. Report throughput scaling at 1, 2, 4, 8 threads and processes (or the machine's core count).
   - Python: a test that threads calling `match` overlap in time (the GIL is released), and a scaling measurement.
   - Include `reload()` while other threads match: in-flight matches finish on the old index, later ones use the new one, nothing fails.
   - Mark these so they don't run on every push (`#[ignore]` in Rust, a pytest marker skipped by default), and document how to run them in the tool README.
7. **Large builds (R7.2, R7.3).** For the full local UMLS English vocabulary: build time, peak memory and index size; open time (validated and trusted), resident and private memory per process, and matching speed on a MedMentions sample. Aggregate numbers only. If `MANTIS_EXTRACTOR_UMLS_DIR` isn't set on the machine, use a synthetic 10M-term vocabulary and say so.

Then stop. Don't start M9.

## Allowed dependencies

- Core: none new.
- `tools/retrieval-eval`: the core crate by path, plus `memmap2` and `crc32fast` (already in the core). Anything else, ask first in the notes.
- Python: none new. The QuickUMLS comparison uses the existing `tools/compare` environment.

## Out of scope

- Several sources (M5), except that each retriever works on any one source's index. No precomputed-gram entry point shared across sources (that's M5's benchmark).
- The spaCy component (M6), GeoNames (M9), release work (M10).
- Any change to the index format, its version rule or validation.
- Removing either retriever, or making Faerie the default.
- New default behavior for any matching option; any change to scoring, tokenization or span rules.
- Running benchmarks or long tests in GitHub Actions (R5.6 belongs to M7). No changes to CI workflows.
- Changes to `pyproject.toml`, the workspace `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- Any UMLS content, or per-document output from UMLS runs, in the repo.
- Any git commit, push or branch.

## Done when

- All nine commands in AGENTS.md pass from the repo root (run `uv sync` after Rust changes).
- The equivalence tests (step 3) pass, including the end-to-end and damaged-file cases.
- The ignored long-running tests pass when run as the README describes.
- The tool README reproduces the benchmark tables.

## Notes file

Write `docs/notes/M8-retrieval-and-performance.md` with these sections:
- **Summary**
- **Retriever interface**: the trait, how `Matcher` chooses a retriever, any per-document entry point
- **Faerie retriever**: how it works over the M4 layout and any structure built at open time
- **Tests**: what was compared, how many cases
- **Measurements**: tables for every comparison in steps 4–7, with machine, build and cache state
- **Recommendation**: the default, with the evidence; whether the second retriever earns a place, and on which workload
- **Deviations**: check `git diff` against this file
- **Questions**
- **Suggested next steps**

Then stop.
