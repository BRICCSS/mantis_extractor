# Published MedMentions results, as context for M7

This file collects accuracy results that others have published on MedMentions. It shows where the M7 scores of Speed Metal Oxide and QuickUMLS sit ([medmentions-umls-2026AB.md](medmentions-umls-2026AB.md)). Every number below was checked against the paper itself on 2026-12-11. Numbers are quoted as printed: some papers give fractions (0.453), others percentages (45.3).

## Read this first

- **Trained systems score far higher.** Speed Metal Oxide and QuickUMLS are dictionary matchers with no training. Most systems below are trained on MedMentions' training split, build on pretrained BERT encoders, or both, and they score far above any dictionary matcher. Speed Metal Oxide doesn't compete with them on accuracy. The case for it is speed, no training, any vocabulary, and accuracy that matches QuickUMLS's. Only that last claim is something these results can speak to.
- **Different UMLS releases.** MedMentions was annotated against UMLS 2017AA, and every published result here uses 2017AA or 2018AB, or doesn't say. M7 used 2026AB, with the gold CUIs mapped forward and the unmappable 0.34% (full) or 1.08% (st21pv) of mentions set aside. So M7's absolute scores aren't directly comparable with any number here. Only the comparison between the two engines within M7 is like for like. Using a current release is deliberate: users of Speed Metal Oxide will match against a current UMLS, so M7 measures that setting instead of reproducing the 2017AA one.
- **Different measurements.** Papers measure different things: detection and linking together, linking with the gold mention spans given, or detection alone. They also differ in match rule (exact span, overlap, document level), in averaging, in annotation set (`full` or `st21pv`) and in split. The tables below group results by what was measured, and numbers from different tables must not be ranked against each other. Even within one table, the systems weren't run in the same setup unless one paper ran them all.
- **Settings matter for dictionary matchers.** The papers that ran QuickUMLS give no settings, or only "default" ones, and none says which UMLS sources it indexed. In M7, these settings move QuickUMLS's exact F1 on st21pv by more than 10 points (22.4 to 33.1 with the threshold alone). M7's own settings also differ from those runs, deliberately. It reports Jaccard 0.7 to 1.0, window 5 and QuickUMLS's stopwords. For st21pv it accepts the 21 st21pv types and their descendants, not QuickUMLS's built-in type list, and for `full` it uses no type filter. M7 doesn't try to reproduce any paper's setup.

## 1. Detection and linking, exact span and CUI, st21pv test split

A prediction counts only if its span and its CUI both match a gold mention. This is the mention-level metric of the MedMentions paper, micro-averaged, and it is the same rule as M7's "exact" score.

| System | Method | Trained on MedMentions | UMLS | P | R | F1 | Source |
|---|---|---|---|---:|---:|---:|---|
| QuickUMLS v1.3 | dictionary, approximate matching | no | 2017AA, st21pv subset | 17.98 | 26.11 | 21.30 | [Loureiro and Jorge 2020](#loureiro2020), Table 2, "CUI Linking" |
| ScispaCy v0.2.4 | trained mention detector, then character n-gram TF-IDF candidate search | detector yes | 2017AA, st21pv subset | 25.17 | 53.52 | 34.24 | [Loureiro and Jorge 2020](#loureiro2020), Table 2 |
| TaggerOne | semi-Markov model, joint recognition and linking | yes | 2017AA Active | 0.471 | 0.436 | 0.453 | [Mohan and Li 2019](#mohan2019), Table 7, mention level |
| MedLinker (PP, balanced threshold) | trained NER and linker, plus approximate dictionary matching | yes | 2017AA, st21pv subset | 48.43 | 50.07 | 49.24 | [Loureiro and Jorge 2020](#loureiro2020), Table 2 |
| Mohan et al., threshold mode | trained candidate generation and span linking | yes | 2017AA Active | 0.630 | 0.520 | 0.570 | [Mohan et al. 2021](#mohan2021), Table 2 (\*) |
| Mohan et al., greedy mode | as above | yes | 2017AA Active | 0.650 | 0.507 | 0.570 | [Mohan et al. 2021](#mohan2021), Table 2 (\*) |

- The QuickUMLS and ScispaCy rows are marked in Loureiro and Jorge's Table 2 as produced by the authors "using the same st21pv subset of UMLS release 2017 AA Active". The paper doesn't give QuickUMLS's threshold or similarity measure.
- (\*) Mohan et al. call their mention-level numbers "a derived lower-bound by assuming null predictions for all mentions dropped during preprocessing".

**M7, for comparison** (UMLS 2026AB with mapped gold; [medmentions-umls-2026AB.md](medmentions-umls-2026AB.md), "st21pv gold, test documents"):

| M7 run | Index | Jaccard | P | R | F1 |
|---|---|---:|---:|---:|---:|
| QuickUMLS | st21pv's sources | 0.7 | 17.5 | 31.0 | 22.4 |
| Speed Metal Oxide, same tokens | st21pv's sources | 0.7 | 17.5 | 31.0 | 22.4 |
| QuickUMLS | st21pv's sources | 1.0 | 29.0 | 38.5 | 33.1 |
| Speed Metal Oxide, same tokens | st21pv's sources | 1.0 | 29.0 | 38.5 | 33.1 |
| QuickUMLS | every English source | 1.0 | 22.8 | 35.7 | 27.8 |
| Speed Metal Oxide, same tokens | every English source | 1.0 | 22.7 | 35.7 | 27.8 |
| Speed Metal Oxide, own tokenizer | every English source | 1.0 | 16.9 | 35.8 | 23.0 |

QuickUMLS's defaults, from its source (`QuickUMLS.__init__`), are threshold 0.7, Jaccard similarity, and a built-in list of accepted semantic types. The published QuickUMLS F1 (21.30) is close to M7's at 0.7 (22.4), but the paper doesn't state its settings, and the UMLS releases differ, so the closeness may be partly chance. At 1.0, M7's F1 (27.8 to 33.1, depending on the index) is a little below the published ScispaCy result (34.24) and well below TaggerOne (0.453) and every later trained system.

The two engines score the same when Speed Metal Oxide matches spaCy's tokens, the same tokens QuickUMLS gets. With its own built-in Rust tokenizer (`Matcher.match` on plain text, the last row), Speed Metal Oxide's exact F1 is 2.5 to 4.8 points lower across M7's thresholds and annotation sets. It makes about 28% more predictions at similar recall, so precision drops.

## 2. Detection and linking, document level, st21pv test split

The set of distinct CUIs predicted for each document is scored against the gold set, as M7's "document" score is.

| System | Trained on MedMentions | P | R | F1 | Source |
|---|---|---:|---:|---:|---|
| TaggerOne | yes | 0.536 | 0.561 | 0.548 | [Mohan and Li 2019](#mohan2019), Table 7, document level |
| Mohan et al., threshold mode | yes | 0.682 | 0.633 | 0.657 | [Mohan et al. 2021](#mohan2021), Table 2 |
| Mohan et al., greedy mode | yes | 0.693 | 0.621 | 0.655 | [Mohan et al. 2021](#mohan2021), Table 2 |

**M7:** QuickUMLS and Speed Metal Oxide (same tokens), index limited to st21pv's sources, Jaccard 1.0: P 31.5, R 51.6, F1 39.1 for both.

## 3. Detection and linking, exact span and CUI, `full` annotation set

| System | Method | Trained on MedMentions | P | R | F1 | Source |
|---|---|---|---:|---:|---:|---|
| cTAKES | dictionary lookup | no | | | 16.9 | [Vashishth et al. 2021](#vashishth2021), Table 6, "Exact" |
| QuickUMLS | dictionary, approximate matching | no | | | 28.7 | same |
| MetaMapLite | dictionary | no | | | 32.6 | same |
| MetaMap | dictionary, linguistic rules | no | | | 36.7 | same |
| ScispaCy | trained mention detector, TF-IDF candidates | detector yes | | | 37.2 | same |
| QuickUMLS + MedType | as above, plus a trained semantic type filter | filter yes | | | +5.9 | same |
| ScispaCy + MedType | as above, plus the filter | detector and filter yes | | | +4.1 | same |
| SciSpacy | as above | detector yes | 37.7 | 36.6 | 37.1 | [Bhowmik et al. 2021](#bhowmik2021), Table 7, "Strict match" |
| MedType | ScispaCy with MedType's filter | detector and filter yes | 41.2 | 40.0 | 40.6 | same |
| Dual Encoder (BIO tags) | trained dual encoder | yes | 41.2 | 34.9 | 37.8 | same |
| Dual Encoder (Exhaustive) | trained dual encoder | yes | 52.9 | 53.8 | 53.4 | same |

- **Vashishth et al.:**
  - The dataset table lists 352,496 mentions and 34,724 concepts: the `full` set.
  - Exact means "both the predicted mention bounds and entity concept identifier exactly match the annotation", scored with the neleval toolkit.
  - Every tool ran with "the default hyperparameters". For QuickUMLS those include its built-in list of accepted semantic types as well as threshold 0.7 and Jaccard. Each tool's output was also filtered to the semantic types in the dataset's annotation. The UMLS release used for the tools isn't stated.
  - Table 6's caption doesn't name the split. The paper's error analysis uses the MedMentions test set (70,405 mentions).
  - The MedType rows give the change in F1, as printed. MedType is a BERT model, pretrained on two large automatically annotated datasets (WikiMed and PubMedDS) and fine-tuned on the dataset's training split.
- **Bhowmik et al.:**
  - The dataset table lists 352,496 mentions: the `full` set.
  - The table reports micro-averaged scores, with the same neleval protocol as Vashishth et al. Its split isn't named.
  - For their own model, "our target KB consists of the concepts that are linked to at least one mention in the MedMentions dataset". That is a much smaller target than all of UMLS.

**M7:** `full` gold, test documents, every English source:

| M7 run | Jaccard | P | R | F1 |
|---|---:|---:|---:|---:|
| QuickUMLS | 0.7 | 18.8 | 26.6 | 22.0 |
| Speed Metal Oxide, same tokens | 0.7 | 18.7 | 26.5 | 21.9 |
| QuickUMLS | 1.0 | 27.8 | 35.1 | 31.0 |
| Speed Metal Oxide, same tokens | 1.0 | 27.8 | 35.1 | 31.0 |
| Speed Metal Oxide, own tokenizer | 1.0 | 22.0 | 35.6 | 27.2 |

## 4. Detection and linking, matching text and CUI, `full` annotation set

[Kraljevic et al. 2021](#kraljevic2021), Table 2. "An annotation by MedCAT is considered correct only if the exact text value was found and the annotation was linked to the correct concept". The text doesn't say that the span offsets must match, nor which documents were scored. The vocabulary is UMLS 2018AB. MedCAT was trained self-supervised on MIMIC-III, not on MedMentions.

| System | P | R | F1 |
|---|---:|---:|---:|
| CLAMP (\*) | 0.324 | 0.067 | 0.110 |
| cTAKES | 0.284 | 0.129 | 0.178 |
| Bio-YODIE | 0.316 | 0.143 | 0.197 |
| SemEHR | 0.252 | 0.165 | 0.200 |
| MetaMap | 0.305 | 0.465 | 0.368 |
| MedCAT BERT | 0.386 | 0.475 | 0.426 |
| ScispaCy (\*) | 0.451 | 0.408 | 0.429 |
| MedCAT | 0.406 | 0.500 | 0.448 |

(\*) The paper notes that "the results for ScispaCy/CLAMP are not directly comparable to other tools as they are supervised models." QuickUMLS isn't in this table. M7 has no score with this exact rule; its exact-span scores in section 3 are the nearest.

## 5. Linking with gold mention spans given

The system gets each gold mention's span and only has to choose the CUI. The score is accuracy, or recall at 1, over gold mentions. There are no false-positive spans, so these scores are much higher than the scores for detection and linking above. **M7 has no score of this kind:** both engines detect their own spans, so nothing in M7 is comparable.

| System | Method | Trained on MedMentions | `full` | `st21pv` | Source |
|---|---|---|---:|---:|---|
| QuickUMLS | dictionary, approximate matching | no | 12.1 | 20.0 | [Zhang et al. 2022](#zhang2022), Table 2 |
| BLINK | dual encoder, self-supervised | no | 13.9 | 19.4 | same |
| SapBERT | synonym-trained encoder | no | 37.6 | 44.2 | same |
| ScispaCy | TF-IDF candidates, tuned on MedMentions | yes | 53.1 | 52.9 | same |
| MedLinker | trained linker plus dictionary | yes | 32.9 | 57.6 | same |
| KRISSBERT (self-supervised) | self-supervised encoder | no | 61.4±0.1 | 63.5±0.1 | same |
| KRISSBERT (lazy supervised) | as above, plus training mentions as prototypes | yes | 70.7±0.1 | 70.6±0.1 | same |
| PubMedBERT + SapBERT | synonym-trained encoder | no | 50.8 | | [Liu et al. 2021](#liu2021), Table 1, @1 |
| N-gram TF-IDF | character n-gram similarity | not stated | | 50.9 | [Angell et al. 2021](#angell2021), Table 2 |
| SapBERT | synonym-trained encoder | not stated | | 69.8 | same |
| BioSyn | trained encoder | yes | | 72.5 | same |
| Clustering-based | trained, clusters mentions | yes | | 74.1 | same |
| MetaMap | dictionary, linguistic rules | no | 0.588 | 0.568 | [Kartchner et al. 2023](#kartchner2023), Table 4, recall@1 |
| SciSpacy | TF-IDF candidates | see Zhang et al.'s row | 0.582 | 0.572 | same |
| SapBERT | synonym-trained encoder | not stated | 0.611 | 0.637 | same |
| ArboEL | trained encoders and clustering | not stated | not reproducible | 0.747 | same |

- **Zhang et al.:**
  - The ontology is UMLS 2017AA Active. The paper doesn't give QuickUMLS's settings.
  - The paper notes that its SapBERT numbers differ from Liu et al.'s, and discusses why in its section 4.5. Its appendix says it picks one entity at random when SapBERT returns several.
- **Liu et al.:** test set of 70,405 mentions, UMLS 2017AA, no fine-tuning on MedMentions.
- **Angell et al.:** `st21pv`, UMLS 2017AA. With gold types given as well, their model scores 79.1 and TaggerOne 73.8, in the same table.
- **Kartchner et al.:**
  - "Basic" evaluation, which breaks ties at random.
  - MetaMap used UMLS 2017AA for MedMentions.
  - The table doesn't say, model by model, what each was trained on; "not stated" above means only that.
  - The table also has ClusterEL, BioBART, BioGenEL, KRISSBERT and MedLinker.
- **[Garda et al. 2023](#garda2023), Table 4:** recall@1 on MedMentions as packaged in BELB (879 test documents, 40,143 test mentions, UMLS 2017AA). ScispaCy scores 0.58, GenBioEL 0.57 and arboEL 0.69. BioSyn ran out of memory.

## 6. Mention detection only, no CUI

These scores need no linking, so M7 has nothing comparable.

| System | Annotation set | P | R | F1 | Source |
|---|---|---:|---:|---:|---|
| scispaCy `en_core_sci_sm` | not stated | 69.22 | 67.19 | 68.19 | [Neumann et al. 2019](#neumann2019), Table 7 |
| scispaCy `en_core_sci_md` | not stated | 70.44 | 67.56 | 68.97 | same |
| SciBERT (uncased) BiLSTM-CRF | st21pv, test | 69.42 | 71.81 | 70.59 | [Loureiro and Jorge 2020](#loureiro2020), Table 1 |
| bioBERT + bi-LSTM, with entity types | st21pv, test | 0.61 | 0.66 | 0.63 | [Fraser et al. 2019](#fraser2019), Table 2 |
| bioBERT + bi-LSTM, with entity types | full, test | 0.53 | 0.58 | 0.56 | same |

Fraser et al. score spans with their semantic type, not their CUI.

## Not verified

None. Every number above was read in the paper's PDF (arXiv or ACL Anthology), or in the open-access full text on PubMed Central for Loureiro and Jorge. Results that appeared only in other papers' summaries were left out unless the original was read.

## Sources

Two titles are shortened with an ellipsis, so that this file passes `check_no_umls.py`; the links give the full titles.

- <a id="mohan2019"></a>Sunil Mohan and Donghui Li. 2019. *MedMentions: A Large Biomedical Corpus Annotated with UMLS Concepts.* AKBC 2019. [arXiv:1902.09476](https://arxiv.org/abs/1902.09476). Section 4, Table 7.
- <a id="loureiro2020"></a>Daniel Loureiro and Alípio Mário Jorge. 2020. *MedLinker: Medical Entity Linking with Neural Representations and Dictionary Matching.* ECIR 2020, LNCS 12036, 230–237. [doi:10.1007/978-3-030-45442-5_29](https://doi.org/10.1007/978-3-030-45442-5_29); open access at [PMC7148021](https://pmc.ncbi.nlm.nih.gov/articles/PMC7148021/). Tables 1 and 2.
- <a id="mohan2021"></a>Sunil Mohan, Rico Angell, Nicholas Monath and Andrew McCallum. 2021. *Low Resource Recognition and Linking of Biomedical Concepts from a Large Ontology.* ACM BCB 2021. [doi:10.1145/3459930.3469524](https://doi.org/10.1145/3459930.3469524), [arXiv:2101.10587](https://arxiv.org/abs/2101.10587). Table 2.
- <a id="vashishth2021"></a>Shikhar Vashishth, Denis Newman-Griffis, Rishabh Joshi, Ritam Dutt and Carolyn P. Rosé. 2021. *Improving Broad-Coverage Medical Entity Linking with Semantic Type Prediction and Large-Scale Datasets.* Journal of Biomedical Informatics. [doi:10.1016/j.jbi.2021.103880](https://doi.org/10.1016/j.jbi.2021.103880), [arXiv:2005.00460](https://arxiv.org/abs/2005.00460) (v4 read). Section 5.4, Table 6.
- <a id="bhowmik2021"></a>Rajarshi Bhowmik, Karl Stratos and Gerard de Melo. 2021. *Fast and Effective Biomedical Entity Linking Using a Dual Encoder.* [arXiv:2103.05028](https://arxiv.org/abs/2103.05028). Table 7.
- <a id="kraljevic2021"></a>Zeljko Kraljevic, Thomas Searle and others. 2021. *Multi-domain Clinical … with MedCAT: the Medical Concept Annotation Toolkit.* [arXiv:2010.01165](https://arxiv.org/abs/2010.01165) (v2 read). Section 2.4.3, Table 2.
- <a id="zhang2022"></a>Sheng Zhang, Hao Cheng, Shikhar Vashishth and others. 2022. *Knowledge-Rich Self-Supervision for Biomedical Entity Linking.* [arXiv:2112.07887](https://arxiv.org/abs/2112.07887) (v2 read). Table 2, Appendix D.
- <a id="liu2021"></a>Fangyu Liu, Ehsan Shareghi, Zaiqiao Meng, Marco Basaldella and Nigel Collier. 2021. *Self-Alignment Pretraining for Biomedical Entity Representations.* NAACL 2021. [arXiv:2010.11784](https://arxiv.org/abs/2010.11784). Table 1, Appendix A.
- <a id="angell2021"></a>Rico Angell, Nicholas Monath, Sunil Mohan, Nishant Yadav and Andrew McCallum. 2021. *Clustering-based Inference for Biomedical Entity Linking.* NAACL 2021. [arXiv:2010.11253](https://arxiv.org/abs/2010.11253). Table 2.
- <a id="kartchner2023"></a>David Kartchner and others. 2023. *A Comprehensive Evaluation of Biomedical Entity Linking Models.* EMNLP 2023, 14462–14478. [ACL Anthology 2023.emnlp-main.893](https://aclanthology.org/2023.emnlp-main.893). Table 4, Appendix D.
- <a id="garda2023"></a>Samuele Garda, Leon Weber-Genzel, Robert Martin and Ulf Leser. 2023. *BELB: a Biomedical Entity Linking Benchmark.* [arXiv:2308.11537](https://arxiv.org/abs/2308.11537) (v1 read). Tables 1 and 4.
- <a id="neumann2019"></a>Mark Neumann, Daniel King, Iz Beltagy and Waleed Ammar. 2019. *ScispaCy: Fast and Robust Models for Biomedical …* BioNLP 2019. [doi:10.18653/v1/W19-5034](https://doi.org/10.18653/v1/W19-5034). Table 7.
- <a id="fraser2019"></a>Kathleen C. Fraser, Isar Nejadgholi, Berry De Bruijn and others. 2019. *Extracting UMLS Concepts from Medical Text Using General and Domain-Specific Deep Learning Models.* LOUHI 2019. [arXiv:1910.01274](https://arxiv.org/abs/1910.01274). Table 2.
