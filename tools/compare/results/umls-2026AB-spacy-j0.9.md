# spaCy pipelines on UMLS 2026AB at Jaccard 0.9 (M10b)

The M10a runs in [umls-2026AB-spacy.md](umls-2026AB-spacy.md), repeated at Jaccard **0.9**, the default since M10b. Nothing else changed.

Repeated with the prefix filter: [spacy-m11.md](spacy-m11.md).

Produced by [time_spacy.py](../time_spacy.py) `--threshold 0.9` on 2026-12-13, Mantis Extractor built from the M10b Part B change on top of `44074be` (release wheel). Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro; one thread. Aggregate numbers only.

**Vocabulary, text and settings.** As in M10a: UMLS 2026AB, every English row of MRCONSO, every semantic type, lowercase on; the first 500 MedMentions documents after 20 untimed warm-up documents (2,000 for the batch sizes); window 5, minimum length 3, score overlap criteria, best match, syntax rules, every category, ents mode, QuickUMLS's stopwords. Both components ran at Jaccard 0.9.

**Compare ratios with M10a, not times.** The code has changed since M10a (`ac615f9`): retrieval was tuned after M8b. Also, the steps that don't depend on the threshold took about 25% less time per document here than in M10a (P7's rest of pipeline 27 ms against 36 ms; PyRuSH 33 ms against 44 ms), so the machine ran faster on this day.

## P7: `en_core_web_sm` (spaCy 3.8.7, `mantis-compare` environment)

| Threshold | Rest of pipeline | medspaCy component | This component | Component speedup | medspaCy share p | This component's share | Pipeline speedup |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0.7 (M10a) | 36 ms | 417 ms | 141 ms | 2.95× | 92% | 80% | 2.56× |
| **0.9** | 27 ms | 54.6 ms | 10.8 ms | **5.06×** | 67% | 28% | **2.15×** |

Entities at 0.9: 54,033 with medspaCy's component, 54,014 with this one (59,691 and 59,671 at 0.7).

## P6: blank pipeline with PyRuSH and context (Python 3.12, spaCy 3.8.18, `mantis-compare-p6` environment)

| Threshold | PyRuSH | Context | medspaCy component | This component | Component speedup | medspaCy share p | This component's share | Pipeline speedup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.7 (M10a) | 44 ms | 3.4 ms | 540 ms | 197 ms | 2.73× | 92% | 81% | 2.40× |
| **0.9** | 33 ms | 2.6 ms | 63.7 ms | 13.3 ms | **4.77×** | 64% | 27% | **2.02×** |

Entities at 0.9: 51,171 and 51,148 (57,148 and 57,122 at 0.7).

At 0.9 the matcher stops dominating either pipeline: this component is about a quarter of the time per document, so the pipeline speedup falls although the component speedup rises.

## P9: this component's own time per document

`spacy.blank("en")` with only this component; 500 documents. Median, with p10–p90 in brackets, in ms.

| Threshold | Mode | Tokens | Spans written | Read | Match | Write | Read + write |
|---|---|---:|---:|---:|---:|---:|---:|
| 0.7 (M10a) | ents | 274 | 116 | 0.18 | 181.7 (102–283) | 0.55 (0.30–1.11) | 0.73 |
| 0.7 (M10a) | group | 274 | 432 | 0.18 | 178.7 (101–272) | 1.08 (0.59–2.34) | 1.26 |
| **0.9** | ents | 274 | 104 | 0.14 | 11.8 (6.9–17.3) | 0.39 (0.20–0.57) | 0.53 |
| **0.9** | group | 274 | 228 | 0.14 | 11.9 (6.8–17.2) | 0.50 (0.27–0.73) | 0.64 |

## Where medspaCy's component spends its time

The component speedup (about 5×) is higher than the matcher-only speedup at Jaccard 0.9 (2.9–4.3×, [umls-2026AB-j0.9.md](../../retrieval-eval/results/umls-2026AB-j0.9.md#jaccard-09-on-the-current-code)). Profiled on 2026-12-13 to find where the difference goes. Same pipelines, index, settings and 500 documents (after 20 warm-up documents) as above. Each document went through the pipeline up to medspaCy's component, untimed; then the component was timed in two passes:
1. The component itself.
2. A copy of its `__call__` (ents mode) with a timer around each part.

The two passes gave the same entities in every document. A third pass ran cProfile on 100 documents. Produced by [profile_medspacy.py](../profile_medspacy.py) (`--base sm` and `--base rush-context`). Medians aren't available; these are means per document, in ms.

| Part | P7 (`en_core_web_sm`) | P6 (PyRuSH) |
|---|---:|---:|
| Component, uninstrumented | 53.4 | 61.6 |
| Component, instrumented | 56.2 | 63.2 |
| `quickumls._match` | 39.2 (70%) | 49.5 (78%) |
| `doc.ents = list(doc.ents) + [span]`, once per entity added | 15.6 (28%) | 12.4 (20%) |
| `char_span`, adding the CUI to the vocabulary, overlap check, span extensions and `UmlsMatch` | 1.3 | 1.1 |
| Match groups from `_match` | 100.7 | 102.3 |
| Candidates handed to the loop | 224.0 | 226.9 |
| Entities added | 91.4 | 102.3 |

- **About 30% of medspaCy's component is spent outside `_match`, almost all of it in rewriting `doc.ents`.** It reassigns `doc.ents` once for every entity it adds. Each time, spaCy reads every entity back from the tokens and writes them all again. In P7, cProfile counts about 250 `Doc.__getitem__` calls for each read or write of `doc.ents` (the median document has 274 tokens). This suggests the cost grows with tokens × entities, and so faster than the document on longer texts. That wasn't measured.
- **This component writes all its entities in one assignment** (P9: 0.39 ms in ents mode). That accounts for most of the gap. The matcher-only speedup on abstracts (3.4×) times the ratio of medspaCy's whole component to its `_match` (1.36 uninstrumented, 1.43 instrumented) gives 4.6–4.9×, against the measured 5.06×. The two runs used different documents (abstracts there, whole MedMentions documents here), so this is approximate.
- **Only the first candidate of each group becomes an entity.** With best match on, medspaCy loops over every candidate concept in a group, about 2.2 per group. Every candidate after the first has the same span, so the overlap check skips it.
- **In P7, medspaCy's component also avoids `en_core_web_sm`'s own entities.** The pipeline's NER runs first. The component keeps those entities and skips QuickUMLS spans that overlap them: about 9 groups per document here. So the `doc.ents` it rewrites is longer in P7 (69 entities on average at each assignment) than in P6 (56), where it starts empty.

## The 32-note cap: `nlp.pipe` batch sizes

`spacy.blank("en")` with only this component; 2,000 documents, one process per row, at 0.9. Columns as in M10a.

| Mode | Batch size | Spans | Seconds | Peak working set MiB | Peak private MiB | Peak private before MiB |
|---|---:|---:|---:|---:|---:|---:|
| ents | 1 | 207,821 | 26.8 | 1,011 | 984 | 984 |
| ents | 32 | 207,821 | 26.8 | 958 | 984 | 984 |
| ents | 128 | 207,821 | 26.9 | 960 | 984 | 984 |
| ents | 1,000 | 207,821 | 27.5 | 959 | 984 | 984 |
| group | 1 | 471,181 | 31.8 | 1,011 | 984 | 984 |
| group | 32 | 471,181 | 36.6 | 962 | 985 | 985 |
| group | 128 | 471,181 | 36.3 | 962 | 984 | 984 |
| group | 1,000 | 471,181 | 36.4 | 964 | 984 | 984 |

As at 0.7, the batch size doesn't change peak memory: matching adds nothing measurable above what opening the index and reading the corpus already reached. The 2,000 documents took 27–37 s, against 296–401 s at 0.7.
