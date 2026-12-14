# spaCy pipelines on UMLS 2026AB at Jaccard 0.9 (M10b)

The M10a runs in [umls-2026AB-spacy.md](umls-2026AB-spacy.md), repeated at Jaccard **0.9**, the default since M10b. Nothing else changed.

Produced by [time_spacy.py](../time_spacy.py) `--threshold 0.9` on 2026-12-13, Speed Metal Oxide built from the M10b Part B change on top of `44074be` (release wheel). Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro; one thread. Aggregate numbers only.

**Vocabulary, text and settings.** As in M10a: UMLS 2026AB, every English row of MRCONSO, every semantic type, lowercase on; the first 500 MedMentions documents after 20 untimed warm-up documents (2,000 for the batch sizes); window 5, minimum length 3, score overlap criteria, best match, syntax rules, every category, ents mode, QuickUMLS's stopwords. Both components ran at Jaccard 0.9.

**Compare ratios with M10a, not times.** The code has changed since M10a (`ac615f9`): retrieval was tuned after M8b. Also, the steps that don't depend on the threshold took about 25% less time per document here than in M10a (P7's rest of pipeline 27 ms against 36 ms; PyRuSH 33 ms against 44 ms), so the machine ran faster on this day.

## P7: `en_core_web_sm` (spaCy 3.8.7, `smo-compare` environment)

| Threshold | Rest of pipeline | medspaCy component | This component | Component speedup | medspaCy share p | This component's share | Pipeline speedup |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0.7 (M10a) | 36 ms | 417 ms | 141 ms | 2.95× | 92% | 80% | 2.56× |
| **0.9** | 27 ms | 54.6 ms | 10.8 ms | **5.06×** | 67% | 28% | **2.15×** |

Entities at 0.9: 54,033 with medspaCy's component, 54,014 with this one (59,691 and 59,671 at 0.7).

## P6: blank pipeline with PyRuSH and context (Python 3.12, spaCy 3.8.18, `smo-compare-p6` environment)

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
