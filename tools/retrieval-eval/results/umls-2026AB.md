# Benchmarks on UMLS 2026AB (M10a)

UMLS release **2026AB**, every English (`LAT=ENG`) row of MRCONSO, every semantic type, lowercase on, Unicode normalization off, on both engines. Text: MedMentions (first 500 titles, first 500 abstracts, and 20 long documents of 15 abstracts each). Machine: Intel Core i9-12900K (8 performance and 8 efficiency cores, 24 threads), 128 GB RAM, Windows 11 Pro. Speed Metal Oxide release build at commit `ac615f9` (library code unchanged by M10a). QuickUMLS: medspacy_quickumls 3.2 in the `smo-compare` environment (Python 3.11.9, spaCy 3.8.7). Aggregate numbers only; how to reproduce is in the [README](../README.md#real-umls-m10a). Summary and discussion: [docs/notes/M10a-umls-benchmarks.md](../../../docs/notes/M10a-umls-benchmarks.md).

## Build

| Engine | Time | Peak working set | Peak private | Size on disk | Contents |
|---|---:|---:|---:|---:|---|
| Speed Metal Oxide (CLI `build`) | 100 s | 7,683 MiB | 9,726 MiB | 1,988 MiB | 8,463,997 distinct terms, 3,549,700 concepts |
| QuickUMLS (`quickumls.install --lowercase`) | 1,036 s | 14,764 MiB | 15,644 MiB | 4,640 MiB | 10,906,659 English rows inserted |

Peak memory of the build process, read from Windows after it exited (`measure_command.py`).

## Open and memory

Speed Metal Oxide, from `retrieval-eval large` (Rust API):

#### Open and memory, UMLS 2026AB English

Median of 3 new processes each. The page cache holds the file (warm). Matching: 50 MedMentions abstracts, Jaccard 0.7. Memory in MiB: private is heap, resident includes mapped index pages.

| Retriever | Open | Open ms | Private added by open | Resident added by open | Documents/s | Private after matching | Resident after matching |
|---|---|---:|---:|---:|---:|---:|---:|
| CPMerge | validated | 1465.4 | 3.90 | 1988.5 | 4.69 | 9.7 | 1998.4 |
| CPMerge | trusted | 0.3 | 3.90 | 0.0 | 4.64 | 10.1 | 575.5 |

QuickUMLS, constructing its matcher (`QuickUMLS(...)`) in Python: 0.65 s, resident +713 MiB, private +714 MiB. Speed Metal Oxide `Matcher.open` in Python (trusted): 3.7 ms, resident +0 MiB, private +4 MiB.

## Matcher against QuickUMLS

One thread, Python API for both: Speed Metal Oxide `Matcher.match(text, ...)` against QuickUMLS's `_match(doc, best_match=True, ignore_syntax=False)`. Window 5, minimum length 3, score overlap criteria, best match, QuickUMLS's stopwords on both sides. QuickUMLS's time excludes the spaCy parse it needs first (the "spaCy ms/doc" column, `en_core_web_sm`); Speed Metal Oxide's includes its own tokenizer. One untimed warm-up of two documents per cell.

Each (option set, length) cell had a limit of 600 s; a cell that reached it reports the documents it finished, and a document still running then was not counted. The documents are always taken in the same order, so a shorter cell holds the first documents of the longer one. Where the two engines finished different numbers of documents (Cosine, Dice and Overlap), the speedup compares medians over different document sets and is approximate.

### Speedup

| Measure and threshold | Length | QuickUMLS docs | QuickUMLS p50 ms | Speed Metal Oxide docs | Speed Metal Oxide p50 ms | Speedup (p50) | Speedup (documents/s) |
|---|---|---:|---:|---:|---:|---:|---:|
| Jaccard 0.7 | title | 500 | 27.1 | 500 | 13.5 | 2.0× | 2.0× |
| Jaccard 0.7 | abstract | 500 | 332.1 | 500 | 148.9 | 2.2× | 2.3× |
| Jaccard 0.7 | long | 20 | 4797.0 | 20 | 2155.7 | 2.2× | 2.2× |
| Jaccard 0.8 | title | 500 | 10.7 | 500 | 5.0 | 2.1× | 2.1× |
| Jaccard 0.8 | abstract | 500 | 122.1 | 500 | 54.9 | 2.2× | 2.2× |
| Jaccard 0.8 | long | 20 | 2073.6 | 20 | 821.0 | 2.5× | 2.7× |
| Jaccard 0.9 | title | 500 | 3.9 | 500 | 1.3 | 3.0× | 2.9× |
| Jaccard 0.9 | abstract | 500 | 40.9 | 500 | 15.9 | 2.6× | 2.5× |
| Jaccard 0.9 | long | 20 | 770.7 | 20 | 235.1 | 3.3× | 3.2× |
| Jaccard 1.0 | title | 500 | 2.0 | 500 | 0.5 | 4.0× | 3.9× |
| Jaccard 1.0 | abstract | 500 | 23.7 | 500 | 6.0 | 3.9× | 4.1× |
| Jaccard 1.0 | long | 20 | 622.9 | 20 | 90.5 | 6.9× | 7.1× |
| Cosine 0.7 | title | 500 | 170.9 | 500 | 52.9 | 3.2× | 3.2× |
| Cosine 0.7 | abstract | 317 | 1816.2 | 500 | 646.4 | 2.8× | 2.8× |
| Cosine 0.7 | long | 20 | 28484.0 | 20 | 10395.1 | 2.7× | 3.0× |
| Dice 0.7 | title | 500 | 179.6 | 500 | 54.9 | 3.3× | 3.4× |
| Dice 0.7 | abstract | 281 | 2050.4 | 500 | 605.9 | 3.4× | 3.5× |
| Dice 0.7 | long | 17 | 34710.3 | 20 | 9371.3 | 3.7× | 3.7× |
| Overlap 0.7 | title | 57 | 8958.4 | 260 | 1837.2 | 4.9× | 4.3× |
| Overlap 0.7 | abstract | 5 | 121915.7 | 17 | 32116.0 | 3.8× | 3.0× |
| Overlap 0.7 | long | 0 | - | 1 | 376345.9 | - | - |

### QuickUMLS

QuickUMLS install: 1036 s, peak working set 14764 MiB, peak private 15644 MiB, index 4640 MiB on disk
QuickUMLS load: 0.65 s, resident +713 MiB, private +714 MiB

Options: jaccard 0.7

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 27.1 | 79.3 | 33.19 | 8.4 | 2.4 |
| QuickUMLS _match | abstract | 500 | 332.1 | 750.0 | 2.91 | 112.5 | 26.5 |
| QuickUMLS _match | long | 20 | 4797.0 | 5682.1 | 0.20 | 1719.6 | 343.0 |

Options: jaccard 0.8

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 10.7 | 30.1 | 85.75 | 8.0 | 2.4 |
| QuickUMLS _match | abstract | 500 | 122.1 | 274.7 | 8.13 | 107.0 | 26.5 |
| QuickUMLS _match | long | 20 | 2073.6 | 3315.8 | 0.44 | 1632.8 | 343.0 |

Options: jaccard 0.9

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 3.9 | 11.4 | 234.24 | 7.5 | 2.4 |
| QuickUMLS _match | abstract | 500 | 40.9 | 78.4 | 24.58 | 100.7 | 26.5 |
| QuickUMLS _match | long | 20 | 770.7 | 881.2 | 1.29 | 1538.5 | 343.0 |

Options: jaccard 1.0

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 2.0 | 5.5 | 465.48 | 7.5 | 2.4 |
| QuickUMLS _match | abstract | 500 | 23.7 | 58.6 | 40.42 | 100.3 | 26.5 |
| QuickUMLS _match | long | 20 | 622.9 | 771.1 | 1.56 | 1533.5 | 343.0 |

Options: cosine 0.7

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 170.9 | 519.6 | 5.40 | 9.2 | 2.4 |
| QuickUMLS _match | abstract | 317 | 1816.2 | 4266.5 | 0.53 | 125.8 | 26.5 |
| QuickUMLS _match | long | 20 | 28484.0 | 33573.3 | 0.03 | 1911.5 | 343.0 |

Options: dice 0.7

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 179.6 | 581.0 | 4.96 | 9.0 | 2.4 |
| QuickUMLS _match | abstract | 281 | 2050.4 | 4966.0 | 0.47 | 121.6 | 26.5 |
| QuickUMLS _match | long | 17 | 34710.3 | 38935.3 | 0.03 | 1864.4 | 343.0 |

Options: overlap 0.7

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 57 | 8958.4 | 28499.1 | 0.10 | 4.4 | 2.4 |
| QuickUMLS _match | abstract | 5 | 121915.7 | 178921.3 | 0.01 | 64.2 | 26.5 |
| QuickUMLS _match | long | 0 | - | - | - | - | 343.0 |

Stopped at the 600 s limit per cell: cosine 0.7 abstract: 317 of 500; dice 0.7 abstract: 281 of 500; dice 0.7 long: 17 of 20; overlap 0.7 title: 57 of 500; overlap 0.7 abstract: 5 of 500; overlap 0.7 long: 0 of 20

QuickUMLS after matching: resident 11732 MiB, private 11099 MiB

### Speed Metal Oxide

Speed Metal Oxide build: 100 s, peak working set 7683 MiB, peak private 9726 MiB, index 1988 MiB on disk
Speed Metal Oxide open: 3.7 ms, resident +0 MiB, private +4 MiB

Options: jaccard 0.7

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 13.5 | 40.6 | 67.59 | 8.5 |
| Speed Metal Oxide match | abstract | 500 | 148.9 | 320.0 | 6.64 | 115.7 |
| Speed Metal Oxide match | long | 20 | 2155.7 | 2574.9 | 0.45 | 1770.5 |

Options: jaccard 0.8

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 5.0 | 15.9 | 183.21 | 8.2 |
| Speed Metal Oxide match | abstract | 500 | 54.9 | 116.2 | 17.71 | 110.3 |
| Speed Metal Oxide match | long | 20 | 821.0 | 976.9 | 1.18 | 1684.4 |

Options: jaccard 0.9

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 1.3 | 3.8 | 672.86 | 7.7 |
| Speed Metal Oxide match | abstract | 500 | 15.9 | 32.6 | 62.43 | 104.3 |
| Speed Metal Oxide match | long | 20 | 235.1 | 276.7 | 4.12 | 1598.7 |

Options: jaccard 1.0

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 0.5 | 1.3 | 1835.30 | 7.7 |
| Speed Metal Oxide match | abstract | 500 | 6.0 | 11.5 | 167.17 | 103.7 |
| Speed Metal Oxide match | long | 20 | 90.5 | 102.2 | 11.01 | 1589.8 |

Options: cosine 0.7

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 52.9 | 159.6 | 17.31 | 9.4 |
| Speed Metal Oxide match | abstract | 500 | 646.4 | 1424.3 | 1.50 | 130.6 |
| Speed Metal Oxide match | long | 20 | 10395.1 | 12446.5 | 0.09 | 1991.7 |

Options: dice 0.7

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 54.9 | 158.3 | 16.84 | 9.2 |
| Speed Metal Oxide match | abstract | 500 | 605.9 | 1299.2 | 1.63 | 125.4 |
| Speed Metal Oxide match | long | 20 | 9371.3 | 11635.2 | 0.11 | 1912.2 |

Options: overlap 0.7

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 260 | 1837.2 | 7672.7 | 0.43 | 4.6 |
| Speed Metal Oxide match | abstract | 17 | 32116.0 | 46955.3 | 0.03 | 73.6 |
| Speed Metal Oxide match | long | 1 | 376345.9 | 376345.9 | 0.00 | 1167.0 |

Stopped at the 600 s limit per cell: overlap 0.7 title: 260 of 500; overlap 0.7 abstract: 17 of 500; overlap 0.7 long: 1 of 20

Speed Metal Oxide after matching: resident 2026 MiB, private 195 MiB

## Threads

#### Threads, UMLS 2026AB English

One Matcher shared by every thread; each thread matches all 50 abstracts once (Jaccard 0.7). Every thread's results equal the single-thread results.

| Retriever | Threads | Documents/s | Speed-up | Efficiency |
|---|---:|---:|---:|---:|
| CPMerge | 1 | 4.8 | 1.00 | 100% |
| CPMerge | 2 | 9.5 | 1.99 | 99% |
| CPMerge | 4 | 18.5 | 3.88 | 97% |
| CPMerge | 8 | 34.6 | 7.27 | 91% |
| CPMerge | 16 | 55.9 | 11.73 | 73% |
| CPMerge | 24 | 71.3 | 14.96 | 62% |
