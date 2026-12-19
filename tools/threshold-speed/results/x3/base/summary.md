# X3: speed against the Jaccard threshold, build base

Task: [docs/tasks/X3-prefix-signature.md](../../../../../docs/tasks/X3-prefix-signature.md). Notes: [docs/notes/X3-prefix-signature.md](../../../../../docs/notes/X3-prefix-signature.md). Every number here is an aggregate over the documents of a cell; `manifest.json` holds them all, with the setup.

Speedup = total QuickUMLS time / total Speed Metal Oxide time over the same documents, one pinned core. Interval: 95% bootstrap over documents (2,000 resamples, pairs kept together, seed 20261212).

![Speedup against threshold](speedup.svg)

![Time per document against threshold](times.svg)

![Speedup by document length](length.svg)

## Speedup per threshold

### A: MedMentions abstracts (400 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Speed Metal Oxide ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, SMO) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 316.2, 310.4 | 92.93, 91.06 | 3.40× | 3.37–3.44× | 3.39× | 45,211, 44,219 |
| 0.75 | 192.2, 189.8 | 56.80, 55.26 | 3.38× | 3.36–3.41× | 3.38× | 44,348, 43,599 |
| 0.80 | 117.9, 117.3 | 34.10, 32.81 | 3.46× | 3.42–3.49× | 3.47× | 43,060, 42,601 |
| 0.85 | 68.5, 67.4 | 18.04, 17.57 | 3.80× | 3.73–3.85× | 3.82× | 41,495, 41,235 |
| 0.90 | 45.1, 42.6 | 9.69, 9.54 | 4.65× | 4.45–4.97× | 4.43× | 40,517, 40,485 |
| 0.95 | 27.0, 26.7 | 5.57, 5.52 | 4.86× | 4.66–5.01× | 4.91× | 40,385, 40,354 |
| 1.00 | 25.1, 24.2 | 4.23, 4.06 | 5.93× | 5.58–6.21× | 5.85× | 40,379, 40,355 |

### B: MIMIC-IV radiology reports (750 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Speed Metal Oxide ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, SMO) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 237.2, 145.4 | 61.99, 39.39 | 3.83× | 3.78–3.87× | 3.73× | 71,930, 70,290 |
| 0.75 | 158.3, 93.6 | 40.00, 25.13 | 3.96× | 3.90–4.02× | 3.81× | 70,790, 69,613 |
| 0.80 | 105.7, 63.4 | 23.60, 15.04 | 4.48× | 4.39–4.58× | 4.22× | 67,208, 66,491 |
| 0.85 | 80.2, 44.7 | 13.15, 8.39 | 6.10× | 5.91–6.32× | 5.38× | 65,728, 65,466 |
| 0.90 | 44.5, 24.0 | 7.39, 4.65 | 6.02× | 5.76–6.33× | 5.16× | 65,151, 65,061 |
| 0.95 | 34.7, 17.7 | 4.36, 2.79 | 7.97× | 7.54–8.52× | 6.44× | 64,941, 64,931 |
| 1.00 | 33.3, 16.7 | 3.47, 2.27 | 9.60× | 9.06–10.21× | 7.54× | 64,927, 64,932 |

### C: MIMIC-IV discharge summaries (250 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Speed Metal Oxide ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, SMO) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 1902.3, 1687.4 | 270.62, 248.02 | 7.03× | 6.82–7.25× | 6.60× | 194,317, 188,262 |
| 0.75 | 1439.0, 1265.1 | 171.63, 157.47 | 8.38× | 8.17–8.61× | 7.95× | 191,404, 186,984 |
| 0.80 | 1156.5, 1004.6 | 106.16, 98.14 | 10.89× | 10.56–11.26× | 10.07× | 185,264, 182,827 |
| 0.85 | 952.8, 828.2 | 63.80, 60.85 | 14.93× | 14.41–15.45× | 13.56× | 180,374, 179,468 |
| 0.90 | 853.4, 719.0 | 40.54, 39.13 | 21.05× | 20.22–21.92× | 19.03× | 178,824, 178,740 |
| 0.95 | 778.1, 654.8 | 27.04, 25.51 | 28.78× | 27.40–30.12× | 25.39× | 178,328, 178,358 |
| 1.00 | 810.9, 671.9 | 23.66, 22.09 | 34.27× | 32.72–35.75× | 30.56× | 178,302, 178,363 |

## Trend

Least-squares slope of log(speedup) on the threshold over the 7 thresholds, with a 95% bootstrap interval (documents resampled, the slope refitted). The factor per 0.05 is exp(0.05 * slope).

| Cell | Slope | 95% interval | Factor per 0.05 | S(0.75)/S(0.7) | S(0.8)/S(0.75) | S(0.85)/S(0.8) | S(0.9)/S(0.85) | S(0.95)/S(0.9) | S(1)/S(0.95) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A: MedMentions abstracts | 1.92 | 1.74 to 2.06 | 1.101 | 0.994 | 1.022 | 1.098 | 1.226 | 1.043 | 1.221 |
| B: MIMIC-IV radiology reports | 3.18 | 3.00 to 3.37 | 1.173 | 1.034 | 1.132 | 1.362 | 0.987 | 1.324 | 1.204 |
| C: MIMIC-IV discharge summaries | 5.63 | 5.50 to 5.74 | 1.325 | 1.193 | 1.299 | 1.371 | 1.410 | 1.367 | 1.191 |

## Length

Speedup by length bucket in spaCy tokens (en_core_web_sm tokens in cell A, medspaCy's tokenizer in B and C), all three cells pooled. Buckets under 10 documents are left out.

| Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---:|---:|---:|---:|
| under 250 | 665 | 3.57× | 4.70× | 6.67× |
| 250-1k | 478 | 3.63× | 5.08× | 8.24× |
| 1k-2.5k | 136 | 5.81× | 11.28× | 24.61× |
| 2.5k-5k | 117 | 7.51× | 16.51× | 38.56× |

By cell:

| Cell | Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---|---:|---:|---:|---:|
| A | under 250 | 165 | 3.43× | 3.69× | 6.03× |
| A | 250-1k | 235 | 3.39× | 3.84× | 5.89× |
| B | under 250 | 500 | 3.68× | 5.43× | 7.04× |
| B | 250-1k | 238 | 3.83× | 6.08× | 9.90× |
| B | 1k-2.5k | 11 | 4.25× | 8.61× | 17.15× |
| C | 1k-2.5k | 125 | 6.03× | 11.59× | 25.21× |
| C | 2.5k-5k | 116 | 7.56× | 16.60× | 38.78× |

Left out (under 10 documents): pooled, 5k and over at 0.70 (4 documents); cell B, 2.5k-5k at 0.70 (1 documents); cell C, 250-1k at 0.70 (5 documents); cell C, 5k and over at 0.70 (4 documents); pooled, 5k and over at 0.85 (4 documents); cell B, 2.5k-5k at 0.85 (1 documents); cell C, 250-1k at 0.85 (5 documents); cell C, 5k and over at 0.85 (4 documents); pooled, 5k and over at 1.00 (4 documents); cell B, 2.5k-5k at 1.00 (1 documents); cell C, 250-1k at 1.00 (5 documents); cell C, 5k and over at 1.00 (4 documents)

## Repeats and same work

| Cell | Threshold | QuickUMLS change | Speed Metal Oxide change | Speedup, first → repeat |
|---|---:|---:|---:|---:|
| A | 0.70 | -5.19% | +1.70% | 3.40× → 3.17× |
| A | 0.85 | +1.44% | +7.17% | 3.80× → 3.59× |
| A | 1.00 | -8.85% | +3.19% | 5.93× → 5.24× |
| B | 0.70 | -3.40% | +5.06% | 3.83× → 3.52× |
| B | 0.85 | -18.44% | +2.42% | 6.10× → 4.86× |
| B | 1.00 | -2.66% | -2.36% | 9.60× → 9.57× |
| C | 0.70 | -4.79% | +1.73% | 7.03× → 6.58× |
| C | 0.85 | -0.62% | +0.97% | 14.93× → 14.70× |
| C | 1.00 | -0.30% | -3.01% | 34.27× → 35.23× |

Largest mention-count gap between the engines in any cell and threshold: 3.12% (limit 1%).

**Over their limits** (written with `--force`; not yet accepted):

- cell A at 0.7: mentions 45211 (QuickUMLS) and 44219 (SMO) differ by 2.19%
- cell A at 0.75: mentions 44348 (QuickUMLS) and 43599 (SMO) differ by 1.69%
- cell A at 0.8: mentions 43060 (QuickUMLS) and 42601 (SMO) differ by 1.07%
- cell B at 0.7: mentions 71930 (QuickUMLS) and 70290 (SMO) differ by 2.28%
- cell B at 0.75: mentions 70790 (QuickUMLS) and 69613 (SMO) differ by 1.66%
- cell B at 0.8: mentions 67208 (QuickUMLS) and 66491 (SMO) differ by 1.07%
- cell C at 0.7: mentions 194317 (QuickUMLS) and 188262 (SMO) differ by 3.12%
- cell C at 0.75: mentions 191404 (QuickUMLS) and 186984 (SMO) differ by 2.31%
- cell C at 0.8: mentions 185264 (QuickUMLS) and 182827 (SMO) differ by 1.32%
- repeat of cell A, quickumls at 0.7: total time differs by -5.19%
- repeat of cell A, smo at 0.85: total time differs by +7.17%
- repeat of cell A, quickumls at 1: total time differs by -8.85%
- repeat of cell A, smo at 1: total time differs by +3.19%
- repeat of cell B, quickumls at 0.7: total time differs by -3.40%
- repeat of cell B, smo at 0.7: total time differs by +5.06%
- repeat of cell B, quickumls at 0.85: total time differs by -18.44%
- repeat of cell B, smo at 0.85: total time differs by +2.42%
- repeat of cell B, quickumls at 1: total time differs by -2.66%
- repeat of cell B, smo at 1: total time differs by -2.36%
- repeat of cell C, quickumls at 0.7: total time differs by -4.79%
- repeat of cell C, smo at 1: total time differs by -3.01%

## Setup

- **machine:** `{"cores": 16, "cpu": "12th Gen Intel(R) Core(TM) i9-12900K", "logical_cpus": 24, "os": "Microsoft Windows 11 Pro (build 26300)", "processor": "Intel64 Family 6 Model 151 Stepping 2, GenuineIntel", "ram_gib": 127.8}`
- **commit:** `"87d6cc20caa601bc7e659062836622452975abe2"`
- **environments:** `{"smo-compare": {"en_core_web_sm": "3.8.0", "medspacy": null, "medspacy_quickumls": "3.2", "nltk": "3.10.4", "pysimstring": "1.3.0", "python": "3.11.9", "spacy": "3.8.7"}, "smo-compare-p6": {"en_core_web_sm": null, "medspacy": "1.3.1", "medspacy_quickumls": "3.2", "nltk": "3.10.4", "pysimstring": "1.3.0", "python": "3.12.16", "spacy": "3.8.18"}}`

## Citations

Cells B and C use MIMIC-IV-Note, under the PhysioNet data use agreement:

- Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. https://doi.org/10.13026/1n74-ne17
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. https://doi.org/10.1038/s44360-026-00096-z

Cell A uses MedMentions (Mohan and Li, 2019, CC0). The vocabulary is the UMLS Metathesaurus, release 2026AB, used under the UMLS license from the U.S. National Library of Medicine.
