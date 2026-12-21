# X3: speed against the Jaccard threshold, build lookup

Task: [docs/tasks/X3-prefix-signature.md](../../../../../docs/tasks/X3-prefix-signature.md). Notes: [docs/notes/X3-prefix-signature.md](../../../../../docs/notes/X3-prefix-signature.md). Every number here is an aggregate over the documents of a cell; `manifest.json` holds them all, with the setup.

Speedup = total QuickUMLS time / total Mantis Extractor time over the same documents, one pinned core. Interval: 95% bootstrap over documents (2,000 resamples, pairs kept together, seed 20261212).

![Speedup against threshold](speedup.svg)

![Time per document against threshold](times.svg)

![Speedup by document length](length.svg)

## Speedup per threshold

### A: MedMentions abstracts (400 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 299.3, 294.6 | 90.29, 88.95 | 3.32× | 3.28–3.35× | 3.33× | 45,211, 44,219 |
| 0.75 | 192.2, 189.8 | 54.80, 53.00 | 3.51× | 3.48–3.54× | 3.51× | 44,348, 43,599 |
| 0.80 | 117.9, 117.3 | 30.66, 29.88 | 3.84× | 3.80–3.89× | 3.85× | 43,060, 42,601 |
| 0.85 | 68.5, 67.4 | 15.83, 15.36 | 4.33× | 4.23–4.41× | 4.37× | 41,495, 41,235 |
| 0.90 | 45.1, 42.6 | 8.05, 7.85 | 5.60× | 5.34–6.00× | 5.41× | 40,517, 40,485 |
| 0.95 | 27.0, 26.7 | 3.77, 3.61 | 7.17× | 6.77–7.48× | 7.42× | 40,385, 40,354 |
| 1.00 | 22.2, 21.8 | 2.51, 2.36 | 8.84× | 8.09–9.34× | 9.17× | 40,379, 40,355 |

### B: MIMIC-IV radiology reports (750 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 237.2, 145.4 | 61.18, 38.74 | 3.88× | 3.84–3.92× | 3.79× | 71,930, 70,290 |
| 0.75 | 158.3, 93.6 | 38.42, 24.36 | 4.12× | 4.06–4.18× | 3.97× | 70,790, 69,613 |
| 0.80 | 105.7, 63.4 | 22.55, 14.23 | 4.69× | 4.60–4.79× | 4.44× | 67,208, 66,491 |
| 0.85 | 65.2, 36.6 | 11.97, 7.66 | 5.45× | 5.28–5.65× | 4.97× | 65,728, 65,466 |
| 0.90 | 44.5, 24.0 | 6.01, 3.88 | 7.40× | 7.09–7.77× | 6.38× | 65,151, 65,061 |
| 0.95 | 34.7, 17.7 | 2.94, 1.90 | 11.81× | 11.16–12.66× | 9.51× | 64,941, 64,931 |
| 1.00 | 33.3, 16.7 | 2.12, 1.38 | 15.69× | 14.68–16.88× | 12.25× | 64,927, 64,932 |

### C: MIMIC-IV discharge summaries (250 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 1902.3, 1687.4 | 254.21, 230.47 | 7.48× | 7.27–7.72× | 7.01× | 194,317, 188,262 |
| 0.75 | 1439.0, 1265.1 | 162.51, 150.90 | 8.85× | 8.63–9.09× | 8.35× | 191,404, 186,984 |
| 0.80 | 1156.5, 1004.6 | 98.48, 90.98 | 11.74× | 11.38–12.15× | 10.84× | 185,264, 182,827 |
| 0.85 | 952.8, 828.2 | 56.66, 52.75 | 16.82× | 16.23–17.42× | 15.35× | 180,374, 179,468 |
| 0.90 | 853.4, 719.0 | 32.79, 30.63 | 26.02× | 25.01–27.11× | 23.71× | 178,824, 178,740 |
| 0.95 | 778.1, 654.8 | 19.72, 18.50 | 39.47× | 37.52–41.37× | 35.46× | 178,328, 178,358 |
| 1.00 | 810.9, 671.9 | 15.53, 14.61 | 52.23× | 49.36–55.02× | 47.96× | 178,302, 178,363 |

## Trend

Least-squares slope of log(speedup) on the threshold over the 7 thresholds, with a 95% bootstrap interval (documents resampled, the slope refitted). The factor per 0.05 is exp(0.05 * slope).

| Cell | Slope | 95% interval | Factor per 0.05 | S(0.75)/S(0.7) | S(0.8)/S(0.75) | S(0.85)/S(0.8) | S(0.9)/S(0.85) | S(0.95)/S(0.9) | S(1)/S(0.95) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A: MedMentions abstracts | 3.39 | 3.13 to 3.58 | 1.185 | 1.058 | 1.096 | 1.125 | 1.296 | 1.279 | 1.233 |
| B: MIMIC-IV radiology reports | 4.83 | 4.62 to 5.04 | 1.273 | 1.063 | 1.138 | 1.163 | 1.358 | 1.596 | 1.328 |
| C: MIMIC-IV discharge summaries | 6.87 | 6.71 to 7.01 | 1.410 | 1.183 | 1.326 | 1.432 | 1.548 | 1.516 | 1.323 |

## Length

Speedup by length bucket in spaCy tokens (en_core_web_sm tokens in cell A, medspaCy's tokenizer in B and C), all three cells pooled. Buckets under 10 documents are left out.

| Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---:|---:|---:|---:|
| under 250 | 665 | 3.54× | 4.50× | 10.33× |
| 250-1k | 478 | 3.63× | 5.03× | 13.22× |
| 1k-2.5k | 136 | 6.16× | 12.46× | 37.72× |
| 2.5k-5k | 117 | 7.99× | 18.66× | 58.80× |

By cell:

| Cell | Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---|---:|---:|---:|---:|
| A | under 250 | 165 | 3.29× | 4.12× | 8.65× |
| A | 250-1k | 235 | 3.33× | 4.42× | 8.93× |
| B | under 250 | 500 | 3.73× | 4.77× | 11.26× |
| B | 250-1k | 238 | 3.88× | 5.45× | 16.26× |
| B | 1k-2.5k | 11 | 4.34× | 7.73× | 27.92× |
| C | 1k-2.5k | 125 | 6.42× | 13.02× | 38.46× |
| C | 2.5k-5k | 116 | 8.04× | 18.77× | 58.90× |

Left out (under 10 documents): pooled, 5k and over at 0.70 (4 documents); cell B, 2.5k-5k at 0.70 (1 documents); cell C, 250-1k at 0.70 (5 documents); cell C, 5k and over at 0.70 (4 documents); pooled, 5k and over at 0.85 (4 documents); cell B, 2.5k-5k at 0.85 (1 documents); cell C, 250-1k at 0.85 (5 documents); cell C, 5k and over at 0.85 (4 documents); pooled, 5k and over at 1.00 (4 documents); cell B, 2.5k-5k at 1.00 (1 documents); cell C, 250-1k at 1.00 (5 documents); cell C, 5k and over at 1.00 (4 documents)

## Repeats and same work

| Cell | Threshold | QuickUMLS change | Mantis Extractor change | Speedup, first → repeat |
|---|---:|---:|---:|---:|
| A | 0.70 | -1.03% | -0.62% | 3.32× → 3.30× |
| A | 0.85 | +1.44% | +2.66% | 4.33× → 4.27× |
| A | 1.00 | +2.23% | -0.58% | 8.84× → 9.09× |
| B | 0.70 | -3.40% | -0.41% | 3.88× → 3.76× |
| B | 0.85 | -0.88% | -3.96% | 5.45× → 5.63× |
| B | 1.00 | -2.66% | -2.39% | 15.69× → 15.65× |
| C | 0.70 | -4.79% | +0.63% | 7.48× → 7.08× |
| C | 0.85 | -0.62% | +4.30% | 16.82× → 16.02× |
| C | 1.00 | -0.30% | -2.06% | 52.23× → 53.16× |

Largest mention-count gap between the engines in any cell and threshold: 3.12% (limit 1%).

**Over their limits** (written with `--force`; not yet accepted):

- cell A at 0.7: mentions 45211 (QuickUMLS) and 44219 (Mantis Extractor) differ by 2.19%
- cell A at 0.75: mentions 44348 (QuickUMLS) and 43599 (Mantis Extractor) differ by 1.69%
- cell A at 0.8: mentions 43060 (QuickUMLS) and 42601 (Mantis Extractor) differ by 1.07%
- cell B at 0.7: mentions 71930 (QuickUMLS) and 70290 (Mantis Extractor) differ by 2.28%
- cell B at 0.75: mentions 70790 (QuickUMLS) and 69613 (Mantis Extractor) differ by 1.66%
- cell B at 0.8: mentions 67208 (QuickUMLS) and 66491 (Mantis Extractor) differ by 1.07%
- cell C at 0.7: mentions 194317 (QuickUMLS) and 188262 (Mantis Extractor) differ by 3.12%
- cell C at 0.75: mentions 191404 (QuickUMLS) and 186984 (Mantis Extractor) differ by 2.31%
- cell C at 0.8: mentions 185264 (QuickUMLS) and 182827 (Mantis Extractor) differ by 1.32%
- repeat of cell A, mantis at 0.85: total time differs by +2.66%
- repeat of cell A, quickumls at 1: total time differs by +2.23%
- repeat of cell B, quickumls at 0.7: total time differs by -3.40%
- repeat of cell B, mantis at 0.85: total time differs by -3.96%
- repeat of cell B, quickumls at 1: total time differs by -2.66%
- repeat of cell B, mantis at 1: total time differs by -2.39%
- repeat of cell C, quickumls at 0.7: total time differs by -4.79%
- repeat of cell C, mantis at 0.85: total time differs by +4.30%
- repeat of cell C, mantis at 1: total time differs by -2.06%

## Setup

- **machine:** `{"cores": 16, "cpu": "12th Gen Intel(R) Core(TM) i9-12900K", "logical_cpus": 24, "os": "Microsoft Windows 11 Pro (build 26300)", "processor": "Intel64 Family 6 Model 151 Stepping 2, GenuineIntel", "ram_gib": 127.8}`
- **commit:** `"87d6cc20caa601bc7e659062836622452975abe2"`
- **environments:** `{"mantis-compare": {"en_core_web_sm": "3.8.0", "medspacy": null, "medspacy_quickumls": "3.2", "nltk": "3.10.4", "pysimstring": "1.3.0", "python": "3.11.9", "spacy": "3.8.7"}, "mantis-compare-p6": {"en_core_web_sm": null, "medspacy": "1.3.1", "medspacy_quickumls": "3.2", "nltk": "3.10.4", "pysimstring": "1.3.0", "python": "3.12.16", "spacy": "3.8.18"}}`

## Citations

Cells B and C use MIMIC-IV-Note, under the PhysioNet data use agreement:

- Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. https://doi.org/10.13026/1n74-ne17
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. https://doi.org/10.1038/s44360-026-00096-z

Cell A uses MedMentions (Mohan and Li, 2019, CC0). The vocabulary is the UMLS Metathesaurus, release 2026AB, used under the UMLS license from the U.S. National Library of Medicine.
