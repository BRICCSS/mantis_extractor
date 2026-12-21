# Choosing a threshold

Mantis Extractor matches a span to a vocabulary term when their trigram similarity reaches the threshold. The default is **Jaccard 0.9**. QuickUMLS, which Mantis Extractor follows in most other respects, defaults to 0.7.

## Why the default is 0.9

At 0.7, the most frequent approximate matches in clinical notes are mostly false positives. We ran every UMLS 2026AB concept over 1,000 MIMIC-IV discharge summaries and 1,000 radiology reports at 0.7 and looked at the 30 most frequent matches below similarity 1.0:

- **More than half were wrong.** 16 of the 30, with 16,162 mentions, were clear false positives. Some examples:
  - "There" was matched to *Therea*, a genus of insects (similarity 0.75), 4,277 times.
  - "nondistended" was matched to *Dilated*, the opposite finding (0.70).
  - "AnGap", for anion gap, was matched to a gene allele.
  - "25 mg" was matched to "325 mg".
- **0.9 removes nearly all of them.** 0.8 removed 71% of those mentions, and 0.85 and 0.9 removed 97%. One false positive survives 0.9: "Preadmission" matched to *Readmission* (0.90).
- **The cost is a few inflected forms.** 0.9 also drops some correct matches, such as a plural or past tense matched to the base word.

MedMentions shows the same pattern with gold annotations. At 0.7, exact precision is 5.8% for matches with similarity 0.7–0.8 and 11.8% for 0.8–0.9, against 27.7% for exact matches (all English sources, no type filter). Exact F1 on the test split is highest at 0.9 on every index and filter we ran, for example 27.8 against 24.7 at 0.7 with the st21pv types. With QuickUMLS's own entry order the gap is larger: 30.7 against 22.0.

Higher thresholds are also faster: from 0.7 to 0.9, time per document fell 2.5–4.0× for Mantis Extractor. At 0.9, in spaCy pipelines over MedMentions abstracts with every English UMLS concept, this package's component was 24–25 times as fast as medspaCy's QuickUMLS component, and the whole pipelines were 2.7–2.8 times as fast ([results](../../tools/compare/results/spacy-m11.md)).

Details, counts and the method: [M10b notes](../notes/M10b-default-threshold.md), [MedMentions results](../../tools/accuracy/results/medmentions-umls-2026AB.md), [threshold speed results](../../tools/threshold-speed/results/m11/summary.md).

## Studies that chose 0.9 on purpose

0.7 appears often in published work, mostly because it is QuickUMLS's default. These studies and tools chose 0.9 deliberately:

- [Soldaini and Goharian (2016)](https://ir.cs.georgetown.edu/downloads/quickumls.pdf#page=4), QuickUMLS's own paper: its best F1 on consumer drug reviews was at 0.9 (0.48, against 0.47 at 0.8 and 0.46 at 1.0). On clinical notes, 0.7 scored best, with precision rising and recall falling as the threshold rises.
- [An adverse-drug-reaction study (EMNLP 2019)](https://aclanthology.org/D19-1239.pdf#page=6) adopted 0.9.
- [Zaghir et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC8982755/) compared 0.7 and 0.9 on MIMIC-III notes, and diagnosis prediction was better at 0.9.
- [MMUGL](https://github.com/ratschlab/mmugl#medical-concept-extraction) extracts concepts from MIMIC-III with Jaccard 0.9 and a six-token window.
- [medkit's SimString matcher](https://medkit.readthedocs.io/en/0.14.0/reference/api/medkit/text/ner/simstring_matcher/index.html) defaults to Jaccard 0.9.

Others moved up from 0.7 to other values. [Silverman et al. (2021)](https://arxiv.org/abs/2108.02255) used 0.8 on clinical notes "to minimize false positives". A [MedMentions case study](https://medium.com/data-science/doing-almost-as-much-with-much-less-a-case-study-in-biomedical-named-entity-recognition-efa4abe18ed) found 0.99 best. The [full literature review](../notes/M10b-default-threshold.md#literature-review) lists every source we found, at every value.

## Thresholds the prefix filter serves

By default an index stores data for the [prefix filter](index-lifecycle.md#choose-between-speed-and-size), which makes matching several times faster. It works from these thresholds up:

| Measure | Lowest threshold |
|---|---:|
| Jaccard | 0.7 |
| Dice | about 0.824 |
| Cosine | about 0.837 |
| Overlap | never |

Below them, matching uses a slower method and gives the same results it would without the filter. Nothing needs to be set: the choice is automatic for each query.

## Changing it

The threshold is set per source. Lower it when recall on misspellings and inflected forms matters more than precision. Set 0.7 to reproduce QuickUMLS's default.

```python
matcher.match(text, threshold=0.7)  # Python, one call
Source(vocabulary, threshold=0.7)  # Python, one source of an Extractor
nlp.add_pipe(
    "mantis_extractor", config={"sources": {"umls": {"index": "umls.mantis", "threshold": 0.7}}}
)
```

```console
mantis-extractor match --index umls.mantis --threshold 0.7 --input notes/
```

```toml
[[source]]
type = "index"
path = "umls.mantis"
threshold = 0.7
```

When you compare with QuickUMLS at 0.9, expect a few extra matches from Mantis Extractor. At that threshold, QuickUMLS's retrieval rounding drops some candidates whose similarity is exactly 0.9, and Mantis Extractor keeps them ([D12 item 4](../decisions.md#d12-intentional-deviations-from-quickumls)). Over 1,000 MedMentions abstracts with every English UMLS concept, that came to 377 extra spans and 820 spans with extra concepts, out of about 133,000 match groups ([results](../../tools/compare/results/umls-2026AB-agreement-j0.9.md)).
