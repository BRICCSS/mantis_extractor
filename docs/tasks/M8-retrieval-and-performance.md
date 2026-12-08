# M8: Retrieval algorithms and performance

**Status:** Draft. Do not assign until M4 (index format, D4) is done and the maintainer marks this ready. Revisit the steps against the M4 index before assigning.
**Read first:** [AGENTS.md](../../AGENTS.md), [requirements.md](../requirements.md) (R2.7, R5, R7, R8), [decisions.md](../decisions.md) (D3, D4, D6, D12, D13), [reference/quickumls-behavior.md](../reference/quickumls-behavior.md) (§2, §3, §5, §6), the M3, M4a and M8a reports in [notes/](../notes/).

**Revise before assigning (after M8a):** M8a already made the in-memory `InvertedIndex` an exact CPMerge retriever, so steps 1 and 2 below are partly done. The correctness oracle is now the test-only `OracleIndex` in `crates/core/src/retrieve.rs` (the pre-M8a counting retriever), with a seeded randomized equivalence test that a Faerie-style retriever can reuse (step 4). Step 2 becomes porting the M8a CPMerge to the M4 index format. Also consider `u32` postings, which would halve posting memory, with the term-count limit checked at build time and reported as an error (see the M8a notes, question 1).

## Goal

Implement both candidate retrieval algorithms behind `CandidateRetriever`, prove they agree, benchmark them, and make the winner the default (D13). Add the long-running tests R7 asks for.

## Decisions already made

- Both algorithms stay behind the trait for the benchmark; the winner is the default; the loser stays only if it wins clearly on a stated workload (D13).
- Results are defined by the reference's per-span semantics, not by the algorithm. Matching behavior doesn't change; M1, M2 and M3 tests and the M3 comparison results must be unchanged.
- Reported overlap score stays as in D3. Deviations stay as in D12.

## Out of scope

The spaCy component (M6); several sources (M5), except that retrievers must work on any one source's index; GeoNames (M9); wheels and release (M10); changes to CI workflows unless a step says so; changes to docs listed in AGENTS.md; new default behavior for any matching option.

## Steps (provisional)

1. **Retriever interface.** Make `Matcher` use a retriever through the trait (today it is fixed to `InvertedIndex`). Keep the public API small. The existing in-memory retriever becomes the CPMerge reference, with its results as the correctness oracle.
2. **CPMerge retriever** over the M4 index format: sorted posting lists, thresholded merge with the usual pruning, for all four measures. Same candidate set as the oracle.
3. **Faerie-style retriever** over the same index format. It must answer the same per-span queries (reference §5, §6) and return the same set. If doing so requires index data the M4 format lacks, stop and write the question; don't change the format.
4. **Equivalence tests.** For the M1 and M3 fixtures and for randomized vocabularies and queries (seeded, including typos, short strings, repeated trigrams, non-ASCII), all retrievers return identical candidate sets for all four measures and several thresholds. Include edge cases: empty and very short strings, strings shorter than three characters (padding rule, reference §2), duplicate trigrams (multiset rule).
5. **Benchmark** (under `tools/`, isolated like M3 and M4a): same vocabulary, same text, same machine and options for each retriever. Report throughput and latency by text length, threshold, measure and vocabulary size, and memory. Include real UMLS English and MedMentions text through a local path variable (`SMO_UMLS_DIR`, never committed; commit aggregate numbers only) and the synthetic vocabularies. Report where each algorithm wins and loses, with the workload that explains it.
6. **Parallel and long-running tests (R7.1):** many threads, and several processes sharing one index file, matching at once; check results equal single-thread results and report throughput scaling. Mark them so they don't run on every push (an ignored test or a separate command), and document how to run them. The GIL-release test from Python is included (R2.7).
7. **Large builds (R7.2, R7.3):** build time, peak memory and index size for the full local UMLS English vocabulary; load time, resident memory and matching speed on a MedMentions sample. Aggregate numbers only.
8. **Decision report.** In `docs/notes/M8-retrieval-and-performance.md`: tables for every comparison, the recommended default with the evidence, whether the second algorithm earns a place, and how the numbers compare with QuickUMLS on the same data (R5.1) using the M3 environment.

Then stop. Don't start M9.

## Done when

The nine commands in AGENTS.md pass; the equivalence tests pass; the benchmark README reproduces the numbers; the notes file exists with Deviations checked against `git diff`, and Questions.
