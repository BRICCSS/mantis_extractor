### Threads, synthetic 1000000 terms

One Matcher shared by every thread; each thread matches all 50 abstracts once (Jaccard 0.7). Every thread's results equal the single-thread results.

| Retriever | Threads | Documents/s | Speed-up | Efficiency |
|---|---:|---:|---:|---:|
| CPMerge | 1 | 125.6 | 1.00 | 100% |
| CPMerge | 2 | 243.8 | 1.94 | 97% |
| CPMerge | 4 | 464.3 | 3.70 | 92% |
| CPMerge | 8 | 870.7 | 6.93 | 87% |
| CPMerge | 16 | 1239.5 | 9.87 | 62% |
| CPMerge | 24 | 1544.3 | 12.29 | 51% |

### Processes, synthetic 1000000 terms

Each process opens the same index file (trusted), warms up, then all start together and match all 50 abstracts once (Jaccard 0.7, default retriever). Every process's results equal the single-process results. Memory is per process, in MiB.

| Processes | Documents/s | Speed-up | Efficiency | Resident per process | Private per process |
|---:|---:|---:|---:|---:|---:|
| 1 | 127.7 | 1.00 | 100% | 35.8 | 3.9 |
| 2 | 243.6 | 1.91 | 95% | 35.7 | 3.7 |
| 4 | 447.5 | 3.50 | 88% | 35.7 | 3.8 |
| 8 | 857.6 | 6.72 | 84% | 35.8 | 3.8 |
| 16 | 1339.0 | 10.48 | 66% | 35.7 | 3.7 |
| 24 | 1742.1 | 13.64 | 57% | 35.7 | 3.8 |

