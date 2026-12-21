# M10b notes

## Part A

### Summary

The hypothesis holds: at 0.7, the most frequent approximate matches in MIMIC-IV notes are mostly false positives, and a higher threshold removes them.

- **MIMIC-IV, the 30 most frequent approximate matches at 0.7** (similarity below 1.0, 22,773 mentions over 1,000 discharge summaries and 1,000 radiology reports):
  - 16 of the 30 are clear false positives on the matched strings alone (16,162 mentions). 0.8 removes 71% of those mentions, 0.85 and 0.9 remove 97%, and 1.0 removes all.
  - 8 are inflections of the right word (3,466 mentions; for example a past tense matched to the verb's concept). 0.9 drops 96% of them.
  - 6 are unclear without context.
- **MedMentions, from M7a's saved runs (public text, no new runs):** with Mantis Extractor's default options at 0.7 and no filter, exact precision is 5.8% for similarity [0.7, 0.8), 11.8% for [0.8, 0.9), 27.6% for [0.9, 1.0) and 27.7% for exact matches. Everything below 0.9 is mostly wrong. (Corrected in Part B: Part A first used M7's runs, which have QuickUMLS's entry order; see [Deviations](#deviations).)
- **Approximate matches are a small share:** at 0.7, 5.2% of matches in discharge summaries and 7.5% in radiology reports have similarity below 1.0. Raising the threshold changes few mentions, but most of the ones it removes are wrong.
- **Recommendation: T = 0.9.** See [Recommendation](#recommendation).

### Setup

- **Matches (A1):** [tools/mimic/matches.py](../../tools/mimic/matches.py) `collect`, in the `mantis-compare-p6` environment, over the X1 probe sample (1,000 discharge summaries and 1,000 radiology reports, as copied to `target/x2/mimic/samples`). The pipeline and settings are X2's: `medspacy.load()` without PyRuSH, the target matcher or context; UMLS 2026AB (`target/m10a/mantis/umls-2026AB.mantis`); every semantic type; Jaccard; window 5; minimum length 3; score overlap criterion; QuickUMLS's stopwords; Mantis Extractor's default options. Thresholds 0.7, 0.8, 0.85, 0.9 and 1.0, one process each, one note at a time, no errors.
- **Wheel:** the X2 release wheel (`mantis_extractor-0.0.1-cp311-abi3-win_amd64.whl`, built from `45b2751`). No library code changed between that commit and this branch's base (`ada2c70`).
- **Time:** 6.1 min at 0.7, 2.7 at 0.8, 1.7 at 0.85, 1.2 at 0.9, 0.9 at 1.0. 13 minutes in all, within the 15–20 minute estimate.
- **Ranking (A2):** `matches.py rank` counts the 0.7 matches below similarity 1.0 by (CUI, retrieved term) and keeps the top 30. For each, it counts how many of the same spans (same note, offsets and CUI) the higher thresholds still return. Preferred names come from `MRCONSO.RRF` in the 2026AB folder named in M10a's decision 1, passed as `--umls-dir` because `MANTIS_EXTRACTOR_UMLS_DIR` wasn't set.
- **Local files**, under `target/m10b/`, never committed: every match at each threshold (`matches-j*.json.gz`), the ranked candidates with their matched strings (`candidates.md`, `candidates.json`), the review sheet with contexts (`review.md`), and the aggregate shares (`shares.json`).
- **Who read what (decision 1, as answered on 2026-12-13):** the agent read the matched strings in `candidates.md`, never any context, and never opened `review.md`.
- **MedMentions bands:** [tools/accuracy/bands.py](../../tools/accuracy/bands.py) reads M7a Part B's saved runs `mantis-all-none-j0.7` and `mantis-all-st21pv-j0.7` in `target/m7a-b/runs` (Mantis Extractor, same tokens, all index, default options including similarity-first entry order). It splits each run's predictions by the top entry's similarity and scores exact matches as `score.py` does.

### Candidates

Matches per threshold over the sample, and the share at 0.7 below each similarity:

| Note type | 0.7 | 0.8 | 0.85 | 0.9 | 1.0 | Below 1.0 | Below 0.9 | Below 0.8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Discharge summaries | 769,978 | 747,835 | 734,297 | 731,343 | 729,908 | 5.2% | 5.0% | 2.9% |
| Radiology reports | 92,752 | 87,803 | 86,485 | 85,968 | 85,805 | 7.5% | 7.3% | 5.3% |

The agent's first pass over the top 30 used only the matched strings and the concept:

| Verdict | Candidates | Mentions at 0.7 | Kept at 0.8 | 0.85 | 0.9 | 1.0 |
|---|---:|---:|---:|---:|---:|---:|
| False positive | 16 | 16,162 | 4,655 | 529 | 515 | 0 |
| Correct (an inflection of the same word) | 8 | 3,466 | 1,342 | 387 | 146 | 0 |
| Unclear without context | 6 | 3,145 | 2,431 | 3 | 0 | 0 |

The false positives fall into a few kinds:
- A common English word matched to an unrelated concept: an organism, a gene, a cancer consortium, a mutation type, an HL7 code.
- A clinical abbreviation matched to an unrelated term: a lab abbreviation matched to an allele and to a noun.
- A negated finding matched to its opposite.
- A dose matched to a different dose.

Most of them are at similarity 0.70–0.75, and 0.8 removes them. A second group at exactly 0.80 (a common word matched to a near-homograph concept) survives 0.8 and goes at 0.85. The [maintainer's review](#examples) of `review.md` is still to confirm these verdicts.

The 8 correct candidates are mostly verb or plural forms matched to the base word's concept (similarity 0.71–0.90). A higher threshold loses those mentions; recall at 0.9 depends on whether the base form also appears in the vocabulary.

### Examples

Three examples, chosen by the agent from `candidates.md`. They are for the maintainer to confirm against `review.md`. The matched MIMIC strings are left out until the maintainer approves each one.

| | 1 | 2 | 3 |
|---|---|---|---|
| CUI | C1012307 | C0700124 | C4489276 |
| Preferred name | Therea | Dilated | Readmission |
| Retrieved term | therea | distended | readmission |
| Semantic type | T204 Eukaryote | T033 Finding | T058 Health Care Activity |
| Similarity | 0.75 | 0.70 | 0.90 |
| Mentions at 0.7 / 0.8 / 0.85 / 0.9 / 1.0 | 4,277 / 0 / 0 / 0 / 0 | 208 / 0 / 0 / 0 / 0 | 517 / 517 / 515 / 515 / 0 |
| What the text said | A common English word, mostly at the start of a sentence, in both note types (1,979 discharge, 2,298 radiology). It is the single most frequent approximate match, and it names a genus of insects | The negated form of the term, so the concept is the opposite of what the note says | A different hospital event whose name contains the term (an admission before, not a readmission). It survives 0.9, so 0.9 doesn't remove every false positive |

Example 3 is also the reason 1.0 isn't the only safe choice to consider. But 1.0 also drops every correct inflection, and on MedMentions (test split, default options) exact F1 at 0.9 is 31.1 with no filter against 31.0 at 1.0, and 27.8 with st21pv at both.

### MedMentions by similarity band

Exact precision of each run's predictions by the similarity of the group's top entry, over all 4,392 documents. These are M7a Part B's saved runs at 0.7, with Mantis Extractor's default options:

| Run | Similarity | Predictions | Share | Exact | Precision |
|---|---|---:|---:|---:|---:|
| all index, no filter | [0.7, 0.8) | 17,975 | 3.7% | 1,051 | 5.8% |
| | [0.8, 0.9) | 23,649 | 4.9% | 2,791 | 11.8% |
| | [0.9, 1.0) | 1,616 | 0.3% | 446 | 27.6% |
| | 1.0 | 443,330 | 91.1% | 123,024 | 27.7% |
| all index, st21pv | [0.7, 0.8) | 40,429 | 10.3% | 493 | 1.2% |
| | [0.8, 0.9) | 37,934 | 9.7% | 1,165 | 3.1% |
| | [0.9, 1.0) | 1,582 | 0.4% | 231 | 14.6% |
| | 1.0 | 311,918 | 79.6% | 70,631 | 22.6% |

The [0.9, 1.0) band matches exact matches in precision without st21pv and is about two thirds of it with st21pv, but it is under 0.5% of predictions either way.

With QuickUMLS's entry order (M7's runs) the bands are lower still: 2.4%, 6.2%, 20.2% and 22.2% without a filter, and 0.9%, 2.3%, 9.8% and 17.9% with st21pv.

Exact F1 on the test split with the default options (M7a Part B), by threshold: 30.5, 30.9, 31.1 and 31.0 at 0.7, 0.8, 0.9 and 1.0 with no filter; 24.7, 26.3, 27.8 and 27.8 with st21pv; 29.9, 32.0, 33.5 and 33.1 on the sources index with st21pv. 0.9 is the best or tied for best in each.

### Recommendation

**T = 0.9.**
- **Accuracy:** on MIMIC, 0.85 and 0.9 remove the same 97% of the false-positive mentions among the top 30, against 71% at 0.8. On MedMentions with the default options, predictions below 0.9 have 1–12% exact precision, against 23–28% for exact matches, and exact F1 is highest (or tied) at 0.9 on every index and filter.
- **Speed:** X2 measured 0.9 as 2.1–7.2× faster than 0.7 for QuickUMLS and 6.6–9.6× for Mantis Extractor. Here, 0.9 took a fifth of 0.7's time (1.2 against 6.1 minutes).
- **Literature:** 0.9 is the value with the clearest support as a deliberately chosen stricter setting ([Literature review](#literature-review)).
- **Against 0.9:** D12 item 4. At 0.9, QuickUMLS drops many candidates exactly at the threshold, so comparisons with QuickUMLS at 0.9 show more expected differences than at 0.8 or 0.85. That affects comparisons, not users, and comparisons set the threshold explicitly anyway.
- **0.85 instead:** it removes the same false positives here and keeps a few more inflections (387 against 146 mentions). The data here don't separate 0.85 from 0.9 on accuracy; 0.9 is faster and better supported.

### Deviations

- **Decision 1 was answered the other way:** the agent read the matched strings (no context), as the maintainer chose. It made the first-pass verdicts and chose the three examples itself, for the maintainer to confirm.
- **MedMentions runs corrected in Part B:** Part A first read M7's saved runs (`target/m7/runs`), which predate similarity-first entry order (D12 item 5), and described them as default options. Part B re-ran `bands.py` on M7a Part B's runs (`target/m7a-b/runs`), which have the default order, and replaced the numbers. The conclusion is the same; the gap is smaller (5.8% and 11.8% below 0.9 against 27.7% for exact matches, no filter). `bands.py` now reads `target/m7a-b/runs` by default.
- **UMLS folder:** `MANTIS_EXTRACTOR_UMLS_DIR` wasn't set, so the 2026AB folder from M10a's decision 1 was passed as `--umls-dir`, only for preferred names.

### Questions

1. ~~Do you confirm the three examples, and may the notes show their matched strings?~~ Confirmed 2026-12-14 by the maintainer. The README and the threshold guide quote them, as asked in Part B.
2. ~~New default T~~ Decided 2026-12-13: 0.9.

### Literature review

0.90 had the clearest support as a deliberately chosen stricter setting.

This focused review looked at published QuickUMLS settings, threshold sweeps, and related lexical matching methods. The studies use different vocabularies, text, and evaluation goals. They support a shortlist for Part A and provide limited evidence about how often each value is used in practice.

| Threshold | Evidence |
|---|---|
| **0.70 Jaccard** | This is QuickUMLS's default. Independent studies used it for clinical concept annotation and for dietary-supplement extraction from PubMed abstracts. In the original QuickUMLS sweep from 0.60 to 1.00, 0.70 had the highest reported QuickUMLS F1 on i2b2 (0.63) and tied 0.60 for the highest on THYME (0.72). [QuickUMLS defaults](https://github.com/Georgetown-IR-Lab/QuickUMLS) · [Original evaluation, Tables 1–3](https://ir.cs.georgetown.edu/downloads/quickumls.pdf#page=3) · [Clinical annotation evaluation, Table 3](https://aclanthology.org/U16-1002.pdf#page=6) · [Dietary-supplement study](https://pmc.ncbi.nlm.nih.gov/articles/PMC7566420/). A 2026 study of drug indications in FDA labels used Jaccard 0.70; QuickUMLS had the lowest precision of nine methods (0.058, F1 0.106) and the lowest precision for 18 of 20 drugs. [Drug-indication study](https://pmc.ncbi.nlm.nih.gov/articles/PMC13274338/) |
| **0.80–0.85** | The original QuickUMLS paper tested 0.80 on all three corpora. Silverman et al. used Jaccard 0.80 on three clinical-note corpora (2010 i2b2/VA, MiPACQ, Fairview), chosen with MetaMap's score cutoff of 800 "to minimize false positives, as determined by our prior experience with these systems". [Boolean-ensemble study, Methods](https://arxiv.org/abs/2108.02255). A clinical-trial analysis reported Jaccard above 0.80 for mapping risk-factor terms. It described this as the default, which conflicts with the upstream documentation. AutoMeTS used QuickUMLS similarity above 0.85 to select medically relevant Wikipedia sentences. Those applications offer precedents for middle cutoffs, with limited evidence about extraction from clinical notes. [Original evaluation](https://ir.cs.georgetown.edu/downloads/quickumls.pdf#page=3) · [Clinical-trial analysis](https://pmc.ncbi.nlm.nih.gov/articles/PMC8083215/pdf/#page=3) · [AutoMeTS, §2](https://aclanthology.org/2020.coling-main.122.pdf#page=2) |
| **0.90** | The original QuickUMLS paper reported its highest drug-review F1 at 0.90 (0.48, versus 0.47 at 0.80 and 0.46 at 1.00). A later adverse-drug-reaction study adopted 0.90. Zaghir et al. compared 0.70 and 0.90 on MIMIC-III and reported better downstream diagnosis prediction at 0.90 for both semantic-type lists. MMUGL's instructions explicitly use Jaccard 0.90 and a six-token window for concept extraction on MIMIC-III. [Original evaluation, Table 3](https://ir.cs.georgetown.edu/downloads/quickumls.pdf#page=4) · [Adverse-drug-reaction study, §4.3](https://aclanthology.org/D19-1239.pdf#page=6) · [MIMIC-III prediction study, §5](https://pmc.ncbi.nlm.nih.gov/articles/PMC8982755/) · [MMUGL extraction settings](https://github.com/ratschlab/mmugl#medical-concept-extraction) |
| **0.99–1.00 Jaccard** | A practitioner write-up selected 0.99 on MedMentions for span and semantic-type prediction after changing the tokenizer. The original QuickUMLS sweep included 1.00 as its maximum-similarity endpoint. On i2b2 at 1.00, QuickUMLS had precision 0.67, recall 0.54 and F1 0.60 against cTAKES's 0.71, 0.53 and 0.61, which the authors call "nearly identical performances to cTAKES … while being over 25 times faster" (143 against 3,852 ms per document). [MedMentions practitioner write-up](https://medium.com/data-science/doing-almost-as-much-with-much-less-a-case-study-in-biomedical-named-entity-recognition-efa4abe18ed) · [Original evaluation](https://ir.cs.georgetown.edu/downloads/quickumls.pdf#page=4) |

Related systems illustrate why the metric matters. One biomedical NER study selected cosine 0.80 for SimString after preliminary experiments. Kate tuned a cosine 0.70 baseline for linking already-identified clinical spans to UMLS concepts. A clinical normalization system selected a maximum edit distance of three in its approximate matching step. SimString's own paper runs its experiments at cosine 0.7. SimSem queries SimString with cosine from 1.0 down to 0.7 in steps of 0.1 and stops at 0.7 because "very low thresholds introduces a large degree of noise". medkit's SimString matcher defaults to Jaccard 0.9. scispaCy's entity linker defaults to 0.7, but its score is the cosine similarity of character 3-gram TF-IDF vectors (`char_wb`) from an approximate nearest-neighbour index, not SimString's set similarity, and it applies 0.95 to concepts without a definition. Each cutoff applies to its own metric and matching task. [SimString biomedical NER study](https://aclanthology.org/2021.ranlp-1.117.pdf#page=6) · [Kate's clinical normalization study](https://pmc.ncbi.nlm.nih.gov/articles/PMC11740540/) · [Multi-pass clinical normalization study, §5.3.3](https://www.atala.org/sites/default/files/TAL_61_2_2.pdf#page=12) · [SimString (Okazaki and Tsujii, Coling 2010)](https://aclanthology.org/C10-1096.pdf) · [SimSem (Stenetorp et al., BioNLP 2011), §3](https://aclanthology.org/W11-0218.pdf) · [medkit `SimstringMatcher`](https://medkit.readthedocs.io/en/0.14.0/reference/api/medkit/text/ner/simstring_matcher/index.html) · [scispaCy linker](https://github.com/allenai/scispacy) · [scispaCy candidate generator](https://github.com/allenai/scispacy/blob/main/scispacy/candidate_generation.py)

#### Settings by study

The same sources, one row per study or tool. "Chosen" says how the value was picked, where the source says.

| Source | Text | Measure and threshold | Chosen, and what it found |
|---|---|---|---|
| [QuickUMLS](https://github.com/Georgetown-IR-Lab/QuickUMLS) and [medspaCy's QuickUMLS](https://github.com/medspacy/QuickUMLS) | — | Jaccard 0.70, window 5 | Default |
| [Soldaini and Goharian 2016](https://ir.cs.georgetown.edu/downloads/quickumls.pdf#page=3) | i2b2 and THYME clinical notes; drug reviews | Jaccard, 0.60–1.00 | Sweep. Best F1 at 0.70 on i2b2 (0.63, not significantly better) and THYME (0.72); at 0.90 on drug reviews (0.48). Precision rises and recall falls with the threshold. i2b2 time per document falls from 680 ms at 0.70 to 143 ms at 1.00 |
| [Clinical annotation evaluation (U16-1002)](https://aclanthology.org/U16-1002.pdf#page=6) | Clinical records | 0.70 | Default |
| [Dietary-supplement study](https://pmc.ncbi.nlm.nih.gov/articles/PMC7566420/) | PubMed abstracts | 0.70 | Default |
| [Drug-indication study (Sarkar, 2026)](https://pmc.ncbi.nlm.nih.gov/articles/PMC13274338/) | FDA label indications | Jaccard 0.70 | Lowest precision of nine methods |
| [Silverman et al. 2021](https://arxiv.org/abs/2108.02255) | Clinical notes (i2b2/VA, MiPACQ, Fairview) | Jaccard 0.80 | Chosen from experience, to limit false positives |
| [Clinical-trial analysis (JAMIA Open 2021)](https://pmc.ncbi.nlm.nih.gov/articles/PMC8083215/pdf/#page=3) | ClinicalTrials.gov risk factors | Jaccard above 0.80 | Called the default, which it isn't |
| [AutoMeTS](https://aclanthology.org/2020.coling-main.122.pdf#page=2) | Wikipedia sentences | above 0.85 | Sentence selection, not extraction |
| [Adverse-drug-reaction study (D19-1239)](https://aclanthology.org/D19-1239.pdf#page=6) | — | 0.90 | Adopted |
| [Zaghir et al. (MIMIC-III)](https://pmc.ncbi.nlm.nih.gov/articles/PMC8982755/) | MIMIC-III notes | 0.70 against 0.90 | 0.90 better for downstream diagnosis prediction |
| [MMUGL](https://github.com/ratschlab/mmugl#medical-concept-extraction) | MIMIC-III notes | Jaccard 0.90, window 6 | Stated setting |
| [MedMentions write-up](https://medium.com/data-science/doing-almost-as-much-with-much-less-a-case-study-in-biomedical-named-entity-recognition-efa4abe18ed) | MedMentions abstracts | Jaccard 0.99 | Grid search; practitioner blog, not peer-reviewed |
| [SimString (Coling 2010)](https://aclanthology.org/C10-1096.pdf) | Name lists, Web1T unigrams | Cosine 0.7 | Experimental setting |
| [SimSem (BioNLP 2011)](https://aclanthology.org/W11-0218.pdf) | Biomedical lexicons | Cosine 1.0 down to 0.7 | 0.7 cut-off against noise |
| [SimString biomedical NER (RANLP 2021)](https://aclanthology.org/2021.ranlp-1.117.pdf#page=6) | Biomedical NER | Cosine 0.80 | Preliminary experiments |
| [Kate](https://pmc.ncbi.nlm.nih.gov/articles/PMC11740540/) | Clinical spans to UMLS | Cosine 0.70 | Tuned baseline |
| [medkit](https://medkit.readthedocs.io/en/0.14.0/reference/api/medkit/text/ner/simstring_matcher/index.html) | — | Jaccard 0.9 | Default |
| [scispaCy](https://github.com/allenai/scispacy/blob/main/scispacy/candidate_generation.py) | — | TF-IDF cosine 0.7 (0.95 without a definition) | Default; not comparable with SimString scores |

Left out: a medspaCy example at 0.75 that appeared only on an aggregator site and couldn't be confirmed.

For the default decision, 0.90 is the lead candidate from the literature, with 0.80 and 0.85 as middle settings to check in Part A. The MIMIC-III result measured diagnosis prediction, so Part A's review addresses a different question about which extractions a higher cutoff removes. When comparing engines at 0.90, account for the known SimString rounding difference on candidates exactly at the cutoff. [Threshold-boundary investigation](M7a-A-exact-threshold.md) · [X2 compatibility results](../../tools/threshold-speed/results/x2/summary.md#compat-series)

## Part B

### Changes

- **One source of truth.** The core defines `DEFAULT_THRESHOLD = 0.9` (exported from the crate root). `MatchOptions::default()` and `SourceOptions::default()` use it. The CLI's `--threshold` takes it as its default (`default_value_t`), and the TOML config takes an omitted `threshold` from `SourceOptions::default()`. The config example in `config.rs` now shows 0.9.
- **Python.** `Matcher.match` and `Source` repeat the value in their signatures and stubs (`threshold=0.9`), because PyO3 signatures need a literal. The spaCy component passes only the keys a source sets, so an omitted `threshold` reaches `Source`'s default. The extension exports a private `_DEFAULT_THRESHOLD` (from the core constant) for the agreement test, listed in the stub's `__all__`.
- **Tests that fail if an interface disagrees with the core:**
  - Rust (`core_matcher.rs`): both option sets.
  - CLI (`cli.rs`): the `--help` default.
  - Python (`test_matcher.py`): both signatures against `_DEFAULT_THRESHOLD`, plus a behavior test in which "spindles" against "spindle" (0.833) is kept at 0.7 and dropped by default.
  - spaCy (`test_spacy_component.py`): a source without `threshold` drops the same match.
- **D12 item 6** in [decisions.md](../decisions.md#d12-intentional-deviations-from-quickumls), and the D12 introduction now counts it.
- **Docs:**
  - [README](../../README.md#default-threshold): a "Default threshold" section with the examples, as the maintainer asked.
  - A new user guide, [Choosing a threshold](../guides/choosing-a-threshold.md): the evidence, the studies that chose 0.9 on purpose, and how to set the threshold in each interface.
  - [Migration guide](../guides/migrating-from-medspacy-quickumls.md): the difference in its opening, in "Replaces 1:1" and in "Results that differ". Its QuickUMLS-reproduction example says 0.7 is QuickUMLS's default.
  - Core doc comments now name the constant.

### Comparison audit

- **Matching behavior tests.** Every reference-document test in `core_matcher.rs` already sets its threshold. Of the 109 uses of default options in the Rust tests, none changed result at 0.9; all Rust tests pass unchanged.
- **One Python test relied on 0.7.** `test_ents_mode_takes_first_entry_and_skips_overlaps` checks which source wins "Oakridge", which scores 0.714 against the case-sensitive "oakridge". It now passes 0.7 explicitly, with a comment.
- **Tools.** Every harness that compares with QuickUMLS or reproduces a committed result already passes its threshold, except `tools/retrieval-eval/python_threads.py`, which matched at the default. It now passes 0.7 (a `THRESHOLD` constant), the value its committed result used. The others:
  - `tools/accuracy/run.py`, `tools/mimic/run.py` and `tools/threshold-speed`: per-run thresholds.
  - `tools/compare/agreement_umls.py` and `time_spacy.py`: 0.7 in their settings.
  - `tools/retrieval-eval/quickumls_timing.py` and `spacy_modes.py`: an option grid.
  - The Rust `retrieval-eval`: explicit `options(measure, threshold)`.
  - `tools/compare` M3 grid: explicit thresholds through the `match_tokens` example.
  - `tools/geonames`: explicit thresholds.
- **Index files** store no threshold (matching options aren't part of the format), so nothing else changes.

### Checks

All nine AGENTS.md commands pass (cargo fmt, clippy, cargo test, uv sync, ruff format, ruff check, pyright, pytest with 135 passed and 1 skipped, stubtest). Tool tests: mimic 46, accuracy 27, threshold-speed 22, geonames 34, medmentions 9, tokenizer-eval 21, compare 2.

## Part C

The maintainer chose to run Part C without stopping at C2 (Decisions, item 4). The plan and estimates below were written before the runs started.

### C1. Inventory

| Class | Results | Action |
|---|---|---|
| 1, sweeps | retrieval-eval `benchmark-100000.md` and `benchmark-10000000.md` (measure and threshold grids), M3 `report.md` and `spacy-component.md` (an option grid), M7 accuracy (0.7–1.0), X2 (0.70–1.00), M10a's Jaccard grid in `umls-2026AB.md` (0.7–1.0) | No re-run |
| 2, explicit thresholds | X1 and the README's MIMIC rows (0.9), M9 and the README's GeoNames rows (1.0 and 0.8), the README's MedMentions rows (1.0) | No change |
| 3, measured at 0.7 because it was the default | See the plan below | Re-run at 0.9 |
| 4, hardest case for engineering choices | M8b profiling (`umls-2026AB-profiling.md`), the CPMerge tuning follow-up, M8c | Not re-run (maintainer, Decisions item 2) |

### C2. Plan

Each run below repeats its original command with `--threshold 0.9` (or the `m8-0.9` and `m10b` option grids) and nothing else changed. QuickUMLS gets 0.9 too wherever it runs. Outputs go to `target/m10b/c` (git-ignored) until they're written up. All runs go one after another on the same machine. The runs share one script that kills a run at its limit and logs start, end and elapsed time.

| # | Original | Tool and settings | Estimate | Limit |
|---|---|---|---:|---:|
| 1–2 | M8 `parallel.md`: threads and processes, synthetic 1M | `retrieval-eval threads` and `processes` | 5 min | 15 min each |
| 3 | M8 `large.md`: synthetic 10M | `retrieval-eval large` | 3 min | 15 min |
| 4 | M8 `python-threads.md` | `python_threads.py <index> 0.9` | 1 min | 15 min |
| 5–6 | M10a open and memory, and threads, on UMLS | `retrieval-eval large` and `threads` | 8 min | 30 min each |
| 7–10 | M8 `quickumls.md`: synthetic 100k and 1M | `quickumls_timing.py --grid m8-0.9`, 50 abstracts and 4 long documents | 10 min | 30–40 min each |
| 11–18 | M6 `spacy-timing.md`: P7, P9, `n_process=2` memory and P6, synthetic 10k and 100k | `time_spacy.py --threshold 0.9` | 25 min | 30 min each |
| 19–21 | M10a agreement on 1,000 abstracts (QuickUMLS took 591 s at 0.7) | `agreement_umls.py --threshold 0.9`, same `--budget 3600` | 10 min | 70, 30 and 10 min |
| 22–25 | M10a spaCy P7, P6, P9 and batch sizes on MedMentions (6, 8, 3 and 47 min at 0.7) | `time_spacy.py --text medmentions --threshold 0.9` | 60 min | 30, 40, 20 and 90 min |
| 26–27 | M10a Cosine, Dice and Overlap at 0.7 (about 2 h for QuickUMLS and 70 min for Mantis Extractor with all seven option sets) | `quickumls_timing.py --grid m10b`, same 500 titles, 500 abstracts, 20 long documents and `--budget 600` per cell | 2 h | 150 and 100 min |

Total estimate: about 4 hours; the whole script also has an 8-hour limit. I'll alert the maintainer if a step passes 1.5× its estimate.

**Before the runs:**
- A release wheel built from the working tree (Part B, uncommitted, on `44074be`) is installed with `pip --no-deps --force-reinstall` in `mantis-compare` and `mantis-compare-p6`; both report `_DEFAULT_THRESHOLD` 0.9. The CLI and `retrieval-eval` are release builds from the same tree.
- Each tool was probed at 0.9 on 3–5 documents.

**Tool changes for Part C**, all defaulting to the committed results' 0.7:
- `--threshold` on `time_spacy.py` (passed on to its worker processes), `agreement_umls.py` and the Rust `retrieval-eval` (`threads`, `processes`, `large` and their child processes; headers now show the threshold).
- An optional threshold argument on `python_threads.py`.
- Option grids `m8-0.9` and `m10b` in `quickumls_timing.py`.
- **A new agreement label, `threshold` (D12 item 4).** The agreement probe at 0.9 found 10 unexplained differences in 3 abstracts. In every one, the only candidates that differed were Mantis Extractor entries at exactly 0.9, which QuickUMLS's SimString drops. `agreement_umls.py` now labels a difference `threshold` when that is all that differs around the span. The saved runs record their threshold, and the compare step refuses runs with different thresholds. Test: `test_compare.py`.

### C3. Results

All runs at Jaccard 0.9 finished within their limits. The whole series took 2 h 10 min against the 4-hour estimate (from 14:54 to 17:01, plus 3 minutes to repeat steps 9–10). The QuickUMLS grid took 61 minutes and the Mantis Extractor grid 44; every other step took under 5 minutes. New results files, each next to the 0.7 original it repeats:

| Original (0.7) | At 0.9 |
|---|---|
| `tools/compare/results/umls-2026AB-agreement.md` | [umls-2026AB-agreement-j0.9.md](../../tools/compare/results/umls-2026AB-agreement-j0.9.md) |
| `tools/compare/results/umls-2026AB-spacy.md` | [umls-2026AB-spacy-j0.9.md](../../tools/compare/results/umls-2026AB-spacy-j0.9.md) |
| `tools/compare/results/spacy-timing.md` | [spacy-timing-j0.9.md](../../tools/compare/results/spacy-timing-j0.9.md) |
| `tools/retrieval-eval/results/umls-2026AB.md` (open, memory, other measures, threads) | [umls-2026AB-j0.9.md](../../tools/retrieval-eval/results/umls-2026AB-j0.9.md) |
| `tools/retrieval-eval/results/parallel.md`, `large.md`, `python-threads.md`, `quickumls.md` | [synthetic-j0.9.md](../../tools/retrieval-eval/results/synthetic-j0.9.md) |

**Speed against QuickUMLS**, both engines in the same run. The code has changed since the 0.7 runs, so only these ratios, not one engine's times, compare across thresholds:

| Measurement | At 0.7 | At 0.9 |
|---|---:|---:|
| spaCy component against medspaCy's, P7, UMLS (MedMentions) | 2.95× | 5.06× |
| spaCy component against medspaCy's, P6, UMLS | 2.73× | 4.77× |
| Whole pipeline, P7 and P6, UMLS | 2.56× and 2.40× | 2.15× and 2.02× |
| spaCy component, M6 synthetic 10k and 100k terms (P7 and P6) | 4.8–5.4× | 6.2–6.7× |
| Matcher, Cosine (titles, abstracts, long) | 2.7–3.2× | 2.9–3.2× |
| Matcher, Dice | 3.3–3.7× | 11.6–13.0× |
| Matcher, Overlap (within the 600 s limit per cell) | 3.0–4.9× | 3.6–5.1× |
| Matcher, M8 synthetic 100k and 1M terms (abstracts and long documents) | 3.8–4.6× | 4.9–5.9× |

- **The component's lead grows, the pipeline's shrinks.** At 0.9 the matcher is no longer most of the pipeline: this component is 27–28% of a document's time on UMLS, medspaCy's 64–67%. The rest of the pipeline is the same for both, so the whole pipeline gains less.
- **Dice is the outlier:** QuickUMLS takes four times as long for Dice as for Cosine at 0.9, while Mantis Extractor takes the same time for both. Not investigated.
- **Overlap at 0.9 is still too slow for full UMLS** on either engine: 1.2 s per title and 20 s per abstract for Mantis Extractor, about five and three times as fast as QuickUMLS. This bore on M10a Question 2 (warning against Overlap on full UMLS); the maintainer decided on 2026-12-14 that no warning is needed.

**Agreement (R8.9).** No unexplained differences at 0.9, as at 0.7. The rounding in D12 item 4 accounts for 995 differences with best match and 1,197 without: Mantis Extractor keeps 377 spans and extra concepts at 820 shared spans that QuickUMLS's SimString drops, and QuickUMLS finds nothing Mantis Extractor misses. With best match, 44 spans found by QuickUMLS alone lost to one of those extra candidates in Mantis Extractor's selection. Re-labelling the saved 0.7 runs gives M10a's totals exactly.

**Single-engine numbers** (no 0.7 comparison, because the code changed too): on UMLS, a trusted open matched 52 abstracts per second on one thread (Rust API) and 869 per second on 24 threads (15.9×); 50 abstracts left 302 MiB of the index resident. On the synthetic 1M-term index, 228 abstracts per second on one thread, 9.7× on 24 threads and 13.1× in 24 processes; Python threads reach 10.9×.

### Deviations

- **The wheel was built from the uncommitted Part B tree**, not from a Part B commit (C3 asks for one). The maintainer asked for Part C to start without stopping. Its base is `44074be`, and Part B's code hasn't changed since.
- **Repeated steps.**
  - Step 4 failed at once on the first attempt (the run script called a shell function through `timeout`), and every later Python step would have failed too. I stopped the script after step 5 and restarted it from step 4. Steps 1–3 and 5 had already produced their results; step 5 ran again.
  - Steps 9–10 (synthetic 1M terms) first ran at 0.7: with `--rrf`, `quickumls_timing.py` ignored `--grid` and used its built-in options. I fixed that (it now refuses a grid with more than one option set and prints the options) and repeated both steps after the series. The first outputs were replaced.
- **The 100k-term QuickUMLS comparison used the indexes M8 built** (`--quickumls-index`, `--mantis-index`) instead of building from RRF. Same indexes and options.
- **`python_threads.py` ran in `mantis-compare` with the release wheel**, not with `uv run` as in M8, so that every Python run used the same release build.
- **The machine ran faster on this day.** Steps that don't depend on the threshold took about 25% less time per document than in M10a (P7's rest of pipeline 27 ms against 36 ms; PyRuSH 33 ms against 44 ms on UMLS, 115 ms against 151–160 ms on synthetic notes). Another reason to compare ratios only.
- **QuickUMLS's Overlap long-document cell overran its limit:** it ended about 20 minutes after it started and counted no document, as at 0.7.
- **The agreement label `threshold` is new** (described under C2). Once the full run was in, its first version left 47 differences unexplained. Each was a candidate at exactly 0.9 on SimString's retrieval score whose reported similarity, rescored on trigram sets, wasn't 0.9 (for example 1.0 when the term only repeats a trigram). One more needed the span's text without its determiner, as QuickUMLS and Mantis Extractor build it (reference §5a). The label now repeats SimString's own test: multiset trigrams without marks, its rounded overlap bound, and the span with and without common determiners. The saved runs hold no POS tags, so the determiners are a fixed list; a span it misses would stay unexplained. Tests: `test_compare.py`.
- **UMLS folder:** `MANTIS_EXTRACTOR_UMLS_DIR` isn't set on this machine. The runs used the M10a indexes. `check_no_umls.py` was given the UMLS folder directly.

### Checks

- `check_no_umls.py` on the five new results files and the two READMEs: no hits. On the guide: the Part B hit ("adverse drug reaction", naming a study's subject), reported in Part B.
- All nine AGENTS.md commands pass after the Part C tool changes (pytest: 135 passed, 1 skipped).
- Tool tests: `tools/compare/test_compare.py` 4 passed (comparison environment). The Rust `retrieval-eval` builds and is clippy-clean; it has no tests of its own.
