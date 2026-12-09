### synthetic 10000000 terms, MedMentions titles and abstracts

| Text | Length | Docs | Words | Measure | Threshold | CPMerge p50 ms | CPMerge p99 ms | CPMerge kB/s | Faerie p50 ms | Faerie p99 ms | Faerie kB/s | Faerie ÷ CPMerge time | Groups per doc |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| MedMentions | title | 200 | 15 | Jaccard | 0.7 | 0.99 | 2.80 | 98 | 49.49 | 280.75 | 2 | 61.73 | 0.9 |
| MedMentions | title | 200 | 15 | Jaccard | 0.8 | 0.59 | 1.31 | 176 | 21.94 | 133.23 | 3 | 51.01 | 0.9 |
| MedMentions | title | 200 | 15 | Jaccard | 0.9 | 0.41 | 0.87 | 264 | 4.36 | 37.14 | 14 | 18.99 | 0.9 |
| MedMentions | title | 200 | 15 | Jaccard | 1 | 0.33 | 0.77 | 317 | 0.62 | 3.23 | 135 | 2.35 | 0.9 |
| MedMentions | title | 200 | 15 | Dice | 0.7 | 2.48 | 8.03 | 37 | 132.05 | 687.45 | 1 | 58.61 | 1.3 |
| MedMentions | title | 113 | 15 | Dice | 0.8 | 1.19 | 3.64 | 79 | 63.68 | 384.75 | 1 | 64.59 | 1.2 |
| MedMentions | title | 200 | 15 | Dice | 0.9 | 0.57 | 1.25 | 184 | 17.92 | 110.90 | 4 | 43.42 | 0.9 |
| MedMentions | title | 200 | 15 | Dice | 1 | 0.36 | 0.78 | 289 | 0.62 | 3.42 | 131 | 2.21 | 0.9 |
| MedMentions | title | 200 | 15 | Cosine | 0.7 | 2.97 | 9.77 | 31 | 142.60 | 741.58 | 1 | 54.02 | 3.0 |
| MedMentions | title | 104 | 15 | Cosine | 0.8 | 1.24 | 3.79 | 77 | 70.06 | 395.80 | 1 | 66.60 | 1.2 |
| MedMentions | title | 200 | 15 | Cosine | 0.9 | 0.55 | 1.22 | 191 | 18.23 | 114.91 | 4 | 46.19 | 0.9 |
| MedMentions | title | 200 | 15 | Cosine | 1 | 0.33 | 0.75 | 318 | 0.58 | 3.24 | 135 | 2.36 | 0.9 |
| MedMentions | title | 5 | 13 | Overlap | 0.7 | 140.28 | 9661.95 | 0 | 1536.85 | 11823.22 | 0 | 1.42 | 6.2 |
| MedMentions | title | 5 | 13 | Overlap | 0.8 | 122.19 | 9763.54 | 0 | 1216.03 | 11351.06 | 0 | 1.32 | 5.4 |
| MedMentions | title | 5 | 13 | Overlap | 0.9 | 103.42 | 9575.10 | 0 | 812.72 | 10779.39 | 0 | 1.22 | 4.8 |
| MedMentions | title | 5 | 13 | Overlap | 1 | 99.98 | 9981.10 | 0 | 701.58 | 10931.44 | 0 | 1.15 | 4.8 |
| MedMentions | abstract | 31 | 246 | Jaccard | 0.7 | 15.84 | 22.70 | 114 | 1936.20 | 3416.56 | 1 | 134.90 | 25.8 |
| MedMentions | abstract | 12 | 235 | Jaccard | 0.8 | 8.00 | 10.73 | 191 | 698.67 | 1458.95 | 2 | 107.72 | 22.7 |
| MedMentions | abstract | 50 | 243 | Jaccard | 0.9 | 6.21 | 11.10 | 271 | 368.03 | 863.32 | 4 | 64.07 | 25.2 |
| MedMentions | abstract | 50 | 243 | Jaccard | 1 | 5.45 | 8.44 | 308 | 26.86 | 238.35 | 41 | 7.47 | 25.2 |
| MedMentions | abstract | 14 | 238 | Dice | 0.7 | 36.42 | 65.01 | 41 | 4375.47 | 6396.67 | 0 | 110.09 | 33.9 |
| MedMentions | abstract | 5 | 230 | Dice | 0.8 | 16.40 | 25.21 | 83 | 1939.15 | 2744.01 | 1 | 118.34 | 27.2 |
| MedMentions | abstract | 50 | 243 | Dice | 0.9 | 8.63 | 13.30 | 193 | 841.59 | 1567.29 | 2 | 101.29 | 25.4 |
| MedMentions | abstract | 50 | 243 | Dice | 1 | 5.75 | 8.03 | 294 | 24.31 | 67.54 | 55 | 5.37 | 25.2 |
| MedMentions | abstract | 14 | 238 | Cosine | 0.7 | 39.75 | 75.89 | 36 | 3700.08 | 7622.43 | 0 | 102.61 | 61.6 |
| MedMentions | abstract | 5 | 230 | Cosine | 0.8 | 16.55 | 25.99 | 82 | 1897.23 | 2967.41 | 1 | 117.70 | 27.2 |
| MedMentions | abstract | 50 | 243 | Cosine | 0.9 | 8.17 | 12.63 | 207 | 867.57 | 1569.49 | 2 | 110.93 | 25.4 |
| MedMentions | abstract | 50 | 243 | Cosine | 1 | 5.17 | 7.44 | 326 | 23.79 | 60.26 | 56 | 5.80 | 25.2 |
| MedMentions | abstract | 2 | 258 | Overlap | 0.7 | 69299.63 | 91354.98 | 0 | 107708.16 | 138476.80 | 0 | 1.53 | 108.0 |
| MedMentions | abstract | 2 | 258 | Overlap | 0.8 | 74085.07 | 100129.93 | 0 | 99663.72 | 127545.88 | 0 | 1.30 | 103.0 |
| MedMentions | abstract | 2 | 258 | Overlap | 0.9 | 72813.53 | 94107.95 | 0 | 85885.65 | 115544.74 | 0 | 1.21 | 99.5 |
| MedMentions | abstract | 2 | 258 | Overlap | 1 | 70643.52 | 91715.14 | 0 | 75242.48 | 99138.82 | 0 | 1.07 | 99.5 |

Summary for synthetic 10000000 terms, MedMentions titles and abstracts: geometric mean of Faerie ÷ CPMerge total time over the measure and threshold cells.

| Text | Length | Cells | Faerie ÷ CPMerge | Cells where Faerie is faster |
|---|---|---:|---:|---:|
| MedMentions | abstract | 16 | 20.52 | 0 |
| MedMentions | title | 16 | 11.09 | 0 |

### synthetic 10000000 terms, MedMentions long documents, Jaccard and Dice

| Text | Length | Docs | Words | Measure | Threshold | CPMerge p50 ms | CPMerge p99 ms | CPMerge kB/s | Faerie p50 ms | Faerie p99 ms | Faerie kB/s | Faerie ÷ CPMerge time | Groups per doc |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| MedMentions | long | 4 | 3300 | Jaccard | 0.7 | 197.99 | 219.41 | 115 | 17488.28 | 20934.91 | 1 | 92.81 | 325.2 |
| MedMentions | long | 2 | 3086 | Jaccard | 0.8 | 109.17 | 112.66 | 192 | 9865.41 | 10108.44 | 2 | 90.04 | 285.0 |
| MedMentions | long | 8 | 3417 | Jaccard | 0.9 | 83.89 | 92.76 | 280 | 3719.12 | 4584.49 | 6 | 46.29 | 332.2 |
| MedMentions | long | 8 | 3417 | Jaccard | 1 | 70.21 | 77.96 | 329 | 527.77 | 626.77 | 43 | 7.57 | 332.2 |
| MedMentions | long | 2 | 3086 | Dice | 0.7 | 463.85 | 520.67 | 43 | 35676.21 | 36780.68 | 1 | 73.60 | 423.5 |
| MedMentions | long | 2 | 3086 | Dice | 0.8 | 216.46 | 235.20 | 94 | 20508.28 | 20904.37 | 1 | 91.69 | 394.0 |
| MedMentions | long | 7 | 3496 | Dice | 0.9 | 122.61 | 128.47 | 201 | 8592.26 | 10369.39 | 3 | 75.99 | 340.6 |
| MedMentions | long | 8 | 3417 | Dice | 1 | 78.84 | 87.81 | 297 | 535.39 | 640.50 | 43 | 6.97 | 332.2 |

Summary for synthetic 10000000 terms, MedMentions long documents, Jaccard and Dice: geometric mean of Faerie ÷ CPMerge total time over the measure and threshold cells.

| Text | Length | Cells | Faerie ÷ CPMerge | Cells where Faerie is faster |
|---|---|---:|---:|---:|
| MedMentions | long | 8 | 42.41 | 0 |

