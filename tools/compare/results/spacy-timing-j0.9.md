# spaCy component timing at Jaccard 0.9 (M10b)

The M6 runs in [spacy-timing.md](spacy-timing.md), repeated at Jaccard **0.9**, the default since M10b. Nothing else changed: the same synthetic vocabularies (10,000 and 100,000 terms, made-up `C9` IDs), the same 200 synthetic notes after 20 warm-up notes, the same indexes under `target/time-m6`, and the same settings (window 5, minimum length 3, score overlap criteria, best match, syntax rules, every category, ents mode, QuickUMLS's stopwords). Both components ran at 0.9.

Produced by [time_spacy.py](../time_spacy.py) `--threshold 0.9` on 2026-12-13, Mantis Extractor built from the M10b Part B change on top of `44074be` (release wheel). Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro. Aggregate numbers only.

**Compare ratios with M6, not times.** The code has changed since M6 (`7368432`), including the retrieval tuning after M8b. PyRuSH, which doesn't depend on the threshold, took 115 ms per note here against 151–160 ms in M6.

## P7: `en_core_web_sm` (spaCy 3.8.7, `mantis-compare` environment)

| Terms | Threshold | Rest of pipeline | medspaCy component | This component | Component speedup | medspaCy share p | Pipeline speedup |
|---:|---|---:|---:|---:|---:|---:|---:|
| 10,000 | 0.7 (M6) | 52 ms | 284 ms | 59 ms | 4.8× | 84% | 3.1× |
| 10,000 | **0.9** | 49–51 ms | 158 ms | 24 ms | **6.5×** | 76% | **2.9×** |
| 100,000 | 0.7 (M6) | 53 ms | 863 ms | 175 ms | 4.9× | 94% | 4.0× |
| 100,000 | **0.9** | 51 ms | 369 ms | 60 ms | **6.2×** | 88% | **3.8×** |

Times are per note. Entities at 0.9: 43,287 (medspaCy) and 43,335 (this component) at 10,000 terms; 45,837 and 45,927 at 100,000. This component finds slightly more, as D12 item 4 predicts: QuickUMLS's SimString drops candidates exactly at 0.9.

## P6: blank pipeline with PyRuSH and context (Python 3.12, spaCy 3.8.18, `mantis-compare-p6` environment)

| Terms | Threshold | PyRuSH | Context | medspaCy component | This component | Component speedup | medspaCy share p | Pipeline speedup |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 10,000 | 0.7 (M6) | 159 ms | 6.2 ms | 413 ms | 78 ms | 5.3× | 71% | 2.4× |
| 10,000 | **0.9** | 115 ms | 4.5 ms | 155 ms | 24 ms | **6.4×** | 56% | **1.9×** |
| 100,000 | 0.7 (M6) | 151–160 ms | 6.1 ms | 1,223 ms | 226 ms | 5.4× | 88% | 3.5× |
| 100,000 | **0.9** | 114–115 ms | 4.4 ms | 346 ms | 52 ms | **6.7×** | 74% | **2.7×** |

## P9: this component's own time per note, at 0.9

Median (10th–90th percentile) per note. Columns as in M6.

| Terms | Mode | Spans written | Read | Match (Rust) | Write | Read + write |
|---:|---|---:|---:|---:|---:|---:|
| 10,000 | ents | 214 | 0.27 ms (0.25–0.31) | 22 ms (21–24) | 0.80 ms (0.63–1.0) | 1.1 ms |
| 10,000 | group | 3,105 | 0.28 ms (0.26–0.36) | 22 ms (21–25) | 6.3 ms (5.1–24) | 6.6 ms |
| 100,000 | ents | 231 | 0.30 ms (0.28–0.38) | 52 ms (46–74) | 0.92 ms (0.50–1.2) | 1.2 ms |
| 100,000 | group | 17,773 | 0.31 ms (0.29–0.37) | 51 ms (45–77) | 51 ms (31–66) | 51 ms |

At 0.7 (M6) matching took 55 ms and 179 ms per note. Writing still costs 2–3 µs per span.

## `n_process=2` memory, at 0.9

`nlp.pipe(texts, n_process=2, batch_size=16)` with `spacy.blank("en")` and this component, 200 notes. Peak working set of each worker, with the private memory it committed in brackets.

| Terms | Worker 1 | Worker 2 |
|---:|---:|---:|
| 10,000 | 132 MiB (846 MiB) | 134 MiB (845 MiB) |
| 100,000 | 267 MiB (959 MiB) | 275 MiB (968 MiB) |

At 0.7 (M6) the workers peaked at 151–154 MiB and 356–370 MiB.
