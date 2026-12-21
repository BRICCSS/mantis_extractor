# X3: speed against the Jaccard threshold, build filter

Task: [docs/tasks/X3-prefix-signature.md](../../../../../docs/tasks/X3-prefix-signature.md). Notes: [docs/notes/X3-prefix-signature.md](../../../../../docs/notes/X3-prefix-signature.md). Every number here is an aggregate over the documents of a cell; `manifest.json` holds them all, with the setup.

Speedup = total QuickUMLS time / total Mantis Extractor time over the same documents, one pinned core. Interval: 95% bootstrap over documents (2,000 resamples, pairs kept together, seed 20261212).

![Speedup against threshold](speedup.svg)

![Time per document against threshold](times.svg)

![Speedup by document length](length.svg)

## Speedup per threshold

### A: MedMentions abstracts (400 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 299.3, 294.6 | 7.42, 6.88 | 40.34× | 38.04–42.52× | 43.18× | 45,211, 44,219 |
| 0.75 | 192.2, 189.8 | 4.98, 4.70 | 38.60× | 36.59–40.26× | 40.08× | 44,348, 43,599 |
| 0.80 | 117.9, 117.3 | 3.61, 3.32 | 32.62× | 29.68–34.96× | 34.65× | 43,060, 42,601 |
| 0.85 | 68.5, 67.4 | 2.55, 2.34 | 26.81× | 24.28–28.82× | 28.99× | 41,495, 41,235 |
| 0.90 | 45.1, 42.6 | 1.90, 1.74 | 23.68× | 21.22–26.13× | 24.37× | 40,517, 40,485 |
| 0.95 | 27.0, 26.7 | 1.51, 1.35 | 17.93× | 15.79–19.45× | 19.31× | 40,385, 40,354 |
| 1.00 | 22.2, 21.8 | 1.50, 1.31 | 14.82× | 12.45–16.46× | 16.54× | 40,379, 40,355 |

### B: MIMIC-IV radiology reports (750 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 237.2, 145.4 | 5.16, 3.25 | 45.97× | 45.05–46.78× | 44.21× | 71,930, 70,290 |
| 0.75 | 158.3, 93.6 | 3.55, 2.32 | 44.59× | 43.35–45.70× | 41.61× | 70,790, 69,613 |
| 0.80 | 105.7, 63.4 | 2.64, 1.72 | 39.97× | 38.59–41.30× | 36.88× | 67,208, 66,491 |
| 0.85 | 65.2, 36.6 | 2.05, 1.36 | 31.78× | 30.18–33.43× | 27.94× | 65,728, 65,466 |
| 0.90 | 44.5, 24.0 | 1.61, 1.05 | 27.69× | 26.00–29.36× | 22.88× | 65,151, 65,061 |
| 0.95 | 34.7, 17.7 | 1.40, 0.90 | 24.80× | 23.20–26.72× | 19.18× | 64,941, 64,931 |
| 1.00 | 33.3, 16.7 | 1.28, 0.83 | 26.00× | 24.06–28.14× | 19.58× | 64,927, 64,932 |

### C: MIMIC-IV discharge summaries (250 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 1902.3, 1687.4 | 31.66, 30.48 | 60.08× | 57.80–62.29× | 56.18× | 194,317, 188,262 |
| 0.75 | 1439.0, 1265.1 | 23.71, 22.95 | 60.68× | 58.45–62.95× | 56.40× | 191,404, 186,984 |
| 0.80 | 1156.5, 1004.6 | 17.17, 16.31 | 67.36× | 64.61–70.18× | 61.60× | 185,264, 182,827 |
| 0.85 | 952.8, 828.2 | 14.12, 13.06 | 67.48× | 64.39–70.42× | 62.26× | 180,374, 179,468 |
| 0.90 | 853.4, 719.0 | 11.77, 10.96 | 72.52× | 69.04–76.26× | 66.58× | 178,824, 178,740 |
| 0.95 | 778.1, 654.8 | 10.70, 9.87 | 72.69× | 68.70–76.55× | 65.71× | 178,328, 178,358 |
| 1.00 | 810.9, 671.9 | 10.61, 9.77 | 76.46× | 72.13–80.46× | 69.24× | 178,302, 178,363 |

## Trend

Least-squares slope of log(speedup) on the threshold over the 7 thresholds, with a 95% bootstrap interval (documents resampled, the slope refitted). The factor per 0.05 is exp(0.05 * slope).

| Cell | Slope | 95% interval | Factor per 0.05 | S(0.75)/S(0.7) | S(0.8)/S(0.75) | S(0.85)/S(0.8) | S(0.9)/S(0.85) | S(0.95)/S(0.9) | S(1)/S(0.95) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A: MedMentions abstracts | -3.47 | -4.06 to -3.04 | 0.841 | 0.957 | 0.845 | 0.822 | 0.883 | 0.757 | 0.827 |
| B: MIMIC-IV radiology reports | -2.32 | -2.58 to -2.07 | 0.890 | 0.970 | 0.896 | 0.795 | 0.871 | 0.896 | 1.048 |
| C: MIMIC-IV discharge summaries | 0.83 | 0.63 to 1.00 | 1.042 | 1.010 | 1.110 | 1.002 | 1.075 | 1.002 | 1.052 |

## Length

Speedup by length bucket in spaCy tokens (en_core_web_sm tokens in cell A, medspaCy's tokenizer in B and C), all three cells pooled. Buckets under 10 documents are left out.

| Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---:|---:|---:|---:|
| under 250 | 665 | 40.27× | 25.72× | 17.22× |
| 250-1k | 478 | 44.55× | 30.54× | 21.95× |
| 1k-2.5k | 136 | 50.60× | 51.11× | 56.36× |
| 2.5k-5k | 117 | 64.98× | 75.52× | 85.58× |

By cell:

| Cell | Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---|---:|---:|---:|---:|
| A | under 250 | 165 | 37.21× | 24.94× | 14.96× |
| A | 250-1k | 235 | 42.02× | 27.75× | 14.77× |
| B | under 250 | 500 | 42.73× | 26.22× | 18.38× |
| B | 250-1k | 238 | 46.86× | 32.57× | 27.07× |
| B | 1k-2.5k | 11 | 53.30× | 47.35× | 47.61× |
| C | 1k-2.5k | 125 | 50.36× | 51.39× | 56.94× |
| C | 2.5k-5k | 116 | 65.19× | 75.54× | 85.61× |

Left out (under 10 documents): pooled, 5k and over at 0.70 (4 documents); cell B, 2.5k-5k at 0.70 (1 documents); cell C, 250-1k at 0.70 (5 documents); cell C, 5k and over at 0.70 (4 documents); pooled, 5k and over at 0.85 (4 documents); cell B, 2.5k-5k at 0.85 (1 documents); cell C, 250-1k at 0.85 (5 documents); cell C, 5k and over at 0.85 (4 documents); pooled, 5k and over at 1.00 (4 documents); cell B, 2.5k-5k at 1.00 (1 documents); cell C, 250-1k at 1.00 (5 documents); cell C, 5k and over at 1.00 (4 documents)

## Repeats and same work

| Cell | Threshold | QuickUMLS change | Mantis Extractor change | Speedup, first → repeat |
|---|---:|---:|---:|---:|
| A | 0.70 | -1.03% | -0.31% | 40.34× → 40.05× |
| A | 0.85 | +1.44% | -0.17% | 26.81× → 27.24× |
| A | 1.00 | +2.23% | -4.24% | 14.82× → 15.83× |
| B | 0.70 | -3.40% | +1.33% | 45.97× → 43.83× |
| B | 0.85 | -0.88% | -3.69% | 31.78× → 32.71× |
| B | 1.00 | -2.66% | +3.64% | 26.00× → 24.42× |
| C | 0.70 | -4.79% | -1.64% | 60.08× → 58.16× |
| C | 0.85 | -0.62% | +0.59% | 67.48× → 66.67× |
| C | 1.00 | -0.30% | -3.86% | 76.46× → 79.29× |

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
- repeat of cell A, quickumls at 1: total time differs by +2.23%
- repeat of cell A, mantis at 1: total time differs by -4.24%
- repeat of cell B, quickumls at 0.7: total time differs by -3.40%
- repeat of cell B, mantis at 0.85: total time differs by -3.69%
- repeat of cell B, quickumls at 1: total time differs by -2.66%
- repeat of cell B, mantis at 1: total time differs by +3.64%
- repeat of cell C, quickumls at 0.7: total time differs by -4.79%
- repeat of cell C, mantis at 1: total time differs by -3.86%

## Setup

- **machine:** `{"cores": 16, "cpu": "12th Gen Intel(R) Core(TM) i9-12900K", "logical_cpus": 24, "os": "Microsoft Windows 11 Pro (build 26300)", "processor": "Intel64 Family 6 Model 151 Stepping 2, GenuineIntel", "ram_gib": 127.8}`
- **commit:** `"87d6cc20caa601bc7e659062836622452975abe2"`
- **environments:** `{"mantis-compare": {"en_core_web_sm": "3.8.0", "medspacy": null, "medspacy_quickumls": "3.2", "nltk": "3.10.4", "pysimstring": "1.3.0", "python": "3.11.9", "spacy": "3.8.7"}, "mantis-compare-p6": {"en_core_web_sm": null, "medspacy": "1.3.1", "medspacy_quickumls": "3.2", "nltk": "3.10.4", "pysimstring": "1.3.0", "python": "3.12.16", "spacy": "3.8.18"}}`

## Citations

Cells B and C use MIMIC-IV-Note, under the PhysioNet data use agreement:

- Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. https://doi.org/10.13026/1n74-ne17
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. https://doi.org/10.1038/s44360-026-00096-z

Cell A uses MedMentions (Mohan and Li, 2019, CC0). The vocabulary is the UMLS Metathesaurus, release 2026AB, used under the UMLS license from the U.S. National Library of Medicine.
