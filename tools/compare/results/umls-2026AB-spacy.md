# spaCy pipelines on UMLS 2026AB (M10a)

Produced by [time_spacy.py](../time_spacy.py) on 2026-12-10, Mantis Extractor at commit `ac615f9` (release wheel). Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro; one thread. Aggregate numbers only. The M6 runs on synthetic notes are in [spacy-timing.md](spacy-timing.md).

**Vocabulary.** UMLS release **2026AB**, every English row of MRCONSO, every semantic type, lowercase on, Unicode normalization off; the M10a indexes for both engines (`--quickumls-index`, `--mantis-index`).

**Text.** The first 500 MedMentions documents (title and abstract; median 274 spaCy tokens), after 20 untimed warm-up documents; 2,000 documents for the batch sizes.

**Settings, both components.** As in M6: Jaccard 0.7, window 5, minimum length 3, score overlap criteria, best match, syntax rules, every category, ents mode, QuickUMLS's stopwords (spaCy's `is_stop` off for this component). Each pipeline runs in its own process and each step is timed separately. Times are per document.

## P7: `en_core_web_sm` (spaCy 3.8.7, `mantis-compare` environment)

| Rest of pipeline | medspaCy component | This component | Component speedup | medspaCy share p | This component's share | Pipeline speedup |
|---:|---:|---:|---:|---:|---:|---:|
| 36 ms | 417 ms | 141 ms | 2.95× | 92% | 80% | 2.56× |

"Rest of pipeline" is the tokenizer plus `en_core_web_sm`'s six components (NER included; it adds about 11 ms). Entities: 59,691 with medspaCy's component, 59,671 with this one.

## P6: blank pipeline with PyRuSH and context (Python 3.12, spaCy 3.8.18, `mantis-compare-p6` environment)

| PyRuSH | Context | medspaCy component | This component | Component speedup | medspaCy share p | This component's share | Pipeline speedup |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 44 ms | 3.4 ms | 540 ms | 197 ms | 2.73× | 92% | 81% | 2.40× |

PyRuSH took 43.6 ms with medspaCy's component and 42.9 ms with this one. Entities: 57,148 and 57,122. Without a tagger there are no part-of-speech tags, so the syntax rules reject fewer spans and both components take longer than in P7.

## P9: this component's own time per document

`spacy.blank("en")` with only this component; 500 documents. Median, with p10–p90 in brackets, in ms. "Read" is `Doc.to_array` plus the bindings' decode; "match" excludes it; "write" creates the entities or span groups.

| Mode | Tokens | Spans written | Read | Match | Write | Read + write |
|---|---:|---:|---:|---:|---:|---:|
| ents | 274 | 116 | 0.18 | 181.7 (102–283) | 0.55 (0.30–1.11) | 0.73 |
| group | 274 | 432 | 0.18 | 178.7 (101–272) | 1.08 (0.59–2.34) | 1.26 |

## The 32-note cap: `nlp.pipe` batch sizes

`spacy.blank("en")` with only this component; 2,000 documents, one process per row. `nlp.pipe(batch_size=...)`; the component still matches at most 32 documents per call inside a batch. Peak memory is this process's, read from Windows after the run; "before" is the peak reached before `nlp.pipe` started (opening the index, reading the corpus, the warm-up).

| Mode | Batch size | Spans | Seconds | Peak working set MiB | Peak private MiB | Peak private before MiB |
|---|---:|---:|---:|---:|---:|---:|
| ents | 1 | 232,115 | 305 | 1,342 | 983 | 983 |
| ents | 32 | 232,115 | 296 | 1,297 | 984 | 984 |
| ents | 128 | 232,115 | 297 | 1,296 | 984 | 984 |
| ents | 1,000 | 232,115 | 301 | 1,297 | 984 | 984 |
| group | 1 | 923,214 | 387 | 1,318 | 984 | 984 |
| group | 32 | 923,214 | 396 | 1,314 | 984 | 984 |
| group | 128 | 923,214 | 399 | 1,314 | 984 | 984 |
| group | 1,000 | 923,214 | 401 | 1,313 | 984 | 984 |
