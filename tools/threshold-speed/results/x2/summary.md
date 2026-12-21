# X2: speed against the Jaccard threshold

Task: [docs/tasks/X2-threshold-speed.md](../../../../docs/tasks/X2-threshold-speed.md). Notes: [docs/notes/X2-threshold-speed.md](../../../../docs/notes/X2-threshold-speed.md). Every number here is an aggregate over the documents of a cell; `manifest.json` holds them all, with the setup.

Speedup = total QuickUMLS time / total Mantis Extractor time over the same documents, one pinned core. Interval: 95% bootstrap over documents (2,000 resamples, pairs kept together, seed 20261212).

![Speedup against threshold](speedup.svg)

![Time per document against threshold](times.svg)

![Speedup by document length](length.svg)

## Speedup per threshold

### A: MedMentions abstracts (400 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 297.0, 290.3 | 92.25, 91.16 | 3.22× | 3.19–3.24× | 3.22× | 45,211, 44,219 |
| 0.75 | 192.9, 190.2 | 56.69, 55.19 | 3.40× | 3.38–3.43× | 3.39× | 44,348, 43,599 |
| 0.80 | 118.3, 117.1 | 32.97, 31.79 | 3.59× | 3.54–3.64× | 3.60× | 43,060, 42,601 |
| 0.85 | 68.3, 67.9 | 17.79, 17.05 | 3.84× | 3.76–3.91× | 3.90× | 41,495, 41,235 |
| 0.90 | 41.0, 40.4 | 9.61, 9.46 | 4.26× | 4.18–4.33× | 4.21× | 40,517, 40,485 |
| 0.95 | 27.2, 26.7 | 5.89, 5.66 | 4.61× | 4.40–4.80× | 4.67× | 40,385, 40,354 |
| 1.00 | 22.0, 21.5 | 4.22, 4.03 | 5.22× | 4.89–5.46× | 5.25× | 40,379, 40,355 |

### B: MIMIC-IV radiology reports (750 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 227.3, 139.0 | 61.81, 39.52 | 3.68× | 3.64–3.72× | 3.60× | 71,930, 70,290 |
| 0.75 | 154.6, 93.6 | 39.48, 25.33 | 3.92× | 3.86–3.98× | 3.77× | 70,790, 69,613 |
| 0.80 | 99.0, 58.0 | 23.18, 14.64 | 4.27× | 4.19–4.37× | 4.00× | 67,208, 66,491 |
| 0.85 | 64.7, 36.9 | 13.03, 8.31 | 4.96× | 4.82–5.13× | 4.51× | 65,728, 65,466 |
| 0.90 | 44.9, 24.0 | 7.28, 4.76 | 6.16× | 5.91–6.46× | 5.29× | 65,151, 65,061 |
| 0.95 | 34.9, 17.9 | 4.22, 2.74 | 8.29× | 7.86–8.86× | 6.57× | 64,941, 64,931 |
| 1.00 | 31.0, 15.5 | 3.34, 2.20 | 9.30× | 8.73–9.94× | 7.14× | 64,927, 64,932 |

### C: MIMIC-IV discharge summaries (250 documents)

| Threshold | QuickUMLS ms/doc (mean, median) | Mantis Extractor ms/doc (mean, median) | Speedup | 95% interval | Median per-document speedup | Mentions (QuickUMLS, Mantis Extractor) |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 1786.1, 1640.0 | 263.82, 240.89 | 6.77× | 6.63–6.92× | 6.50× | 194,317, 188,262 |
| 0.75 | 1425.0, 1264.1 | 171.95, 157.54 | 8.29× | 8.07–8.51× | 7.77× | 191,404, 186,984 |
| 0.80 | 1121.9, 976.3 | 106.63, 100.21 | 10.52× | 10.21–10.86× | 9.71× | 185,264, 182,827 |
| 0.85 | 937.8, 810.5 | 63.29, 60.07 | 14.82× | 14.30–15.33× | 13.43× | 180,374, 179,468 |
| 0.90 | 838.4, 708.6 | 40.03, 38.09 | 20.95× | 20.15–21.80× | 18.69× | 178,824, 178,740 |
| 0.95 | 792.1, 667.6 | 26.47, 24.99 | 29.92× | 28.56–31.25× | 26.51× | 178,328, 178,358 |
| 1.00 | 774.0, 644.7 | 22.65, 21.05 | 34.17× | 32.53–35.76× | 30.50× | 178,302, 178,363 |

## Trend

Least-squares slope of log(speedup) on the threshold over the 7 thresholds, with a 95% bootstrap interval (documents resampled, the slope refitted). The factor per 0.05 is exp(0.05 * slope).

| Cell | Slope | 95% interval | Factor per 0.05 | S(0.75)/S(0.7) | S(0.8)/S(0.75) | S(0.85)/S(0.8) | S(0.9)/S(0.85) | S(0.95)/S(0.9) | S(1)/S(0.95) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A: MedMentions abstracts | 1.59 | 1.42 to 1.73 | 1.083 | 1.057 | 1.055 | 1.070 | 1.110 | 1.082 | 1.132 |
| B: MIMIC-IV radiology reports | 3.32 | 3.13 to 3.52 | 1.181 | 1.065 | 1.090 | 1.162 | 1.242 | 1.345 | 1.121 |
| C: MIMIC-IV discharge summaries | 5.79 | 5.68 to 5.90 | 1.336 | 1.224 | 1.270 | 1.408 | 1.413 | 1.429 | 1.142 |

## Length

Speedup by length bucket in spaCy tokens (en_core_web_sm tokens in cell A, medspaCy's tokenizer in B and C), all three cells pooled. Buckets under 10 documents are left out.

| Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---:|---:|---:|---:|
| under 250 | 665 | 3.38× | 4.06× | 6.10× |
| 250-1k | 478 | 3.48× | 4.53× | 7.73× |
| 1k-2.5k | 136 | 5.67× | 11.00× | 24.16× |
| 2.5k-5k | 117 | 7.17× | 16.37× | 38.71× |

By cell:

| Cell | Bucket | Documents | 0.70 | 0.85 | 1.00 |
|---|---|---:|---:|---:|---:|
| A | under 250 | 165 | 3.17× | 3.71× | 5.05× |
| A | 250-1k | 235 | 3.24× | 3.90× | 5.30× |
| B | under 250 | 500 | 3.54× | 4.31× | 6.73× |
| B | 250-1k | 238 | 3.68× | 5.00× | 9.54× |
| B | 1k-2.5k | 11 | 4.11× | 6.83× | 16.90× |
| C | 1k-2.5k | 125 | 5.88× | 11.50× | 24.74× |
| C | 2.5k-5k | 116 | 7.21× | 16.47× | 38.82× |

Left out (under 10 documents): pooled, 5k and over at 0.70 (4 documents); cell B, 2.5k-5k at 0.70 (1 documents); cell C, 250-1k at 0.70 (5 documents); cell C, 5k and over at 0.70 (4 documents); pooled, 5k and over at 0.85 (4 documents); cell B, 2.5k-5k at 0.85 (1 documents); cell C, 250-1k at 0.85 (5 documents); cell C, 5k and over at 0.85 (4 documents); pooled, 5k and over at 1.00 (4 documents); cell B, 2.5k-5k at 1.00 (1 documents); cell C, 250-1k at 1.00 (5 documents); cell C, 5k and over at 1.00 (4 documents)

## Repeats and same work

| Cell | Threshold | QuickUMLS change | Mantis Extractor change | Speedup, first → repeat |
|---|---:|---:|---:|---:|
| A | 0.70 | -0.01% | -0.15% | 3.22× → 3.22× |
| A | 0.85 | +0.70% | -0.03% | 3.84× → 3.87× |
| A | 1.00 | +3.06% | +1.32% | 5.22× → 5.31× |
| B | 0.70 | +0.05% | +0.37% | 3.68× → 3.67× |
| B | 0.85 | -0.61% | -0.87% | 4.96× → 4.97× |
| B | 1.00 | +3.59% | -0.90% | 9.30× → 9.72× |
| C | 0.70 | +0.19% | +0.05% | 6.77× → 6.78× |
| C | 0.85 | +0.00% | +0.05% | 14.82× → 14.81× |
| C | 1.00 | -0.02% | +0.86% | 34.17× → 33.87× |

Largest mention-count gap between the engines in any cell and threshold: 3.12% (limit 1%).

**Over their limits** (written with `--force`; accepted by the maintainer, 2026-12-13: the mention gap is decision 3's default options, and the two repeats are the shortest QuickUMLS runs):

- cell A at 0.7: mentions 45211 (QuickUMLS) and 44219 (Mantis Extractor) differ by 2.19%
- cell A at 0.75: mentions 44348 (QuickUMLS) and 43599 (Mantis Extractor) differ by 1.69%
- cell A at 0.8: mentions 43060 (QuickUMLS) and 42601 (Mantis Extractor) differ by 1.07%
- cell B at 0.7: mentions 71930 (QuickUMLS) and 70290 (Mantis Extractor) differ by 2.28%
- cell B at 0.75: mentions 70790 (QuickUMLS) and 69613 (Mantis Extractor) differ by 1.66%
- cell B at 0.8: mentions 67208 (QuickUMLS) and 66491 (Mantis Extractor) differ by 1.07%
- cell C at 0.7: mentions 194317 (QuickUMLS) and 188262 (Mantis Extractor) differ by 3.12%
- cell C at 0.75: mentions 191404 (QuickUMLS) and 186984 (Mantis Extractor) differ by 2.31%
- cell C at 0.8: mentions 185264 (QuickUMLS) and 182827 (Mantis Extractor) differ by 1.32%
- repeat of cell A, quickumls at 1: total time differs by +3.06%
- repeat of cell B, quickumls at 1: total time differs by +3.59%

## Compat series

Mantis Extractor again with `--compat` (`stop_at_invalid_middle` and `rank_by_similarity` off, QuickUMLS's span and entry-order rules), on the same documents, paired with the same QuickUMLS runs. One run per cell and threshold, no repeats.

![Speedup with --compat](speedup-compat.svg)

![Time per document with --compat](times-compat.svg)

### A: MedMentions abstracts

| Threshold | Speedup, defaults | Speedup, compat | 95% interval | Mantis Extractor time, compat / defaults | Mentions (QuickUMLS, compat) | Gap |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 3.22× | 2.88× | 2.86–2.89× | 1.119 | 45,211, 45,215 | 0.01% |
| 0.75 | 3.40× | 3.08× | 3.06–3.10× | 1.104 | 44,348, 44,352 | 0.01% |
| 0.80 | 3.59× | 3.27× | 3.23–3.30× | 1.098 | 43,060, 43,064 | 0.01% |
| 0.85 | 3.84× | 3.51× | 3.46–3.56× | 1.094 | 41,495, 41,495 | 0.00% |
| 0.90 | 4.26× | 3.84× | 3.77–3.90× | 1.111 | 40,517, 40,600 | 0.20% |
| 0.95 | 4.61× | 4.41× | 4.25–4.54× | 1.047 | 40,385, 40,385 | 0.00% |
| 1.00 | 5.22× | 4.50× | 4.28–4.68× | 1.160 | 40,379, 40,379 | 0.00% |

Slope of log(speedup): 1.58 (95% 1.43 to 1.70), a factor of 1.082 per 0.05.

### B: MIMIC-IV radiology reports

| Threshold | Speedup, defaults | Speedup, compat | 95% interval | Mantis Extractor time, compat / defaults | Mentions (QuickUMLS, compat) | Gap |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 3.68× | 3.17× | 3.14–3.21× | 1.160 | 71,930, 71,934 | 0.01% |
| 0.75 | 3.92× | 3.45× | 3.40–3.50× | 1.137 | 70,790, 70,793 | 0.00% |
| 0.80 | 4.27× | 3.77× | 3.70–3.86× | 1.133 | 67,208, 67,208 | 0.00% |
| 0.85 | 4.96× | 4.43× | 4.31–4.59× | 1.119 | 65,728, 65,728 | 0.00% |
| 0.90 | 6.16× | 5.32× | 5.10–5.57× | 1.159 | 65,151, 65,256 | 0.16% |
| 0.95 | 8.29× | 6.91× | 6.56–7.31× | 1.201 | 64,941, 64,941 | 0.00% |
| 1.00 | 9.30× | 7.73× | 7.28–8.26× | 1.203 | 64,927, 64,927 | 0.00% |

Slope of log(speedup): 3.15 (95% 2.98 to 3.35), a factor of 1.171 per 0.05.

### C: MIMIC-IV discharge summaries

| Threshold | Speedup, defaults | Speedup, compat | 95% interval | Mantis Extractor time, compat / defaults | Mentions (QuickUMLS, compat) | Gap |
|---:|---:|---:|---:|---:|---:|---:|
| 0.70 | 6.77× | 5.43× | 5.31–5.54× | 1.247 | 194,317, 194,325 | 0.00% |
| 0.75 | 8.29× | 6.70× | 6.53–6.87× | 1.238 | 191,404, 191,405 | 0.00% |
| 0.80 | 10.52× | 8.63× | 8.35–8.90× | 1.220 | 185,264, 185,261 | 0.00% |
| 0.85 | 14.82× | 12.14× | 11.69–12.55× | 1.221 | 180,374, 180,367 | 0.00% |
| 0.90 | 20.95× | 16.96× | 16.28–17.66× | 1.235 | 178,824, 179,202 | 0.21% |
| 0.95 | 29.92× | 23.48× | 22.42–24.48× | 1.274 | 178,328, 178,328 | 0.00% |
| 1.00 | 34.17× | 25.92× | 24.76–27.15× | 1.318 | 178,302, 178,302 | 0.00% |

Slope of log(speedup): 5.62 (95% 5.53 to 5.72), a factor of 1.325 per 0.05.

## Setup

- **machine:** `{"cores": 16, "cpu": "12th Gen Intel(R) Core(TM) i9-12900K", "logical_cpus": 24, "os": "Microsoft Windows 11 Pro (build 26300)", "processor": "Intel64 Family 6 Model 151 Stepping 2, GenuineIntel", "ram_gib": 127.8}`
- **commit:** `"45b2751e6ed424cf7f49c2c00bf64b13da12ae92"`
- **environments:** `{"mantis-compare": {"en_core_web_sm": "3.8.0", "medspacy": null, "medspacy_quickumls": "3.2", "nltk": "3.10.4", "pysimstring": "1.3.0", "python": "3.11.9", "spacy": "3.8.7", "mantis_extractor": "0.0.1"}, "mantis-compare-p6": {"en_core_web_sm": null, "medspacy": "1.3.1", "medspacy_quickumls": "3.2", "nltk": "3.10.4", "pysimstring": "1.3.0", "python": "3.12.16", "spacy": "3.8.18", "mantis_extractor": "0.0.1"}}`

## Citations

Cells B and C use MIMIC-IV-Note, under the PhysioNet data use agreement:

- Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. https://doi.org/10.13026/1n74-ne17
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. https://doi.org/10.1038/s44360-026-00096-z

Cell A uses MedMentions (Mohan and Li, 2019, CC0). The vocabulary is the UMLS Metathesaurus, release 2026AB, used under the UMLS license from the U.S. National Library of Medicine.
