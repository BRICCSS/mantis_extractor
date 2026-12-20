# MIMIC-IV-Note 2.2 in a medspaCy pipeline: results (X1)

Every UMLS concept in all 2,653,149 notes of MIMIC-IV-Note 2.2 (331,794 discharge summaries and 2,321,355 radiology reports), with Speed Metal Oxide's spaCy component in `medspacy.load()` (medspaCy's tokenizer; PyRuSH, the target matcher and context turned off). Measured on 2026-12-11. Every number is in [manifest.json](manifest.json), and the QuickUMLS comparison is in [quickumls-manifest.json](quickumls-manifest.json). How to reproduce, and what is committed: [README.md](../README.md). The speeds were measured again with the prefix filter, with the same concepts found: [m11.md](m11.md).

**Setup.** Intel Core i9-12900K (8 performance and 8 efficiency cores, 24 threads), 128 GB RAM, Windows 11 Pro. Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1, Speed Metal Oxide 0.0.1 at commit `74a21f0` (release wheel). Vocabulary: UMLS 2026AB, every English row of MRCONSO and every semantic type (the M10a index). Settings: Jaccard **0.9**, window 5, minimum length 3, score overlap criteria, best match, syntax rules, lowercase, QuickUMLS's 180 stopwords, `doc.ents`. One mention is one entity; its label is the CUI.

## Headline

| | |
|---|---:|
| Notes | 2,653,149 |
| Text | 6.19 billion characters, 1.41 billion spaCy tokens |
| **Wall-clock time, launch to last result written** | **51.1 minutes** (3,067 s) |
| Workers | 24 processes |
| Throughput | 865 notes/s, 461,000 tokens/s, 1.93 MB of text/s |
| Compute | 20.4 core-hours (24 workers × wall time); workers busy 93% of it |
| Notes that raised an error | 0 |
| Concept mentions found | 431,761,665 (128,157 distinct CUIs, 125 semantic types) |
| Peak memory | 943 MiB private per worker at most; 21.3 GiB private over all workers |

Start-up took 5.1 s to the first result: each worker built the pipeline and opened the 2 GB index, memory-mapped, in 3.8–3.9 s. Finishing took 1.9 s. One-time costs not in the 51 minutes: building the index (100 s in M10a).

## Per note

Worker time per note in the full run (24 workers sharing 16 cores): medspaCy's tokenizer, the component, and collecting the results. On one pinned performance core (the probe), a note took 60 ms (discharge) and 9.7 ms (radiology).

| | Discharge | Radiology | Both |
|---|---:|---:|---:|
| Notes | 331,794 | 2,321,355 | 2,653,149 |
| spaCy tokens per note (mean) | 2,577 | 240 | 532 |
| Worker time per note (mean) | 110 ms | 15.6 ms | 27.4 ms |
| Tokens per second per worker | 23,400 | 15,400 | 19,400 |
| Component time per note, p50 / p90 / p99 | 75 / 135 / 223 ms | 8.7 / 31 / 59 ms | 10 / 58 / 143 ms |
| Whole pipeline per note, p50 / p99 / max | 91 / 261 / 874 ms | 9.5 / 63 / 1,288 ms | 11 / 170 / 1,288 ms |
| Longest note | 60,381 characters, 14,536 tokens | 35,849 characters, 33,353 tokens | |

Of the worker time, the component took 81%, the tokenizer 11%, and collecting results (reading `doc.ents`, counting and hashing) 8%. The main process spent 362 s reading the CSV files, alongside the workers.

**Cost against note length** (component time, all notes):

| spaCy tokens | Notes | Median per note | Per 1,000 tokens |
|---|---:|---:|---:|
| under 250 | 1,602,304 | 6.4 ms | 53 ms |
| 250–1,000 | 708,358 | 23.5 ms | 57 ms |
| 1,000–2,500 | 187,171 | 59.0 ms | 34 ms |
| 2,500–5,000 | 145,842 | 99.7 ms | 32 ms |
| 5,000 and over | 9,474 | 190 ms | 34 ms |

Cost stays linear in length for long notes: about 32–34 ms per 1,000 tokens for every discharge bucket. Short radiology reports cost more per token, about 53–58 ms per 1,000.

## Scaling

The scaling sample: 10,000 discharge summaries and 20,000 radiology reports (random, fixed seed), 30,000 notes and 26.5 million tokens.

| Workers | Wall time | Speedup | Efficiency | Notes/s | Tokens/s | Peak private, all workers (GiB) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 711 s | 1.00× | 100% | 42 | 42,900 | 0.9 |
| 2 | 343 s | 2.07× | 104% | 87 | 88,900 | 1.7 |
| 4 | 181 s | 3.93× | 98% | 166 | 168,600 | 3.4 |
| 8 | 103 s | 6.89× | 86% | 291 | 295,800 | 6.7 |
| 16 | 76 s | 9.30× | 58% | 392 | 399,200 | 13.3 |
| 24 | 67 s | 10.60× | 44% | 447 | 454,900 | 19.9 |

On the full corpus, the speedup over the one-core probe was 13.9× (11.8 one-core hours in 0.85 hours): in this short sample, start-up and the last batches weigh more. Up to 8 workers, each worker gets a performance core to itself. Past 8, workers share P-cores through hyperthreading or run on the slower efficiency cores, so each extra worker adds less. 24 workers were still the fastest, so the full run used 24.

**Same results at every worker count.** The output hash (every note's sorted start, end and CUI, in note order) was identical at 1, 2, 4, 8, 16 and 24 workers: `bb3d2bedaa17ea40…`. The full run's hash is `e18175f06f787504…`.

**`nlp.pipe(n_process=24)`** can't run with a `medspacy.load()` pipeline on Windows: medspaCy registers extension attributes with lambdas, which can't be passed to spawned processes. On `spacy.blank("en")` plus the component, `nlp.pipe(n_process=24, batch_size=64)` gave the same hash as the worker pool on that pipeline (`801fbe4a9f049d11…`), in 176 s against the pool's 62 s. `nlp.pipe` also starts its processes inside the timed call and sends every Doc back to the parent.

## Concepts

| | Discharge | Radiology | Both |
|---|---:|---:|---:|
| Mentions | 241,181,203 | 190,580,462 | 431,761,665 |
| Mentions per note: median (p10–p90) | 681 (394–1,109) | 57 (27–179) | 65 (28–487) |
| Mentions per note: mean / max | 727 / 4,216 | 82 / 8,093 | 163 / 8,093 |
| Distinct CUIs per note: median (p10–p90) | 413 (269–609) | 46 (25–126) | 52 (26–315) |
| Notes with no concept | 0 | 14 | 14 |
| Distinct CUIs | 118,259 | 68,583 | 128,157 |
| Distinct semantic types | 125 | 123 | 125 |
| Share of mentions from the top 10 / 100 / 1,000 CUIs | 7.7% / 27.5% / 69.7% | 9.8% / 36.9% / 80.5% | 6.5% / 26.6% / 68.9% |
| CUIs seen exactly once | 22,481 | 14,305 | 23,298 |

**The tables.** [semtypes.tsv](semtypes.tsv) has, for each semantic type and for each file and both: mentions, notes with at least one, the share of notes, and the median mentions per note, both over every note and over notes that have the type. [concepts.tsv.gz](concepts.tsv.gz) has, for each CUI: its UMLS preferred name, semantic types, and mentions and notes for each file and both.

**Minimum count, on purpose.** Both tables keep only rows with **at least 10 mentions** over both files together, a small-cell rule for counts from MIMIC. This leaves out 62,107 of 128,157 CUIs, but only 187,038 of 431.8 million mentions (0.04%), and 1 of 125 semantic types. Every number above counts every mention.

**The most frequent semantic types**, both files:

| TUI | Semantic type | Mentions | Share of notes | Median per note |
|---|---|---:|---:|---:|
| T033 | Finding | 36,383,676 | 95.2% | 5 |
| T080 | Qualitative Concept | 32,477,515 | 94.7% | 6 |
| T169 | Functional Concept | 31,907,409 | 97.6% | 6 |
| T170 | Intellectual Product | 27,369,636 | 98.3% | 5 |
| T082 | Spatial Concept | 25,007,653 | 97.0% | 6 |
| T047 | Disease or Syndrome | 24,600,971 | 90.1% | 3 |
| T079 | Temporal Concept | 22,961,095 | 81.4% | 2 |
| T078 | Idea or Concept | 21,015,419 | 86.5% | 3 |
| T023 | Body Part, Organ, or Organ Component | 20,353,375 | 91.3% | 4 |
| T121 | Pharmacologic Substance | 15,293,470 | 35.4% | 0 (2 in notes with one) |

**Read the top of the CUI table as a raw extraction, not as clinical findings.** This is every UMLS source and every semantic type, with no filtering, so the most frequent CUIs are general words: "Daily", "Mail Claim Party - Patient" (for *patient*), "Right sided", "Comparison", "seen". Some are single common words that equal a term from a coding system: *left* is "Table Cell Horizontal Align - left" and *pain* is "Administration Method - Pain" (HL7). *She* at the start of a sentence is "Autosomal Dominant Nocturnal Frontal Lobe Epilepsy", whose synonyms include the abbreviation SHE: the stopword check is case-sensitive, as in QuickUMLS (reference §5a), so *she* is a stopword and *She* isn't. A semantic-type filter (`accepted_categories`) or a source subset is how a real application would remove these. MIMIC has no gold concept annotations, so none of this measures accuracy.

## QuickUMLS comparison

medspaCy's QuickUMLS component (medspacy_quickumls 3.2, pysimstring 1.3.0) in place of Speed Metal Oxide, in the same pipeline with the same settings, on the probe sample: 1,000 discharge summaries and 1,000 radiology reports. QuickUMLS used the M10a install of the same UMLS rows (4.5 GiB).

| Workers | Speed Metal Oxide | QuickUMLS | QuickUMLS / Speed Metal Oxide |
|---:|---:|---:|---:|
| 1 (pinned to a P-core) | 72 s | 947 s | 13.1× |
| 4 | 22.3 s | 291 s | 13.1× |
| 8 | 15.0 s | 202 s | 13.4× |
| 24 | 11.2 s | 121 s | 10.8× |

| One worker | Speed Metal Oxide | QuickUMLS | Ratio |
|---|---:|---:|---:|
| Discharge summary, mean per note | 60 ms | 895 ms | 14.9× |
| Radiology report, mean per note | 9.7 ms | 44 ms | 4.6× |
| Component per discharge summary, p50 / p99 | 44 / 118 ms | 704 / 3,393 ms | 16× / 29× |
| Peak private memory per worker | 0.84 GiB | 2.95 GiB | 3.5× |
| Mentions (discharge / radiology) | 731,343 / 85,968 | 731,750 / 86,088 | |
| Distinct CUIs (discharge / radiology) | 21,764 / 6,272 | 21,895 / 6,266 | |

- **The gap is larger than on abstracts.** On MedMentions abstracts at Jaccard 0.9 (M10a), QuickUMLS's matcher was 2.6× slower; on long documents 3.3×. On discharge summaries in this pipeline it is about 15× slower, and on short radiology reports about 5×.
- **The full QuickUMLS run wasn't done.** Projected from the probe and QuickUMLS's own speedup at 24 workers (7.8×), it would take about **14 hours**, against Speed Metal Oxide's measured 51 minutes. That is over the project's 8-hour limit for a run.
- **Same work.** Both engines find nearly the same mentions: totals within 0.06% for discharge summaries and 0.14% for radiology reports. 686 of the 1,000 radiology reports have identical output. No discharge summary does: with about 730 mentions each, nearly every one differs somewhere, as expected from the known differences (D12).
- **Parallel QuickUMLS needs a copy of its database per worker.** With several worker processes sharing one install, pysimstring silently returned no candidates for most spans: 4 to 24 workers found only 10–35% of the mentions of one worker, with no error. With one copy per worker (4.5 GiB each), every worker count gave the 1-worker hash exactly. The numbers above are from those runs.
- **Cold or warm made little difference.** The first QuickUMLS probe, with its database not yet in the file cache, took 996 s, against 947 s warm.

## Citations

- Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. https://doi.org/10.13026/1n74-ne17
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. https://doi.org/10.1038/s44360-026-00096-z

UMLS Metathesaurus 2026AB, under the UMLS license from the U.S. National Library of Medicine.
