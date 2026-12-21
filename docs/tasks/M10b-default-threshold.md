# M10b: Raise the default threshold, then re-run the experiments that used it

**Status:** Done (2026-12-13). The default is 0.9 (Decisions, item 3), included in the 0.0.2 draft-release wheels. Notes: [M10b-default-threshold.md](../notes/M10b-default-threshold.md). The maintainer confirmed the Part A examples on 2026-12-14. Part B was to land before the first release (M10), because a default is part of the public interface and changing it after release would break users' results.
**Assigned to:** whichever agent the maintainer chooses, one part at a time, each part its own commit (local mode, on the maintainer's machine, which holds MIMIC-IV-Note, MedMentions, the UMLS indexes and the saved M7, X1 and X2 runs).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R8.6, R8.8, R12
- [decisions.md](../decisions.md): D5, D12 (especially item 4, which matters at 0.9)
- [notes/X2-threshold-speed.md](../notes/X2-threshold-speed.md): speed at every threshold from 0.70 to 1.00
- [tools/accuracy/results/medmentions-umls-2026AB.md](../../tools/accuracy/results/medmentions-umls-2026AB.md): accuracy at 0.7, 0.8, 0.9 and 1.0
- [notes/X1-mimic-iv-throughput.md](../notes/X1-mimic-iv-throughput.md) and [tools/mimic/README.md](../../tools/mimic/README.md): the MIMIC harness and its rules

## Goal

Mantis Extractor's default Jaccard threshold is 0.7, copied from QuickUMLS. The maintainer's hypothesis is that 0.7 is too low: it lets in false positives that cost accuracy and time. This task:

- **A.** Checks the hypothesis on MIMIC-IV, by looking at the most frequent extractions at 0.7 for false positives that a higher threshold would remove. Two or three clear examples are enough.
- **B.** Changes the default in every interface to a new value, **T**, which the maintainer chooses after Part A.
- **C.** Re-runs every experiment whose result was measured at 0.7 only because 0.7 was the default. Sweeps are not re-run.

## Evidence so far

- **Accuracy (M7, MedMentions, full gold, test documents):** QuickUMLS's exact F1 rises from 22.0 at 0.7 to 26.7 at 0.8, 30.7 at 0.9 and 31.0 at 1.0. Precision and recall both rise. Mantis Extractor is within 0.1 F1 at every threshold.
- **Speed (X2):** from 0.7 to 0.9, mean time per document falls 6.6–9.6× for Mantis Extractor and 2.1–7.2× for QuickUMLS, and the speedup over QuickUMLS rises: at 0.7 it is 3.2–6.8× and at 0.9 it is 4.3–21× across the three cells.
- **Literature:** 0.70 is QuickUMLS's default and a recurring setting in published studies. 0.90 had the clearest support as a deliberately chosen stricter setting. The studies cover different tasks and do not establish how often each threshold is used in production. [Literature review](../notes/M10b-default-threshold.md#literature-review)

## Constraints

- **The agent never reads MIMIC text.** That includes note text, matched spans and context snippets, even short ones, because reading them sends them to an online model service. PhysioNet's data use agreement and its guidance on online services rule that out. Only the maintainer reads text, in a local file. The agent works from counts, concept IDs, semantic types, similarity scores and UMLS term strings, which come from the vocabulary and not from MIMIC.
- **MIMIC stays on the maintainer's machine**, as in X1 and X2. The folder comes from `MANTIS_EXTRACTOR_MIMIC_DIR` or `--mimic-dir`. No path from the maintainer's machine goes in code, results or notes.
- **Never in committed files, logs or error messages** (R12): note text, matched strings from MIMIC, MIMIC identifiers (`note_id`, `subject_id`, `hadm_id`, ...) or CSV row positions. Per-match records stay under `target/m10b/`, which git ignores.
- **UMLS stays on the maintainer's machine** (D5). Committed files may name CUIs, preferred names, semantic types and counts, and the UMLS term strings of the two or three examples. Nothing that rebuilds part of UMLS.
- **Long runs:** every run has a time limit and prints progress to stderr. Estimate each step before starting it, and alert the maintainer as soon as a step passes 1.5× its estimate. Part C stops for approval before any run (step C2). Never plan more than 8 hours in total.

## Part A: False positives at 0.7 on MIMIC-IV

### A1. Collect the matches (tool change)

Add a way to save each match, locally only. That can be an option on `tools/mimic/run.py` or a new script in `tools/mimic/`, with offline tests on synthetic data (`C9000001`-range concepts).

- **Run:** the X1 medspaCy pipeline with X2's settings (UMLS 2026AB, every semantic type, window 5, Mantis Extractor's default options). Run it over the X1 probe sample (1,000 discharge summaries and 1,000 radiology reports, as copied under `target/x2/mimic/samples`) at 0.7, 0.8, 0.85, 0.9 and 1.0. Mantis Extractor alone is enough; QuickUMLS matches it within 1%.
- **Each match, under `target/m10b/`:** a document position, span offsets, CUI, similarity, the retrieved UMLS term, preferred name and semantic types.

### A2. Rank the candidates (agent, no text)

From the 0.7 run, count matches by (CUI, retrieved UMLS term). Take the **top 30 by frequency among matches with similarity below 1.0**. These are the matches a higher threshold removes or changes.

For each candidate, write the following to a local file:
- the count at 0.7;
- how many of the same spans still match the same CUI at 0.8, 0.85, 0.9 and 1.0;
- similarity quartiles;
- the semantic type;
- the length of the retrieved term in characters.

Mark the candidates that look most likely to be false positives on vocabulary evidence alone: short terms, abbreviations, semantic types that rarely fit clinical notes, low similarity, or a count that drops sharply at 0.8 or 0.9. Write the reasons in the notes.

### A3. Review sheet (maintainer reads, agent does not)

The tool writes `target/m10b/review.md`. For each of the 30 candidates it gives the five most frequent distinct matched strings, with counts, and up to three short contexts (about 40 characters on each side). The agent writes this file but never opens, prints or summarizes it.

The maintainer marks each candidate as a false positive, correct, or unclear, and picks **2 or 3 examples**. No more are needed.

### A4. Write up

Write the notes for the 2 or 3 examples. For each, give:
- the CUI and preferred name;
- the retrieved UMLS term and its semantic type;
- the similarity;
- mention counts at each threshold;
- a description of what the text actually said, in the maintainer's own general words (for example, "a dose unit" or "a different drug whose name differs by one letter").

The matched MIMIC string itself appears only if the maintainer approves that string explicitly.

Also give aggregate shares per note type: of all matches at 0.7, the share with similarity below 1.0, below 0.9 and below 0.8.

**Optional, if cheap (no MIMIC, public text):** precision by similarity band on MedMentions, from M7's saved runs. Use bands [0.7, 0.8), [0.8, 0.9), [0.9, 1.0) and exactly 1.0, with Mantis Extractor on the same tokens, the all index, and no filter and st21pv. If the saved runs don't keep each prediction's similarity, skip this and say so. Don't re-run M7.

End Part A with a recommended value for T and the reasons, for the maintainer to decide. The candidates are 0.8, 0.85 and 0.9. Take into account D12 item 4: at 0.9, QuickUMLS drops many candidates exactly at the threshold, so comparisons with QuickUMLS at 0.9 show more expected differences than at 0.8 or 0.85.

## Part B: Change the default to T

Start only after the maintainer has written T into this file under "Decisions".

1. **One source of truth.** Define the default once in the core (for example `DEFAULT_THRESHOLD`), and use it in `MatchOptions`, the extractor and source options, the CLI flag and the TOML config. Python signatures in `crates/python/src/lib.rs` and `_core.pyi` repeat the literal, so add a test that fails if any interface disagrees with the core value. The interfaces are Rust, `Matcher.match`, `Source`, the spaCy component's config, the CLI flag and the TOML config.
2. **Comparisons stay like for like.** Audit `tools/` and the tests for every place that relies on Mantis Extractor's default threshold while QuickUMLS uses its own default (0.7). Make the threshold explicit there. List every change in the notes. Matching behavior tests whose expected results come from the reference document pass 0.7 explicitly.
3. **Index files:** check that no index or config file stores a default threshold. If one does, stop and report.
4. **Docs:**
   - Update every place that states the default: README, guides, `docs/architecture.md`, CLI help, the config example and docstrings.
   - In the [migration guide](../guides/migrating-from-medspacy-quickumls.md), say plainly that QuickUMLS's default is 0.7 and Mantis Extractor's is T. Say that to reproduce a QuickUMLS pipeline that relied on the default, set `threshold` to 0.7. Check that the guide's examples still state their threshold explicitly.
5. **D12 item 6** (the maintainer authorizes this edit to `docs/decisions.md` in this task): the new default as an intentional deviation from QuickUMLS. Give what changed, why (Part A, M7, X2), and how to reproduce QuickUMLS.
6. Run the nine AGENTS.md commands, and the tool tests in `tools/*/tests`.

## Part C: Re-run the experiments that used the default

### C1. Inventory (no runs)

Go through every committed result under `tools/*/results/`, every number in README and `docs/guides/`, and every summary in `docs/notes/` that states a threshold. Put each in one class:

| Class | What | Action |
|---|---|---|
| 1 | A sweep that already includes T (M7, X2, M10a's Jaccard grid) | No re-run. Update any text that calls 0.7 "the default" |
| 2 | An explicit threshold that isn't the default (X1 and README's MIMIC rows at 0.9, M9 and README's GeoNames rows at 1.0 and 0.8, README's MedMentions rows at 1.0) | No change |
| 3 | Measured at 0.7 because it was the default | Re-run at T |
| 4 | Measured at 0.7 on purpose as the hardest case, for engineering choices (M8b profiling, the CPMerge tuning follow-up, M8c) | Proposed: no re-run, because the decisions they supported don't depend on the default. The maintainer confirms in C2 |

Candidates for class 3 found while writing this task (the inventory is authoritative):
- M10a: Cosine, Dice and Overlap at 0.7.
- M10a: agreement with QuickUMLS on 1,000 abstracts at 0.7.
- M10a: spaCy pipelines P6, P7 and P9 (`tools/compare/time_spacy.py`).
- `tools/compare/results/spacy-timing.md` and `umls-2026AB-spacy.md`.

M10a's Jaccard grid already has 0.8 and 0.9. Only the headline sentence changes if T is one of them.

### C2. Plan and stop

For every class 3 item (and class 4, if the maintainer wants), give:
- the original task and tool;
- the settings, unchanged except the threshold;
- the estimated time, from the original run's logs;
- the time limit.

Write this in the notes and **stop for the maintainer's approval before running anything.**

### C3. Re-run

- Use the same machine, with a release wheel built from the Part B commit installed in every environment that runs Mantis Extractor. Record that commit.
- Keep each original run's protocol: sample, warm-up, pinning, environment. Only the threshold changes.
- **Keep the old results.** Write the new ones to new files or new sections labeled with the threshold, and add the threshold to any table that lacks it.
- Where QuickUMLS runs alongside, pass it T explicitly.
- At 0.9, agreement differences from D12 item 4 are expected. Count them and explain them; they are not failures.
- Run the results checks the original tools have (`tools/mimic/check_results.py` for anything from MIMIC).

## Tests

- **Part A:** offline tests for saving matches and for ranking, on synthetic data. Add a test that the agent-facing ranking file contains no matched strings or context.
- **Part B:** the default-agreement test across interfaces. Existing tests updated to pass 0.7 explicitly where their expected results depend on it. The nine AGENTS.md commands and all tool tests pass.
- **Part C:** the tool tests and results checks of each tool re-run.

## Allowed dependencies

None new. If something seems needed, stop and write the question.

## Out of scope

- Changing any other default: similarity measure, window, overlap criterion, `rank_by_similarity` or `stop_at_invalid_middle`.
- New sweeps or new corpora; re-running M7 or X2.
- Measures other than Jaccard for choosing T. Whether docs warn against Cosine, Dice and Overlap at low thresholds (M10a question 2) stays deferred.
- Changes to `docs/requirements.md`, `docs/reference/`, `AGENTS.md`, CI or `pyproject.toml`. `docs/decisions.md` only for D12 item 6 in Part B.
- Any git commit, push or branch.

## Done when

- **Part A:** 2 or 3 examples are written up with the maintainer's verdicts, plus the aggregate shares and a recommended T.
- **Part B:** the default is T everywhere, D12 item 6 is written, and all checks pass.
- **Part C:** the inventory is approved, the class 3 runs are done or the notes say which stopped and why, and the results checks pass.

## Notes file

Write `docs/notes/M10b-default-threshold.md`, with one section per part:
- **Part A:** Summary, Candidates, Examples, Recommendation.
- **Part B:** Changes, Comparison audit, Checks.
- **Part C:** Inventory, Plan, Results, Deviations.

Add Questions as needed. Then stop.

## Decisions

Answered by the maintainer on 2026-12-13:

1. **The agent may read matched strings, but no context** (the alternative to the proposal that only the maintainer reads MIMIC text). The review sheet with contexts stays the maintainer's.
2. **Class 4 isn't re-run.**
3. **New default T = 0.9**, after Part A.
4. **Part C runs without stopping at C2** ("proceed to the next step without stopping"). The plan and estimates are still written to the notes before the runs, and the long-run limits still apply.
