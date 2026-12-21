# M7: MedMentions accuracy and speed against QuickUMLS

**Status:** Draft. Answer the questions at the end before assigning it. The GitHub Actions part (R5.6) is not in this task; see [GitHub Actions](#github-actions-r56-not-in-this-task).
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine, which holds the UMLS release and M10a's indexes).
**Runs alongside:** M9, which may run at the same time on another machine. See [Boundaries with M9](#boundaries-with-m9).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R5.1, R5.3, R5.6, R8.6, R8.9, R12
- [decisions.md](../decisions.md): D5, D6 (all of it: corpus, CUI mapping, scoring, fair comparison), D12
- [notes/M10a-umls-benchmarks.md](../notes/M10a-umls-benchmarks.md): Setup (where the indexes live), Agreement, and the advice on time limits in Suggested next steps
- [notes/cpmerge-retrieval-tuning.md](../notes/cpmerge-retrieval-tuning.md): the current matcher timings
- [tools/medmentions/README.md](../../tools/medmentions/README.md) and `pubtator.py`; the st21pv `ReadMe.md` that `fetch.py` downloads (the 21 semantic types and 18 source vocabularies)
- [tools/compare/README.md](../../tools/compare/README.md), `tools/compare/agreement_umls.py` (how both engines run on the same tokens) and `tools/compare/check_no_umls.py`

## Goal

Score Mantis Extractor and QuickUMLS against MedMentions' gold annotations on the current UMLS release, with the same vocabulary, settings and tokens for both (R5.3, D6). Report accuracy three ways (D6) and the speed of the same runs. This gives the first release its MedMentions benchmark, run locally. Running it in GitHub Actions (R5.6) is a separate task once the maintainer decides how (see the end of this file).

This is measurement only. It changes no library code.

## Constraints

- **UMLS stays on the maintainer's machine** (D5). Mapped gold files, match outputs, CUI lists and anything else holding UMLS strings or real CUIs go in git-ignored folders (`target/m7/` or `tools/accuracy/data/`). Nothing from UMLS is committed.
- **Aggregate numbers only** in committed results and the notes file (R12): counts, percentages, times. No document text, matched strings, CUIs or TUIs. Refer to semantic types by name group ("the 21 st21pv types"), not by code, so `check_no_umls.py` passes unchanged.
- **Use M10a's builds** (`target/m10a/mantis/umls-2026AB.mantis` and `target/m10a/quickumls-index/`) unless the questions below call for another build. Don't rebuild what is already there. Rebuild the Mantis Extractor wheel from the current `main` (after the retrieval tuning) and record the commit; the index format is unchanged.
- `MANTIS_EXTRACTOR_UMLS_DIR` names the UMLS folder (2026AB, `D:\temp_umls\2026AB\META`). If it isn't set, stop and write the question.
- **Every long-running loop has a time limit and progress output from the start** (M10a's lesson). From M10a's per-abstract times, a full 4,392-document run at Jaccard 0.7 should take about 25 minutes for QuickUMLS and 10 for Mantis Extractor; stop and report if a step is heading past 4 hours.

## Steps

**1. Map gold CUIs forward** (`tools/accuracy/map_cuis.py`, D6)

MedMentions was annotated against UMLS 2017AA. For each distinct gold CUI in both annotation sets:
- **Unchanged:** the CUI is in the current MRCONSO. Keep it.
- **Merged:** MRCUI maps it to exactly one current CUI through synonym (`SY`) rows. Follow the chain to a current CUI, guarding against cycles, and keep the new CUI.
- **Set aside:** deleted (`DEL`) with no successor, split (more than one current successor), only broader, narrower or other relations (`RB`, `RN`, `RO`), or not found at all.

Then recheck semantic types for the st21pv set against the current MRSTY: a mapped CUI whose current types are no longer among the 21 types or their descendants is set aside too. Descendants come from MRSTY's tree number column (`STN`): a type is a descendant if its tree number starts with one of the 21 types' tree numbers. Compute this from the release at run time; don't write the expanded list into the repository.

Write the mapped gold under `tools/accuracy/data/` and report, for each annotation set: distinct CUIs and mentions kept unchanged, merged and set aside (by reason), and the share of mentions set aside. **Stop for review** if more than the limit in question 3 is set aside (D6's fallback to an older release is the maintainer's call).

**2. Semantic-type filter.** The st21pv runs use `accepted_semtypes` with the 21 types and their descendants, computed as in step 1, for both engines. The `full` runs use no filter.

**3. Run both engines** (`tools/accuracy/run.py`, in the `mantis-compare` environment, one thread)
- **Text:** every document, title and abstract joined by one space as `pubtator.py` builds them. Scores are reported for the official test split and for all 4,392 documents.
- **Tokens:** both engines match the same `en_core_web_sm` tokens, as `agreement_umls.py` does, so tokenization isn't a difference between them. Also run Mantis Extractor with its built-in tokenizer and its defaults, as the line a user gets out of the box.
- **Settings:** Jaccard at 0.7, 0.8, 0.9 and 1.0; window 5; best match on; QuickUMLS's stopwords; overlap criteria `score`; QuickUMLS's defaults otherwise. Lowercase as built (on). Each engine runs in its own process and saves its matches under `target/m7/` (git-ignored).
- **What counts as a prediction:** for each match group, the concepts its best entries name. Say in the notes exactly which entries are kept (the top entry only, or every entry tied for the best similarity) and use the same rule for both engines.
- **Offsets:** check on `tools/medmentions/tests/sample_pubtator.txt` and a handful of real documents that predicted offsets and gold offsets use the same unit (Python string indices), before scoring.

**4. Score** (`tools/accuracy/score.py`, standard library only)

Three scores (D6), each with precision, recall and F1, reported separately:
- **Exact:** same start, end and CUI.
- **Overlap:** spans overlap by at least one character and the CUI is the same. Each gold mention and each prediction is matched at most once (greedy by start offset, then by end offset, so the result is deterministic, R8.6).
- **Per document:** the set of distinct CUIs in a document, compared with the gold set.

Gold mentions that step 1 set aside are removed from the gold before scoring, and predictions at the same span are not counted against either engine. Report how many predictions that removed.

**5. Speed of the same runs.** For each engine and threshold: total wall time, documents per second, and median and p99 time per document, with the matcher already open and warm (one untimed pass over the first 50 documents). This updates M10a's numbers on the tuned build; it is not a new grid.

**6. Write up**
- Results tables in `tools/accuracy/results/medmentions-umls-2026AB.md`, naming the UMLS release, the commit, both engines' versions, the machine, and every setting.
- `tools/accuracy/README.md`: how to reproduce every number given a UMLS folder and M10a's builds, and the attribution for MedMentions (CC0) as `tools/medmentions/README.md` gives it.
- Run `check_no_umls.py` on every committed results file before writing the notes.

## Tests

`tools/accuracy/tests/`, run with `uv run pytest tools/accuracy`, on synthetic data only (made-up CUIs `C9000001`–`C9999999`, made-up types `T900`–`T999`):
- **CUI mapping** on a hand-written MRCUI, MRCONSO and MRSTY: unchanged, a one-step merge, a two-step merge, a cycle, a deletion, a split, broader-only, not found, and a merged CUI whose new types fall outside the filter.
- **Descendant types** from tree numbers, including a type whose tree number is a prefix of an unrelated one's as text but not as a path (`A1.2` and `A1.21`).
- **Scoring** on hand-built gold and predictions: each of the three scores, overlap matching at most once, set-aside gold removed, and identical results when predictions arrive in another order.
- Engine runs are not tested in CI (they need UMLS). Test that `run.py`'s output parser and the prediction rule from step 3 work on saved synthetic output.

## Allowed dependencies

None new. The existing `mantis-compare` environment, `tools/medmentions` and `tools/compare`. Scripts in `tools/accuracy/` use the Python standard library, plus spaCy and QuickUMLS where they run inside `mantis-compare`.

## Boundaries with M9

M9 may run at the same time on another machine. To keep the two branches from colliding:
- M7 creates `tools/accuracy/` and writes its results there.
- M7 may import from `tools/medmentions` and `tools/compare` but doesn't change them. If a change seems needed there, write the question.
- M7 doesn't touch `tools/geonames/`, `docs/examples/` or `.github/workflows/`. M9 doesn't touch `tools/accuracy/`.
- Neither edits `docs/plan.md`; the maintainer updates it after merging.

## Out of scope

- **GitHub Actions** (R5.6) and any change to `.github/workflows/`. See below.
- Any change to the core, bindings, CLI or spaCy component. Accuracy findings that suggest a library change go in the notes.
- Tuning settings to raise accuracy, entity linking beyond what the matchers return, and learned models.
- Other corpora, clinical notes, non-English UMLS and GeoNames (M9).
- The migration guide (M6.5) and release work (M10).
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `AGENTS.md`, `pyproject.toml` or CI.
- Any git commit, push or branch.

## Done when

- Steps 1–6 are done, or the notes say which step stopped and why.
- Every committed results file passes `check_no_umls.py`.
- `uv run pytest tools/accuracy` passes, and the nine AGENTS.md commands still pass.

## Notes file

Write `docs/notes/M7-medmentions-benchmark.md` with these sections:
- **Summary**
- **Setup:** machine, UMLS release, builds reused, commit, engine versions, settings
- **CUI mapping:** counts per annotation set and reason
- **Accuracy:** the three scores per engine, annotation set, split and threshold
- **Speed**
- **Differences between the engines:** what drives the larger accuracy differences, in aggregate (for example, how many come from D12's deviations)
- **Deviations:** check `git diff` against this file
- **Questions**
- **Suggested next steps:** including what the GitHub Actions task needs from these scripts

Then stop.

## GitHub Actions (R5.6), not in this task

R5.6 asks for benchmarks in GitHub Actions, with every compared tool on the same runner. For MedMentions that means UMLS and a QuickUMLS install on a runner, which this task can't decide:
- **Licence (D5):** UMLS can't be in the repository, and caching UMLS files or indexes in Actions raises the same question.
- **Size:** M10a's QuickUMLS install peaked at 15.6 GB of private memory and took 17 minutes; the two indexes take 6.6 GB on disk, before the UMLS files themselves. GitHub's standard Linux runner for public repositories has 16 GB of RAM and about 14 GB of free disk.

Ways to do it, for the maintainer to choose between after M7:
- **A.** A GitHub-hosted runner downloads UMLS each run with an API key kept as a repository secret, and builds both indexes. This probably needs a larger (paid) runner, and still raises the caching question.
- **B.** A self-hosted runner on the maintainer's machine, started only by hand (`workflow_dispatch`) or on a schedule from `main`, never by pull requests. UMLS never leaves the machine.
- **C.** The CI benchmark runs speed only on a public vocabulary (such as RxNorm, which D5 names), and MedMentions accuracy stays a local run. This meets R5.6 only for speed.

M7's scripts should take every path from arguments or environment variables, so any of these can call them unchanged.

## Questions for the maintainer (before assigning)

1. **Source vocabularies.** MedMentions' st21pv set was built from 18 source vocabularies; M10a's indexes hold every English source. Score st21pv against M10a's indexes only, or also against a second pair of builds limited to those 18 sources (a filtered MRCONSO for QuickUMLS's installer, about 17 more minutes and 4.6 GB, and a mapping with `keep_if` on `SAB` for Mantis Extractor)? Some of the 18 may have been renamed or retired since 2017 (NDFRT, for one); the agent would report which are missing. Suggested: both, since the 18-source build is how st21pv's concepts were defined, and the all-source build is what users run.
2. **Which entries count as predictions** (step 3): the top entry of each group only, or every entry tied for the best similarity? Suggested: the top entry only, as a user of either engine with best match would read it, with the tied-entries count reported.
3. **Mapping loss limit** (step 1): what share of set-aside gold mentions should stop the run for review? Suggested: 5% of the st21pv mentions.
4. **Thresholds:** Jaccard 0.7–1.0 only, or also Cosine and Dice at 0.7? M10a found them 4.3× (Mantis Extractor) and 5.5× (QuickUMLS) slower per abstract than Jaccard 0.7. On all 4,392 documents that is roughly 2 hours per measure for QuickUMLS and 40 minutes for Mantis Extractor, against about 25 and 10 minutes at Jaccard 0.7. Suggested: Jaccard only, with Cosine and Dice on the test split if wanted.
