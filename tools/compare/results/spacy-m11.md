# spaCy component with the prefix filter (M11)

The M10b runs in [umls-2026AB-spacy-j0.9.md](umls-2026AB-spacy-j0.9.md) and [spacy-timing-j0.9.md](spacy-timing-j0.9.md), repeated with the filter in the library on 2026-12-20. Same documents, vocabularies, settings and tool ([time_spacy.py](../time_spacy.py) `--threshold 0.9`), one thread. Task: [M11](../../../docs/tasks/M11-prefix-filter.md). Notes: [M11-prefix-filter.md](../../../docs/notes/M11-prefix-filter.md#part-d-measurements). Aggregate numbers only.

Speed Metal Oxide 0.0.3: commit `dcd29df` plus M11 Part C's changes, which were not committed yet (SHA-256 of their diff: `4fcb56ebbf2e285e…`; they add the build option and don't touch matching). Release wheel, index built with the default settings, so with the prefix filter. QuickUMLS: medspacy_quickumls 3.2. Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro.

**Compare ratios with M10b, not times:** the steps that don't depend on matching were 25–45% slower on this night.

## Component and whole pipeline

P7 is `en_core_web_sm`; P6 is a blank pipeline with PyRuSH and context. Times are per document (UMLS: 500 MedMentions documents) or per note (synthetic: 200 notes).

| Vocabulary | Pipeline | Rest of pipeline | medspaCy component | This component | Component speedup | This component's share | Pipeline speedup |
|---|---|---:|---:|---:|---:|---:|---:|
| UMLS 2026AB | P7 | 39 ms | 78.2 ms | 3.3 ms | **23.7×** | 8% | **2.80×** |
| UMLS 2026AB | P6 | 47 ms | 86.3 ms | 3.4 ms | **25.2×** | 7% | **2.67×** |
| Synthetic, 10,000 terms | P7 | 62 ms | 210.8 ms | 10.9 ms | **19.4×** | 15% | **3.86×** |
| Synthetic, 10,000 terms | P6 | 167 ms | 221.2 ms | 11.7 ms | **18.9×** | 7% | **2.18×** |
| Synthetic, 100,000 terms | P7 | 74 ms | 528.5 ms | 50.6 ms | **10.5×** | 41% | **4.87×** |
| Synthetic, 100,000 terms | P6 | 158 ms | 487.5 ms | 38.9 ms | **12.5×** | 20% | **3.33×** |

- **The whole pipeline gains much less than the component.** On UMLS this component now takes only 7–8% of the pipeline's time, so even an instant matcher would add little more. The rest is spaCy's models, PyRuSH and context.
- **M10b, for comparison:** 5.06× and 4.77× for the component on UMLS, 2.15× and 2.02× for the pipelines.
- **Entities are the same as in M10b** in every row, for both engines (UMLS: 54,033 and 54,014 in P7, 51,171 and 51,148 in P6).
- **The gain is smallest on the 100,000-term vocabulary.** A few of its terms belong to hundreds of concepts each, and building those results takes most of the time ([why](../../../docs/notes/M11-prefix-filter.md#part-a-the-weak-gain-on-one-synthetic-vocabulary)).

## This component's own time

`spacy.blank("en")` with only this component. Median per document, in ms.

| Vocabulary | Mode | Spans written | Read | Match | Write | Total |
|---|---|---:|---:|---:|---:|---:|
| UMLS | ents | 104 | 0.15 | 2.31 | 0.47 | 2.97 |
| UMLS | group | 228 | 0.15 | 2.42 | 0.71 | 3.41 |
| Synthetic, 10,000 terms | ents | 214 | 0.25 | 8.77 | 0.80 | 10.22 |
| Synthetic, 10,000 terms | group | 3,104 | 0.30 | 8.89 | 9.42 | 20.45 |
| Synthetic, 100,000 terms | ents | 231 | 0.37 | 47.92 | 1.10 | 49.96 |
| Synthetic, 100,000 terms | group | 17,773 | 0.33 | 46.73 | 76.39 | 126.57 |

In M10b, matching took 11.8 ms on UMLS (ents mode), 22 ms at 10,000 terms and 52 ms at 100,000.

## Batch sizes and memory

2,000 documents through `nlp.pipe` on UMLS took 8.5–9.6 s at batch sizes 1, 32, 128 and 1,000, in both modes, against 27–37 s in M10b. The batch size still doesn't change peak memory (991 MiB private).

With `n_process=2` on the synthetic notes, each worker peaked at 132, 133 MiB (10,000 terms) and 272, 275 MiB (100,000 terms), as in M10b.

## Agreement with QuickUMLS

[agreement_umls.py](../agreement_umls.py) on the same 1,000 documents gave the same report as M10b's, line for line ([umls-2026AB-agreement-j0.9.md](umls-2026AB-agreement-j0.9.md)).
