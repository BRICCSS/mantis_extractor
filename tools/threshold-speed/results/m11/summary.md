# M11: one build against QuickUMLS

Task: [docs/tasks/M11-prefix-filter.md](../../../../docs/tasks/M11-prefix-filter.md). Notes: [docs/notes/M11-prefix-filter.md](../../../../docs/notes/M11-prefix-filter.md). One shuffled run order, one pinned core. Each build's own report, in X2's format: [lib](lib/summary.md).

Times are means per document.

## A: MedMentions abstracts (400 documents)

| Threshold | QuickUMLS ms | Speed Metal Oxide ms | Speed Metal Oxide over QuickUMLS |
|---:|---:|---:|---:|
| 0.70 | 294.5 | 7.50 | 39.3× |
| 0.75 | 192.9 | 5.00 | 38.6× |
| 0.80 | 116.8 | 3.48 | 33.6× |
| 0.85 | 67.8 | 2.50 | 27.1× |
| 0.90 | 41.2 | 1.88 | 21.9× |
| 0.95 | 26.8 | 1.53 | 17.5× |
| 1.00 | 22.4 | 1.42 | 15.7× |

## B: MIMIC-IV radiology reports (750 documents)

| Threshold | QuickUMLS ms | Speed Metal Oxide ms | Speed Metal Oxide over QuickUMLS |
|---:|---:|---:|---:|
| 0.70 | 227.8 | 5.06 | 45.1× |
| 0.75 | 154.2 | 3.58 | 43.1× |
| 0.80 | 98.3 | 2.72 | 36.2× |
| 0.85 | 64.8 | 1.97 | 32.9× |
| 0.90 | 44.7 | 1.64 | 27.3× |
| 0.95 | 34.6 | 1.40 | 24.8× |
| 1.00 | 31.5 | 1.27 | 24.8× |

## C: MIMIC-IV discharge summaries (250 documents)

| Threshold | QuickUMLS ms | Speed Metal Oxide ms | Speed Metal Oxide over QuickUMLS |
|---:|---:|---:|---:|
| 0.70 | 1775.6 | 31.20 | 56.9× |
| 0.75 | 1417.4 | 23.02 | 61.6× |
| 0.80 | 1125.1 | 17.59 | 64.0× |
| 0.85 | 928.4 | 14.35 | 64.7× |
| 0.90 | 828.5 | 12.49 | 66.3× |
| 0.95 | 776.2 | 10.52 | 73.8× |
| 1.00 | 763.0 | 10.13 | 75.3× |

## Checks

| Cell | Threshold | Speed Metal Oxide, repeat |
|---|---:|---:|
| A | 0.70 | -3.59% |
| A | 0.85 | +0.43% |
| A | 1.00 | -3.83% |
| B | 0.70 | -0.50% |
| B | 0.85 | +0.92% |
| B | 1.00 | +0.73% |
| C | 0.70 | -0.38% |
| C | 0.85 | -0.37% |
| C | 1.00 | -1.05% |
