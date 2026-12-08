# M8a: Exact CPMerge retrieval in the core (in memory)

**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:** [AGENTS.md](../../AGENTS.md), [requirements.md](../requirements.md) (R5.2, R8.6, R8.8), [decisions.md](../decisions.md) (D3, D4, D12, D13), [reference/quickumls-behavior.md](../reference/quickumls-behavior.md) §2, [M8-retrieval-and-performance.md](M8-retrieval-and-performance.md), and the M3.5 report's question 5 in [notes/M3.5-tokenizer-evidence.md](../notes/M3.5-tokenizer-evidence.md).

## Why now

Candidate retrieval in `crates/core/src/retrieve.rs` counts every posting of every query gram in a `BTreeMap`. Matching 500 MedMentions documents took about 11 minutes per run in M3.5, and the M4a measurements show retrieval time growing roughly linearly with vocabulary size. That blocks full-corpus runs (M7) and slows every later measurement.

This milestone pulls one piece of M8 forward: an exact CPMerge-style retriever for the **existing in-memory index**. It does not depend on the on-disk format (D4), which is still open.

## Goal

Replace the body of `InvertedIndex` retrieval with an exact CPMerge algorithm (Okazaki and Tsujii 2010, as SimString uses it). **Results must be identical** to today's for every query, measure and threshold: the same term IDs, in the same ascending term-ID order. Matching behavior does not change.

## Design constraints

- **Exactness.** For a query with `|X|` grams and a candidate size `l`, use the smallest overlap `τ` that can reach the threshold, computed with the core's own `Measure::retrieval_from_counts` (for example, by trying `c = 1 ..= min(|X|, l)`), not with a closed-form bound that rounds differently. Before accepting a candidate, recheck its score with the same function and the same comparison (`score >= threshold`) the current code uses. The test oracle (below) decides any doubt.
- **Size bounds.** Only term sizes `l` for which some overlap can reach the threshold are visited. Postings must make "terms of size `l` in this gram's list" cheap to find. For example, keep each gram's list sorted by (size, term ID) with per-gram size boundaries, or key lists by (size, gram). Choose and justify your layout in the notes; report the index memory before and after (an estimate from element counts is enough).
- **Algorithm shape.** For each size: order the query's lists by length, merge the shortest `|X| − τ + 1` lists into candidate counts, then check the remaining lists by binary search, dropping a candidate as soon as it can no longer reach `τ`. Lists missing from the index count as empty.
- **Unchanged edge cases.** `threshold <= 0` returns every term ID, as now. Queries shorter than three characters, the empty query, repeated trigrams (multiset suffixes) and non-ASCII text behave exactly as now (reference §2).
- **Determinism (R8.6).** Output is sorted by term ID. No hash-map iteration order may reach the output.
- **No panics** on any query. Term-count limits, if you narrow integer types (for example `u32` postings), must be checked when the index is built and reported as an error or documented clearly. Don't add a panic path.
- Keep the `CandidateRetriever` trait and the public API unchanged. Don't make `Matcher` generic (that remains M8).

## Tests

- Keep the current algorithm as a test-only oracle (`#[cfg(test)]`), unchanged.
- A seeded randomized test (no new dependencies; a small hand-written PRNG is fine) that builds several vocabularies (hundreds to a few thousand terms, including short, repeated-letter, multi-word and non-ASCII terms) and compares the new retriever with the oracle for many queries: vocabulary terms, one-character edits, random short strings, the empty string. Cover all four measures and thresholds including 0, 0.1, 0.5, 0.7, 0.9 and 1.0, and thresholds placed exactly at achievable score values (for example 2/3, 0.75).
- The existing exhaustive-search test in `retrieve.rs` and every M1, M2 and M3 test pass unchanged.

## Timing

Use no new dependencies (no criterion). Add an `#[ignore]`d test or a core `examples/` program that builds a synthetic vocabulary of about 100,000 and 1,000,000 terms and times a fixed query set with the old (oracle) and new retrievers in a release build. Report median and 99th-percentile time per query and the speed-up. If the M3.5 tool is available on your machine, also rerun its matching step on the same 500 documents and report the new time. Its outputs must not change.

## Out of scope

The on-disk index (D4, M4); a Faerie-style retriever and making `Matcher` generic over retrievers (M8, D13); multithreading; any change to matching behavior, scoring, tokenization or the Python/CLI API; new dependencies; changes to CI, `pyproject.toml`, workspace `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`; any git commit, push or branch.

## Done when

All nine commands in AGENTS.md pass from the repo root (run `uv sync` after Rust changes), and the randomized equivalence test passes.

## Notes file

Write `docs/notes/M8a-core-cpmerge.md` with: **Summary**, **Design** (layout and why), **Equivalence testing** (what was compared, how many cases), **Timing** (tables), **Memory**, **Deviations** (check `git diff` against this file), **Questions**, **Suggested next steps**. Then stop.
