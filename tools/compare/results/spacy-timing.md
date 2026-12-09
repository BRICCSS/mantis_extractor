# spaCy component timing (M6)

Produced by [time_spacy.py](../time_spacy.py) on 2026-12-09, on uncommitted M6 work on top of `7368432`. Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro; release wheel; one thread except where stated. Only aggregate numbers are recorded.

**Data.** Synthetic vocabularies from `retrieval-eval rrf` at 10,000 and 100,000 terms (made-up `C9` IDs and `T9` categories). Both engines build lowercase indexes from the same RRF files: QuickUMLS's are 12.6 MiB (10,000 terms) and 86.8 MiB (100,000); Speed Metal Oxide's are 5.0 MiB and 34 MiB. Texts are 200 synthetic notes from `retrieval-eval texts` (460 words, median 545 spaCy tokens). About one word in five starts a vocabulary term, so these notes are far denser in matches than clinical text: a note has about 230 match groups and, at 100,000 terms, 28,000 concept entries. Component shares below are therefore higher than real notes would give.

**Settings, both components.** Jaccard 0.7, window 5, minimum length 3, score overlap criteria, best match, syntax rules, every category, ents mode, QuickUMLS's stopwords (NLTK English plus `time`; spaCy's `is_stop` off for this component). Each component runs in its own process. 20 untimed warm-up notes, then 200 timed notes; each pipeline step is timed separately.

## P7: `en_core_web_sm` (spaCy 3.8.7, `smo-compare` environment)

| Terms | Rest of pipeline | medspaCy component | This component | Component speedup | medspaCy share p | Pipeline speedup |
|---:|---:|---:|---:|---:|---:|---:|
| 10,000 | 52 ms | 284 ms | 59 ms | 4.8× | 84% | 3.1× |
| 100,000 | 53 ms | 863 ms | 175 ms | 4.9× | 94% | 4.0× |

Times are per note. "Rest of pipeline" is the tokenizer plus `en_core_web_sm`'s six components.

## P6: blank pipeline with PyRuSH and context (spaCy 3.7.5, clone of `smo-compare` with medspaCy 1.3.1)

| Terms | PyRuSH | Context | medspaCy component | This component | Component speedup | medspaCy share p | Pipeline speedup |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10,000 | 132 ms | 4.6 ms | 294 ms | 58 ms | 5.0× | 68% | 2.2× |
| 100,000 | 132 ms | 4.7 ms | 878 ms | 176 ms | 5.0× | 86% | 3.2× |

medspaCy 1.3.1 needs PyRuSH 1.0.13, which requires spaCy below 3.8 on Python 3.11, so it can't join the pinned `smo-compare` environment. P6 ran in a clone of it where installing medspaCy moved spaCy to 3.7.5. Both components ran on that same spaCy.

## P9: this component's own time per note

Median (10th–90th percentile) per note, from the component's private methods. "Read" is `to_array` plus the bindings reading and decoding the array; "Write" creates the spans and stores their match data.

| Terms | Mode | Spans written | Read | Match (Rust) | Write | Read + write |
|---:|---|---:|---:|---:|---:|---:|
| 10,000 | ents | 229 | 0.28 ms (0.27–0.36) | 55 ms (50–62) | 0.90 ms (0.42–1.1) | 1.2 ms |
| 10,000 | group | 4,705 | 0.30 ms (0.28–0.37) | 56 ms (51–64) | 9.9 ms (8.0–35) | 10 ms |
| 100,000 | ents | 244 | 0.32 ms (0.29–0.39) | 179 ms (148–205) | 1.0 ms (0.47–1.4) | 1.4 ms |
| 100,000 | group | 27,983 | 0.33 ms (0.30–0.40) | 183 ms (147–207) | 85 ms (52–103) | 85 ms |

Writing costs 2–4 µs per span in both modes. Group mode writes one span per concept, so on these dense notes it writes 20 to 100 times as many spans as ents mode. Matching through the token array takes the same time as `Extractor.match` on the note's text (55 ms each, measured separately).

## `n_process=2` memory

`nlp.pipe(texts, n_process=2, batch_size=16)` with `spacy.blank("en")` and this component, 200 notes. Peak working set of each worker; each worker also commits about 860 MiB (10,000 terms) to 1,050 MiB (100,000 terms) of private memory, of which an idle spaCy worker accounts for about 800 MiB.

| Terms | Worker 1 | Worker 2 |
|---:|---:|---:|
| 10,000 | 151 MiB | 154 MiB |
| 100,000 | 356 MiB | 370 MiB |

medspaCy's component can't run with `n_process` here: it holds a SWIG SimString object that can't be pickled, and spaCy's spawned workers never start.
