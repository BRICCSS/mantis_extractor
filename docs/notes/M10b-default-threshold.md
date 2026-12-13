# M10b notes

## Part A

### Summary

The hypothesis holds: at 0.7, the most frequent approximate matches in MIMIC-IV notes are mostly false positives, and a higher threshold removes them.

- **MIMIC-IV, the 30 most frequent approximate matches at 0.7** (similarity below 1.0, 22,773 mentions over 1,000 discharge summaries and 1,000 radiology reports):
  - 16 of the 30 are clear false positives on the matched strings alone (16,162 mentions). 0.8 removes 71% of those mentions, 0.85 and 0.9 remove 97%, and 1.0 removes all.
  - 8 are inflections of the right word (3,466 mentions; for example a past tense matched to the verb's concept). 0.9 drops 96% of them.
  - 6 are unclear without context.
- **MedMentions, from M7's saved runs (public text, no new runs):** exact precision of predictions at 0.7 is 2.4% for similarity [0.7, 0.8), 6.2% for [0.8, 0.9), 20.2% for [0.9, 1.0) and 22.2% for exact matches. Everything below 0.9 is mostly wrong.
- **Approximate matches are a small share:** at 0.7, 5.2% of matches in discharge summaries and 7.5% in radiology reports have similarity below 1.0. Raising the threshold changes few mentions, but most of the ones it removes are wrong.
- **Recommendation: T = 0.9.** See [Recommendation](#recommendation).

### Setup

- **Matches (A1):** [tools/mimic/matches.py](../../tools/mimic/matches.py) `collect`, in the `smo-compare-p6` environment, over the X1 probe sample (1,000 discharge summaries and 1,000 radiology reports, as copied to `target/x2/mimic/samples`). The pipeline and settings are X2's: `medspacy.load()` without PyRuSH, the target matcher or context; UMLS 2026AB (`target/m10a/smo/umls-2026AB.smo`); every semantic type; Jaccard; window 5; minimum length 3; score overlap criterion; QuickUMLS's stopwords; Speed Metal Oxide's default options. Thresholds 0.7, 0.8, 0.85, 0.9 and 1.0, one process each, one note at a time, no errors.
- **Wheel:** the X2 release wheel (`speed_metal_oxide-0.0.1-cp311-abi3-win_amd64.whl`, built from `45b2751`). No library code changed between that commit and this branch's base (`ada2c70`).
- **Time:** 6.1 min at 0.7, 2.7 at 0.8, 1.7 at 0.85, 1.2 at 0.9, 0.9 at 1.0. 13 minutes in all, within the 15–20 minute estimate.
- **Ranking (A2):** `matches.py rank` counts the 0.7 matches below similarity 1.0 by (CUI, retrieved term) and keeps the top 30. For each, it counts how many of the same spans (same note, offsets and CUI) the higher thresholds still return. Preferred names come from `MRCONSO.RRF` in the 2026AB folder named in M10a's decision 1, passed as `--umls-dir` because `SMO_UMLS_DIR` wasn't set.
- **Local files**, under `target/m10b/`, never committed: every match at each threshold (`matches-j*.json.gz`), the ranked candidates with their matched strings (`candidates.md`, `candidates.json`), the review sheet with contexts (`review.md`), and the aggregate shares (`shares.json`).
- **Who read what (decision 1, as answered on 2026-12-13):** the agent read the matched strings in `candidates.md`, never any context, and never opened `review.md`.
- **MedMentions bands:** [tools/accuracy/bands.py](../../tools/accuracy/bands.py) reads M7's saved runs `smo-all-none-j0.7` and `smo-all-st21pv-j0.7` (Speed Metal Oxide, same tokens, all index, default options). It splits each run's predictions by the top entry's similarity and scores exact matches as `score.py` does.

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

Example 3 is also the reason 1.0 isn't the only safe choice to consider. But 1.0 also drops every correct inflection, and M7's F1 at 0.9 (30.7) is within 0.3 points of 1.0 (31.0).

### MedMentions by similarity band

Exact precision of each run's predictions by the similarity of the group's top entry, over all 4,392 documents. These are M7's saved runs at 0.7 with Speed Metal Oxide's default options:

| Run | Similarity | Predictions | Share | Exact | Precision |
|---|---|---:|---:|---:|---:|
| all index, no filter | [0.7, 0.8) | 50,827 | 10.2% | 1,202 | 2.4% |
| | [0.8, 0.9) | 46,588 | 9.4% | 2,875 | 6.2% |
| | [0.9, 1.0) | 3,052 | 0.6% | 617 | 20.2% |
| | 1.0 | 396,503 | 79.8% | 88,168 | 22.2% |
| all index, st21pv | [0.7, 0.8) | 62,417 | 15.6% | 574 | 0.9% |
| | [0.8, 0.9) | 47,154 | 11.8% | 1,061 | 2.3% |
| | [0.9, 1.0) | 2,596 | 0.6% | 254 | 9.8% |
| | 1.0 | 288,107 | 72.0% | 51,514 | 17.9% |

The [0.9, 1.0) band is close to exact matches in precision without st21pv, and about half of it with st21pv, but it is under 1% of predictions either way.

### Recommendation

**T = 0.9.**
- **Accuracy:** on MIMIC, 0.85 and 0.9 remove the same 97% of the false-positive mentions among the top 30, against 71% at 0.8. On MedMentions, predictions below 0.9 have 1–6% exact precision, against 18–22% for exact matches, and M7's exact F1 is 30.7 at 0.9 against 26.7 at 0.8.
- **Speed:** X2 measured 0.9 as 2.1–7.2× faster than 0.7 for QuickUMLS and 6.6–9.6× for Speed Metal Oxide. Here, 0.9 took a fifth of 0.7's time (1.2 against 6.1 minutes).
- **Literature:** 0.9 is the value with the clearest support as a deliberately chosen stricter setting ([Literature review](#literature-review)).
- **Against 0.9:** D12 item 4. At 0.9, QuickUMLS drops many candidates exactly at the threshold, so comparisons with QuickUMLS at 0.9 show more expected differences than at 0.8 or 0.85. That affects comparisons, not users, and comparisons set the threshold explicitly anyway.
- **0.85 instead:** it removes the same false positives here and keeps a few more inflections (387 against 146 mentions). The data here don't separate 0.85 from 0.9 on accuracy; 0.9 is faster and better supported.

### Deviations

- **Decision 1 was answered the other way:** the agent read the matched strings (no context), as the maintainer chose. It made the first-pass verdicts and chose the three examples itself, for the maintainer to confirm.
- **UMLS folder:** `SMO_UMLS_DIR` wasn't set, so the 2026AB folder from M10a's decision 1 was passed as `--umls-dir`, only for preferred names.

### Questions

1. **Do you confirm the three examples,** and may the notes show their matched strings? Each is one or two common words, with no identifiers.
2. **New default T:** 0.9 recommended, 0.85 the alternative. Part B waits for your choice.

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
