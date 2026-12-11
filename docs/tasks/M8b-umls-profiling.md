# M8b: Profiling the matcher on full UMLS

**Status:** Draft, 2026-12-10. Ready to assign once the maintainer has reviewed it.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine, which holds the UMLS release and the M10a indexes).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R5.1, R5.2, R7, R12
- [decisions.md](../decisions.md): D5, D13
- [notes/M10a-umls-benchmarks.md](../notes/M10a-umls-benchmarks.md): the results this task explains, and "Decisions after review"
- [notes/M8-retrieval-and-performance.md](../notes/M8-retrieval-and-performance.md) and [notes/M8a-core-cpmerge.md](../notes/M8a-core-cpmerge.md): how retrieval works
- [reference/quickumls-behavior.md](../reference/quickumls-behavior.md): QuickUMLS's matching steps, for the comparison
- `crates/core/src/matcher.rs`, `retrieve.rs`, `similarity.rs`, `ngrams.rs`, `spans.rs`; [tools/retrieval-eval/README.md](../../tools/retrieval-eval/README.md) (section "Real UMLS (M10a)")

## Goal

M10a found Speed Metal Oxide only about 2× faster than QuickUMLS on full UMLS at Jaccard 0.7 (149 ms against 332 ms per MedMentions abstract), against about 4× on synthetic data. From Jaccard 1.0 to 0.7, its time per abstract rises 25×, while QuickUMLS's rises 14×. This suggests that its cost per candidate is the bottleneck, but nobody has profiled it.

Find out where the time goes, so that the maintainer can decide on tuning work. This is measurement only, like M10a: it changes no library code and ends with a ranked list of possible improvements, not with any of them built.

The migration guide (M6.5) waits for this task and any tuning that follows (decided 2026-12-10).

## Constraints

- **UMLS stays on the maintainer's machine** (D5). Reuse the M10a indexes in `target/m10a/` (`smo/umls-2026AB.smo` and `quickumls-index/`); don't rebuild them. Put new outputs under `target/m8b/` (git-ignored).
- **Aggregate numbers only** in committed results and notes (R12): times, counts, shares and distributions. No input text, matched strings, trigrams, terms or concept IDs. Function names from this project's code are fine; profiler output that shows text is not, so don't commit raw profiles.
- **Every long-running loop has a time limit and progress output from the start**, as `quickumls_timing.py --budget` does. Before starting any run expected to take over half an hour, write the expected time in the notes file and tell the maintainer.
- Same machine as M10a (Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro). Report versions and the commit.

## Steps

1. **Where Speed Metal Oxide's time goes.** Profile `Matcher::match_text` on the first 50 MedMentions abstracts, one thread, at Jaccard 0.7 and 1.0, with QuickUMLS's stopwords as in M10a. Use a sampling profiler on a release build with debug symbols, turned on for the run only (for example `CARGO_PROFILE_RELEASE_DEBUG=true`), not in `Cargo.toml`. Report the share of time in each stage:
   - span generation and syntax rules
   - normalization and n-gram extraction
   - retrieval: reading posting lists and merging them (CPMerge)
   - rescoring candidates
   - selection (best match) and building the result
   - anything else above 5%
2. **Candidate volume per span**, at Jaccard 0.7, 0.8, 0.9 and 1.0, on the same 50 abstracts. For each span the matcher queries, report as distributions (median, p90, p99, max) and totals per document:
   - query n-grams
   - total length of the posting lists read
   - candidates retrieved
   - candidates kept after rescoring against the threshold
   - entries in the final result

   Use the core's public API from `tools/retrieval-eval` if it exposes enough. If these counts need library changes (counters, a debug hook or a feature flag), **stop and write the question** with the smallest change that would work.
3. **The same spans in QuickUMLS.** In the `smo-compare` environment, for the same 50 abstracts and thresholds: the number of candidates SimString returns per query, and the time per SimString call against the time QuickUMLS spends per span outside it. The aim is a per-candidate comparison: whether Speed Metal Oxide retrieves more candidates than SimString for the same spans, or handles each candidate more slowly.
4. **Group mode in `nlp.pipe`.** In M10a, group mode was about 45 ms per document slower than ents mode on 2,000 abstracts, though P9 measured only 0.5 ms more for writing. Find where the difference goes (profile both modes over the same 200 abstracts), and say whether it is in the component, the bindings or spaCy.
5. **Write up:** a results file under `tools/retrieval-eval/results/` naming UMLS 2026AB, and a ranked list in the notes of possible improvements. For each, give:
   - what would change
   - the measured cost it targets (from steps 1–4)
   - a rough estimate of the gain, with its basis
   - whether it could change results (it must not, unless the maintainer decides otherwise: R8, D13 require exact retrieval)

## Tests

No library code changes, so no new library tests. Tool changes get the checks their folder already has. Run `tools/compare/check_no_umls.py` on every new or changed results and notes file before saying the task is done.

## Allowed dependencies

None new in the repository. A sampling profiler may be used as an external program on the machine (for example `samply`, Windows Performance Recorder or Intel VTune). If none is installed, **stop and ask** before installing one.

## Out of scope

- Any change to the core, bindings, CLI or spaCy component, including tuning, new counters or feature flags (step 2 says what to do if counts need one).
- Building any of the improvements in step 5. Tuning is a separate task, decided after this one.
- The migration guide (M6.5), accuracy (M7), GeoNames (M9, M9a) and release work (M10).
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`; CI or `pyproject.toml`.
- Any git commit, push or branch.

## Done when

- Steps 1–5 are done, or the notes file says which step stopped and why.
- Every committed results and notes file passes the UMLS-string check.
- The nine AGENTS.md commands still pass.

## Notes file

Write `docs/notes/M8b-umls-profiling.md` with these sections:
- **Summary**
- **Setup:** machine, versions, commit, profiler, indexes used
- **Where the time goes** (step 1)
- **Candidate volume** (step 2)
- **Against QuickUMLS** (step 3)
- **Group mode** (step 4)
- **Possible improvements:** the ranked list (step 5)
- **Deviations:** check `git diff` against this file
- **Questions**

Then stop.
