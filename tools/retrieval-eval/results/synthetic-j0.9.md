# M8 measurements at Jaccard 0.9 (M10b)

The M8 runs that matched at Jaccard 0.7 because it was the default, repeated at **0.9**, the default since M10b: [parallel.md](parallel.md), [large.md](large.md), [python-threads.md](python-threads.md) and [quickumls.md](quickumls.md). Same synthetic vocabularies (made-up `C9` IDs), indexes and MedMentions abstracts as M8; only the threshold changed.

Produced on 2026-12-13 with `retrieval-eval` (`--threshold 0.9`), `python_threads.py` (threshold argument 0.9) and `quickumls_timing.py` (`--grid m8-0.9`), Speed Metal Oxide built from the M10b Part B change on top of `44074be` (release builds). Machine: Intel Core i9-12900K (16 cores, 24 threads), 128 GB RAM, Windows 11 Pro.

**Compare ratios with M8, not times.** The code has changed since M8, including the retrieval tuning after M8b, so the gain from 0.7 to 0.9 here is partly the code's.

## Threads, synthetic 1,000,000 terms

One Matcher shared by every thread; each thread matches all 50 abstracts once (Jaccard 0.9). Every thread's results equal the single-thread results.

| Retriever | Threads | Documents/s | Speed-up | Efficiency |
|---|---:|---:|---:|---:|
| CPMerge | 1 | 228.3 | 1.00 | 100% |
| CPMerge | 2 | 420.7 | 1.84 | 92% |
| CPMerge | 4 | 732.7 | 3.21 | 80% |
| CPMerge | 8 | 1442.8 | 6.32 | 79% |
| CPMerge | 16 | 1960.7 | 8.59 | 54% |
| CPMerge | 24 | 2219.7 | 9.72 | 41% |

At 0.7 (M8): 125.6 documents/s on one thread, 12.29× on 24.

## Processes, synthetic 1,000,000 terms

Each process opens the same index file (trusted), warms up, then all start together and match all 50 abstracts once (Jaccard 0.9, default retriever). Every process's results equal the single-process results. Memory is per process, in MiB.

| Processes | Documents/s | Speed-up | Efficiency | Resident per process | Private per process |
|---:|---:|---:|---:|---:|---:|
| 1 | 227.7 | 1.00 | 100% | 30.3 | 3.7 |
| 2 | 446.8 | 1.96 | 98% | 30.4 | 4.0 |
| 4 | 768.7 | 3.38 | 84% | 30.4 | 4.0 |
| 8 | 1449.9 | 6.37 | 80% | 30.3 | 3.8 |
| 16 | 2269.3 | 9.97 | 62% | 30.3 | 3.8 |
| 24 | 2975.2 | 13.07 | 54% | 30.3 | 3.7 |

At 0.7 (M8): 127.7 documents/s in one process, 13.64× with 24.

Each match takes about half as long at 0.9, so the fixed per-document costs weigh more and scaling with threads is a little lower than at 0.7.

## Python threads, synthetic 1,000,000 terms

One `Matcher` shared by every thread through the Python API (`python_threads.py <index> 0.9`, run with the release wheel in `smo-compare`).

| Threads | Documents/s | Speed-up | Efficiency |
|---:|---:|---:|---:|
| 1 | 223.3 | 1.00 | 100% |
| 2 | 396.6 | 1.78 | 89% |
| 4 | 750.6 | 3.36 | 84% |
| 8 | 1341.6 | 6.01 | 75% |
| 16 | 2004.5 | 8.98 | 56% |
| 24 | 2438.3 | 10.92 | 46% |

At 0.7 (M8): 124.8 documents/s on one thread, 11.29× on 24.

## Open and memory, synthetic 10,000,000 terms

Median of 3 new processes each. The page cache holds the file (warm). Matching: 50 MedMentions abstracts, Jaccard 0.9. Memory in MiB: private is heap, resident includes mapped index pages.

| Retriever | Open | Open ms | Private added by open | Resident added by open | Documents/s | Private after matching | Resident after matching |
|---|---|---:|---:|---:|---:|---:|---:|
| CPMerge | validated | 1370.1 | 4.80 | 2449.1 | 201.50 | 8.7 | 2456.4 |
| CPMerge | trusted | 0.3 | 4.80 | 0.1 | 191.09 | 8.7 | 49.4 |

At 0.7 (M8): 67.97 documents/s and 68.9 MiB resident after matching (trusted). Open time and the memory added by opening don't depend on the threshold.

## QuickUMLS comparison, synthetic 100,000 and 1,000,000 terms

`quickumls_timing.py --grid m8-0.9`: the same 50 abstracts and 4 long documents, options and stopwords as M8, at Jaccard 0.9 on both engines. The 100,000-term runs used the indexes M8 built (`--quickumls-index`, `--smo-index`). The 1,000,000-term vocabulary was written again by `retrieval-eval rrf --size 1000000` (its generator is seeded) and both indexes were built from it, as in M8. QuickUMLS's time excludes its spaCy parse (last column); Speed Metal Oxide's includes its own tokenizer.

| Terms | Length | QuickUMLS p50 ms | QuickUMLS documents/s | Speed Metal Oxide p50 ms | Speed Metal Oxide documents/s | Speedup (documents/s) | At 0.7 (M8) |
|---:|---|---:|---:|---:|---:|---:|---:|
| 100,000 | abstract | 19.2 | 50.61 | 3.6 | 262.12 | **5.2×** | 3.8× |
| 100,000 | long | 246.8 | 4.05 | 47.1 | 19.81 | **4.9×** | 4.6× |
| 1,000,000 | abstract | 23.4 | 41.51 | 4.3 | 217.38 | **5.2×** | 4.2× |
| 1,000,000 | long | 323.3 | 2.93 | 48.7 | 17.17 | **5.9×** | 4.3× |

### 100,000 terms, QuickUMLS

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | abstract | 50 | 19.2 | 45.8 | 50.61 | 0.0 | 25.4 |
| QuickUMLS _match | long | 4 | 246.8 | 280.6 | 4.05 | 0.8 | 354.6 |

QuickUMLS load: 0.06 s, resident +11 MiB, private +11 MiB

QuickUMLS after matching: resident 208 MiB, private 926 MiB

### 100,000 terms, Speed Metal Oxide

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | abstract | 50 | 3.6 | 14.6 | 262.12 | 0.0 |
| Speed Metal Oxide match | long | 4 | 47.1 | 68.4 | 19.81 | 1.5 |

Speed Metal Oxide open: 0.2 ms, resident +0 MiB, private +0 MiB

Speed Metal Oxide after matching: resident 108 MiB, private 92 MiB

### 1,000,000 terms, QuickUMLS

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | abstract | 50 | 23.4 | 41.3 | 41.51 | 2.8 | 30.9 |
| QuickUMLS _match | long | 4 | 323.3 | 441.3 | 2.93 | 27.8 | 472.7 |

QuickUMLS after matching: resident 352 MiB, private 1007 MiB

### 1,000,000 terms, Speed Metal Oxide

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | abstract | 50 | 4.3 | 7.4 | 217.38 | 4.4 |
| Speed Metal Oxide match | long | 4 | 48.7 | 88.9 | 17.17 | 53.8 |

Speed Metal Oxide after matching: resident 130 MiB, private 96 MiB
