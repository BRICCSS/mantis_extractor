# M10a: Benchmarks on real UMLS (pulled forward from M10)

**Status:** Ready to assign. Decisions at the end.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine, which holds the UMLS release).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R5.1, R7.2, R7.3, R8.9, R12
- [decisions.md](../decisions.md): D5, D6 (UMLS version and MedMentions), D12, D13
- [notes/performance-predictions.md](../notes/performance-predictions.md): P1–P9 and "What happened"
- [notes/M8-retrieval-and-performance.md](../notes/M8-retrieval-and-performance.md): steps 5 and 7 and how they ran on synthetic data; [tasks/M8-retrieval-and-performance.md](M8-retrieval-and-performance.md) steps 4, 5 and 7 for the measurement definitions
- [notes/M6-spacy-component.md](../notes/M6-spacy-component.md): Measurements, Decisions after review (the 32-note cap) and Suggested next steps
- [tools/retrieval-eval/README.md](../../tools/retrieval-eval/README.md), [tools/compare/README.md](../../tools/compare/README.md), `tools/compare/time_spacy.py`, [tools/medmentions/](../../tools/medmentions/)

## Goal

Measure Mantis Extractor against QuickUMLS on the current UMLS release (English), and settle the predictions and open numbers that synthetic data couldn't:

- **Build and open** at full scale (R7.2, R7.3; M8 step 7, which ran on a synthetic 10M-term vocabulary).
- **The matcher against QuickUMLS** on the same vocabulary and text (R5.1; M8 step 5, which ran on synthetic 1M terms). Settles P3 on real data and gives P1 and P5 their final entries.
- **spaCy pipelines** P6, P7 and P9 on real text, where match density is far lower than in M6's synthetic notes, and the 32-note cap in `pipe()`.
- **Agreement with QuickUMLS** on real UMLS (R8.9): how often the two give the same results, with differences explained.

This is measurement only. It changes no library code. Accuracy against MedMentions gold annotations is M7.

## Constraints

- **UMLS stays on the maintainer's machine** (D5). Indexes, QuickUMLS installs and any file holding UMLS strings go in git-ignored folders (`target/` or the tools' `data/` folders). Nothing from UMLS is committed: no terms, CUI lists, semantic-type lists drawn from UMLS, or per-concept output.
- **Aggregate numbers only** in committed results and notes (R12): times, memory, sizes, counts and percentages. No input text, matched strings or concept IDs in results, logs that are committed, or the notes file.
- The UMLS location comes from `MANTIS_EXTRACTOR_UMLS_DIR` (the folder holding `MRCONSO.RRF` and `MRSTY.RRF`). If it isn't set, **stop and write the question**; don't fall back to synthetic data, which M8 and M6 already measured.
- Same machine for every comparison, reported with CPU, RAM, OS and versions. Record the UMLS release name in every results file.

## Steps

1. **Build both indexes** from the same English rows of MRCONSO and MRSTY, with the same options (decision 5):
   - Mantis Extractor: `build_index` or the CLI. Build time, peak memory, index size, distinct terms and concepts.
   - QuickUMLS: its installer, in the `mantis-compare` environment. Install time, peak memory if measurable, and size on disk.
   - **Then stop for review** if the QuickUMLS install fails, or takes long enough that the later steps need a different plan (more than about 4 hours or more than about 100 GB on disk). Otherwise continue.
2. **Open and memory** (R7.3): open time validated and trusted; resident and private memory added per process; for QuickUMLS, the time to construct its matcher and the memory it adds.
3. **Matcher against QuickUMLS** (R5.1), one thread, Python API for both, as M8 step 5 did. Text: MedMentions titles, abstracts and long documents (decision 2). Settings: Jaccard at 0.7, 0.8, 0.9 and 1.0, and the other three measures at 0.7; window 5; best match; QuickUMLS's defaults otherwise. Report time per document (median, p99) and speedup. Also Mantis Extractor at 1, 8 and the machine's thread count with one shared index (P4 on real data).
4. **Agreement** (R8.9): on the 0.7 Jaccard run, with `stop_at_invalid_middle = false` and QuickUMLS's stopwords, as M3 and M6 compared. Count documents and groups that are identical, and classify the rest with the M3 comparison's labels (ordering, normalization, others). Every difference class is explained by D12 or reference §8, or reported as unexplained with its count.
5. **spaCy pipelines** (P6, P7, P9), adapting `time_spacy.py` to take an existing index pair instead of `--size`: P7 in `mantis-compare` with `en_core_web_sm`, P6 in `mantis-compare-p6` with PyRuSH and context. Text as in step 3. Report each step's time, the QuickUMLS share p, and the pipeline speedup; and P9's read and write times in both modes.
6. **The 32-note cap:** `nlp.pipe` peak memory and time at batch sizes 1, 32, 128 and 1,000 on the step 5 text, to confirm or question the cap on real data. Report; don't change the cap.
7. **Write up:** fill in "What happened" in `performance-predictions.md` for P1, P3, P4, P5, P6, P7 and P9 (new rows, dated, with the commit), without changing the predictions. Results tables under `tools/retrieval-eval/results/` and `tools/compare/results/`, each naming the UMLS release, with README instructions that reproduce them given a UMLS folder.

## Tests

No library code changes, so no new library tests. Tool changes get the checks their folder already has (`tools/compare/test_compare.py`, `cargo test` in the tool crate). Before committing results, check them for UMLS strings: a script that fails if any results file contains a string from MRCONSO, or a CUI pattern (`C` plus seven digits) other than the synthetic range.

## Allowed dependencies

None new. The existing `tools/compare` environments (`environment.yml`, `environment-p6.yml`) and `tools/retrieval-eval`. If QuickUMLS's installer needs something these lack, stop and write the question.

## Out of scope

- Any change to the core, bindings, CLI or spaCy component, including the 32-note cap and the "first entry only" idea. Findings go in the notes file.
- Accuracy against MedMentions gold annotations, CUI mapping from 2017AA, and CI benchmarks (M7).
- Non-English UMLS, GeoNames (M9), P8 and transformer pipelines.
- Release work (the rest of M10), the migration guide (M6.5).
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`; CI or `pyproject.toml`.
- Any git commit, push or branch.

## Done when

- Steps 1–7 are done, or the notes file says which step stopped and why.
- Every committed results file passes the UMLS-string check.
- The nine AGENTS.md commands still pass (nothing in the library should have changed).

## Notes file

Write `docs/notes/M10a-umls-benchmarks.md` with these sections:
- **Summary**
- **Setup:** machine, UMLS release, vocabulary subset and options, rows and terms kept, QuickUMLS version and install details
- **Build and open**
- **Matcher against QuickUMLS**
- **Agreement:** counts, difference classes, unexplained count
- **spaCy pipelines:** P6, P7, P9, and the batch-size results for the cap
- **Predictions:** one line per prediction, pointing to its new row
- **Deviations:** check `git diff` against this file
- **Questions**
- **Suggested next steps:** what this means for M6.5 (numbers the migration guide can quote), M7 and the cap

Then stop.

## Decisions (2026-12-09, maintainer)

1. **UMLS release and location:** 2026AB, at `D:\temp_umls\2026AB\META` on the maintainer's machine. Set `MANTIS_EXTRACTOR_UMLS_DIR` to that folder for the runs; don't copy it.
2. **Text:** MedMentions abstracts only for now (titles, abstracts and long documents as in M8). Clinical notes may be added later as a second text set.
3. **M7 stays separate.** M7 reuses this task's indexes and QuickUMLS install, so keep them in a documented, git-ignored place and say where in the notes file.
4. **Plan:** M10a sits above M9 in `plan.md`.
5. **Vocabulary and options:** every English (`LAT = ENG`) row of MRCONSO, as QuickUMLS's installer reads it (no SAB, TTY or SUPPRESS filter, reference §1), every semantic type, lowercase on and Unicode normalization off on both sides, as the M6 timing used. One build per engine; no second build with normalization on and no source subset. M7 limits results to MedMentions' 21 semantic types with `accepted_semtypes` at match time, so it reuses these indexes.
