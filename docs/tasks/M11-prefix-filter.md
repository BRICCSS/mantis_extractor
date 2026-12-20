# M11: Put the prefix and signature filter in the library

**Status:** Proposed (2026-12-19). The maintainer settles the questions under [Decisions to settle before starting](#decisions-to-settle-before-starting) first.
**Assigned to:** whichever agent the maintainer chooses, one part at a time, each part its own commit (local mode, on the maintainer's machine, which holds UMLS, MIMIC-IV-Note, MedMentions and the X3 indexes and runs).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R2.4, R2.6, R2.9–R2.11, R8.6, R12
- [decisions.md](../decisions.md): D4, D5, D13
- [notes/X3-prefix-signature.md](../notes/X3-prefix-signature.md) and [tools/retrieval-eval/results/x3.md](../../tools/retrieval-eval/results/x3.md): the evidence, and how the experimental version works
- [tools/retrieval-eval/x3-prefix-signature.patch](../../tools/retrieval-eval/x3-prefix-signature.patch): the experimental code, against commit `a008db7`
- [notes/M4-index-format.md](../notes/M4-index-format.md) and the header comment of [layout.rs](../../crates/core/src/index/layout.rs): the file format
- For Part D: [tasks/X1](X1-mimic-iv-throughput.md), [tasks/M10b](M10b-default-threshold.md) (Part C) and [tools/mimic/README.md](../../tools/mimic/README.md)

## Goal

X3 showed that a prefix and signature filter finds the same candidates as CPMerge much faster. Today it exists only as a patch with a separate, hand-built file. This milestone makes it part of the library:

- **A.** Find out why it gains so little on one synthetic vocabulary (measurement only).
- **B.** Add the filter data to the index file, as optional sections, and use it when it's there.
- **C.** Add the build option to Python, the CLI, the TOML config and the spaCy component, with documentation.
- **D.** Measure the library version, and update the published results and the README.

**Results never change.** With or without the filter data, every match group, score and order is the same.

## Evidence (X3, UMLS 2026AB English, i9-12900K)

| At Jaccard 0.9 unless stated | Before | With the filter |
|---|---:|---:|
| Matching, over `base`: abstracts, radiology reports, discharge summaries | | 5.1×, 4.6×, 3.5× |
| The same at 0.7 | | 12.5×, 12.0×, 8.6× |
| spaCy component over medspaCy's, P7 and P6 | 5.06× and 4.77× (M10b) | 22.0× and 22.4× |
| All 2,653,149 MIMIC notes, 24 workers | 51.1 min (X1) | 24.8 min |
| Index file | 1,988 MiB | 3,464 MiB (+74%) |
| Added build time, and peak resident memory of that step | | 10.5 s, 3,657 MiB |
| Trusted open | 0.3 ms, 3.9 MiB private | 5.1 ms, 10.8 MiB private |

`base` is the code before X3. Part A of X3, the faster trigram lookup, is already in the library. It accounts for 1.26× of the gain on abstracts at 0.9, and for most of the added opening time.

**Served by the filter:** Jaccard from 0.7, Dice from 0.824 and Cosine from 0.837. CPMerge serves lower thresholds and every Overlap query.

## Already decided (maintainer, 2026-12-18 and 2026-12-19)

1. The filter data is a **build option, on by default**. Without it, the index is smaller and matches with CPMerge, with the same results. That path needs only light testing.
2. The larger index is acceptable.
3. The floor is Jaccard 0.7.
4. Speedups under 3× don't stop the work.

## Decisions to settle before starting

The agent doesn't guess these. Each has a recommendation.

1. **Before or after the first public release (M10).** *Recommended:* before. M10 is on hold, and this changes the default size of every index. Shipping it later would make the first users rebuild and need more disk space.
2. **The option's name.** *Recommended:* `prefix_filter`, on by default: `prefix_filter=False` in Python, `--no-prefix-filter` in the CLI, `prefix_filter = false` in the TOML config.
3. **Indexes built in memory** (`Matcher.from_rrf`, `Matcher.from_mapping`, the same on `Vocabulary`, CLI `match` without `--index`, and a spaCy component given RRF files). *Recommended:* the same option and the same default. The cost for full UMLS is about 10 s and 1.5 GiB of private memory per process, which small vocabularies won't notice. The alternative, off for in-memory builds, saves that memory but makes the same call slower than with an index file, for no visible reason.
4. **Version number.** The library opens only indexes built by its own version. The layout changes, so the version must change too, or 0.0.2 would report a new index as damaged instead of asking for a rebuild. *Recommended:* `0.0.3` in Part B, with a draft release after Part D.
5. **Changes to D4 and D13.** The proposed text is [below](#proposed-changes-to-decisions). The maintainer either makes the edits or authorizes them in Part B.

## Part A: the weak gain on one synthetic vocabulary

In X3's C4, the filter sped up matching by only 1.7× on the M6 synthetic vocabulary of 100,000 terms, against 3.4× on the one of 10,000 and 6.9× on UMLS. The cause is unknown. Real vocabularies could share it.

1. Use X3's builds and indexes under `target/x3/` (git-ignored; check that they're still there). Change no library code.
2. Split the match time on both synthetic vocabularies into candidate retrieval and the rest of the matcher. For retrieval, count per query: postings read, candidates after the prefix, after the signature and after the full check, and results returned. Use an instrumented build for the counts and an uninstrumented one for times.
3. Compare with the same numbers on UMLS abstracts.
4. Say which it is:
   - **Expected:** for example, so many true results that little time is left to save. Document it in Part C's guide text.
   - **A fault in the filter's design** that a real vocabulary could hit. Describe a fix and its cost, and **stop for the maintainer** before Part B.

Time-box: half a day, with at most 1 hour of timed runs.

## Part B: the core

### B1. File format

Add the filter data to the index data file. Keep one file per index, so the pointer file, the swap, validation and copying work as they do now.

- **Sections.** The experimental file has eight in the chosen variant: trigram ranks, run offsets, run sizes, run starts, term IDs, positions, signatures and the floors per term size. Leave out the variants that X3 dropped (one signature per term, and stored trigram lists).
- **Present or absent.** A new header flag records whether the data is there. Either leave the sections out or leave them empty; choose the simpler one and say why. The flag and the sections must agree, or the index is damaged.
- **The floor** is recorded in the file. It isn't a user option.
- **Offsets are `u64`** (D4). The experimental code uses `u32` for run offsets and starts; change that. Term IDs stay `u32`.
- **Every narrowing is checked** (D4). The experimental code stores positions as `u16` and fails on a term with more than 65,536 trigrams, which today's index accepts. A build that works today must still work, so choose a position type or a fallback that handles such terms, and test it.
- **Same input, same bytes.** Building twice gives the same file, with and without the filter.
- **`info`:** `IndexInfo` and the CLI's `info` and `build` output gain a field that says whether the filter data is present. It reads only the header, as now.
- Update the layout tables in the header comment of `layout.rs`.

### B2. Retrieval

- Add the filter as a retriever behind `CandidateRetriever` (D13). It is used automatically when the data is present and the query is at or above the floor. Otherwise CPMerge runs.
- **The choice is made per query and is exact.** Keep X3's check, which compares the minimum overlap of every reachable term size with the stored floor. Don't replace it with a comparison of thresholds.
- Keep a way to force CPMerge, through the existing `with_retrieval`, for tests and benchmarks.
- **No environment variable.** `SMO_X3_FILTER` and the separate `.x3f` file don't go into the library.
- The setting isn't a normalization setting. Sources with and without the filter must work together in one extractor, and still share normalized queries (`extractor.rs`).

### B3. Damaged files

Filter data gets the same treatment as the rest of the index:
- opening does the cheap checks: the section table, lengths and counts;
- `validate` checks the structure of every filter section, and that it agrees with the trigram postings;
- every read is bounds-checked, and damage gives an error, never a panic or a wrong-but-silent fallback to CPMerge.

### B4. Tests

- **Oracle.** Port X3's tests: four measures, with thresholds exactly at attainable scores and at the next representable value on each side. Include repeated trigrams, non-ASCII text, very short and very long terms, and an empty vocabulary.
- **With and without the filter:** the same ordered match groups on the synthetic fixtures, through a file and in memory, for several sources, and after `reload` from one kind to the other.
- **Damage.** Extend the damaged-file tests in `layout_tests.rs` to the new sections, the flag and the floor.
- **Without the filter, nothing else changes:** matching and opening cost what they cost today.
- **`test_matching_releases_the_gil`** has less margin since X3's Part A, and a faster matcher cuts it further. Make the test's work larger so that it stays reliable. Don't loosen its limit.

### B5. Limits to meet on UMLS

| | Limit | X3 |
|---|---:|---:|
| Speed at Jaccard 0.7, 0.8, 0.9 and 1.0, against X3's `filter` build on the same day | within 10% | |
| Index file with the filter | 3,550 MiB | 3,464 MiB |
| Index file without it | 1,990 MiB | 1,988 MiB |
| Trusted open | 25 ms, 15 MiB private | 5.1 ms, 10.8 MiB |
| Added build time | 20 s | 10.5 s |

Also report the peak memory of the whole build, with and without the filter. X3 measured only the filter step, as a separate process. If a limit is missed, report it and stop before Part C.

## Part C: interfaces and documentation

1. **The option** in every interface that builds an index, with one default defined in the core and a test that fails if any interface disagrees with it, as M10b did for the threshold:
   - Rust: `build_index` and the in-memory constructors;
   - Python: `build_index`, `build_index_from_mapping`, and `from_rrf` and `from_mapping` on `Matcher` and `Vocabulary`, with the stubs;
   - CLI: `build`, and `match` when it builds in memory;
   - TOML config, for sources built in memory. It is an error next to `index`, like the other build settings;
   - the spaCy component's config, for sources given as RRF files, with the same rule.
2. **Guides.** Keep each addition short:
   - [index-lifecycle.md](../guides/index-lifecycle.md): what the option does, what it costs and saves, when to turn it off, that results don't change, and that switching needs a rebuild;
   - [choosing-a-threshold.md](../guides/choosing-a-threshold.md) and [similarity-measures.md](../guides/similarity-measures.md): which thresholds and measures the filter serves, and that Overlap isn't one of them;
   - [migrating-from-medspacy-quickumls.md](../guides/migrating-from-medspacy-quickumls.md): the option, where it lists settings.
3. **[architecture.md](../architecture.md):** the retrieval step, the index contents, the diagrams, and the [verification table](../architecture.md#verification) with the new tests (R2.13).
4. **Docstrings and CLI help** for the option.
5. **README:** only the option and the index format section. The speed and size claims wait for Part D.

## Part D: measure the library version, then update the published numbers

X3's numbers came from a patched build, so they aren't published as the library's. Build a release wheel from the committed Parts B and C and record that commit.

**Keep the original protocols.** Write new results files, or new labeled sections, beside the old ones. Where a speedup over QuickUMLS is claimed, both engines run on the same day.

| # | What | For | Estimate, from X3 |
|---|---|---|---:|
| D1 | Build the UMLS index with and without the filter: time, peak memory, size. QuickUMLS's build too, if the README keeps its build claim | README introduction | 5 min, without QuickUMLS |
| D2 | X1's full MIMIC run, its scaling runs, and the probe sample against QuickUMLS | README's MIMIC table | 1.5 h |
| D3 | MedMentions: M7's README rows at Jaccard 1.0, speed for both engines, and identical scores | README's MedMentions table | to probe |
| D4 | M10b's Part C series with QuickUMLS | `tools/compare` and `tools/retrieval-eval` results | 2 h |
| D5 | X2's thresholds, three cells, with QuickUMLS | choosing-a-threshold guide | 2 h |

- **Estimate first.** Probe each step, write the plan with time limits in the notes, and **stop for the maintainer's approval** before the long runs. Plan no more than 8 hours in total.
- **Results must be identical.** The full MIMIC run's output hash must equal X1's (`e18175f06f787504…`), and the agreement report must equal M10b's. A difference stops Part D.
- **GeoNames (M9)** is left out: its data isn't on this machine. The worked example's table of build times and index sizes will be out of date for the new default. Mark it as measured without the filter, or have the maintainer rerun it.

**README claims to check and update:**

| Claim today | Why it may change |
|---|---|
| "3x to 20x faster across a variety of corpora" | X3 measured 15–76× for matching alone. Say whether the claim is about matching, the component or whole pipelines |
| "in 51 minutes instead of 14 hours" | 24.8 min in X3. The 14 hours is a projection; keep saying so |
| "Building indexes for concepts is also 10x faster" | Building takes about 10 s longer |
| "using less than half of the size on disk" | **No longer true by default:** 3,464 MiB against QuickUMLS's 4.5 GiB is about three quarters. Without the filter it still holds |
| MedMentions and MIMIC tables | D2 and D3 |
| GeoNames speed and build time | Measured without the filter |

Whole pipelines gain much less than the component (2.5–2.8× over medspaCy's on UMLS abstracts), because the component is only 7–8.5% of their time. Say so next to any component number.

Finally, mark the status of X3's notes and patch: the patch stays as the record of the experiment, with a line pointing to this milestone.

## Constraints

- **Results are deterministic** (R8.6): the same on every platform and at every thread count.
- **MIMIC:** aggregates only, as in X1 and X2. No note text, matched strings, identifiers or local paths in committed files, logs or errors. The maintainer gives the folder when the run starts.
- **UMLS stays on the maintainer's machine** (D5).
- **Timed runs** go one at a time on an idle machine, each with a time limit. Repeat any that differ by more than 5%. Alert the maintainer when a step passes 1.5× its estimate.

## Allowed dependencies

None new.

## Out of scope

- A user option for the floor, several floors, or using the filter under its floor.
- A faster path for Overlap.
- Speeding up the rest of the spaCy component (span building in Python, overlap resolution). It is the next limit, and needs a profile and a task of its own.
- A cache of queries across documents.
- Adding filter data to an existing index without a rebuild (R2.9).
- Reading indexes built by another version (R2.10).
- Changes to `docs/requirements.md`, `docs/reference/`, `AGENTS.md`, CI or `pyproject.toml`. `docs/decisions.md` only as the maintainer authorizes in decision 5, and the workspace version only as in decision 4.
- Publishing a release. The maintainer tags and publishes.
- Any git commit, push, branch or tag.

## Done when

- An index built with default settings contains the filter data, and matching uses it in Python, the CLI and spaCy with no further setup.
- An index built without it gives the same results.
- Part B's limits are met, or the maintainer accepted the misses.
- Every interface and guide documents the option.
- The README's speed and size claims match measurements of the committed code.
- The nine AGENTS.md commands and the tool tests pass after each part.

## Notes file

`docs/notes/M11-prefix-filter.md`, written as each part ends: **Summary**, one section per part, **Deviations** (check `git diff` against this file), **Questions**, and a draft commit message per part. Stop after each part for the maintainer's review.

## Proposed changes to decisions

Drafts for the maintainer. Nothing is changed until decision 5 is settled.

**D4, a new item under "Decision":**

> - **Optional filter sections** (M11, evidence in X3). An index can also hold the data of the prefix and signature filter: for each trigram, the terms that contain it within their prefix, with the trigram's position and a 64-bit signature of the term. A header flag records whether it is present. It is written by default and can be left out at build time. On UMLS 2026AB it adds about 1.5 GiB (74%).

**D13, the status line and the index format item:**

> **Amended by M11.** CPMerge is no longer the only retriever. When an index has filter data, the prefix and signature filter serves Jaccard from 0.7, and Dice and Cosine from the equivalent thresholds (0.824 and 0.837). CPMerge serves Overlap, lower thresholds and indexes without the data. Both are exact and return the same candidates. Evidence: [notes/X3-prefix-signature.md](notes/X3-prefix-signature.md).

> - The index format (D4) changes for retrieval only by adding the optional filter sections.

**A row for the table in [plan.md](../plan.md):**

> | M11 | Put X3's prefix and signature filter in the library: optional index data, on by default, with the same results and faster matching. Then measure again and update the published numbers | Proposed: [tasks/M11-prefix-filter.md](tasks/M11-prefix-filter.md). Evidence: [notes/X3-prefix-signature.md](notes/X3-prefix-signature.md) |
