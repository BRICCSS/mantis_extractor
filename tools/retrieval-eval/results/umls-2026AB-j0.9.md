# Benchmarks on UMLS 2026AB at Jaccard 0.9 and the other measures at 0.9 (M10b)

The M10a runs in [umls-2026AB.md](umls-2026AB.md) that used 0.7 because it was the default, repeated at **0.9**, the default since M10b: open and memory, threads, and Cosine, Dice and Overlap against QuickUMLS. M10a's Jaccard grid already covers 0.9, but on older code; it was repeated afterwards at Jaccard 0.9 alone (see [Jaccard 0.9 on the current code](#jaccard-09-on-the-current-code)). Build times don't depend on the threshold.

Repeated with the prefix filter: [m11.md](m11.md).

Same vocabulary, indexes, text, machine and settings as M10a; only the threshold changed. Produced on 2026-12-13 with `retrieval-eval large` and `threads` (`--threshold 0.9`) and `quickumls_timing.py --grid m10b` (both halves, same `--titles 500 --docs 500 --long 20 --budget 600`), Speed Metal Oxide built from the M10b Part B change on top of `44074be` (release builds). QuickUMLS: medspacy_quickumls 3.2 in `smo-compare`. Aggregate numbers only.

**Compare ratios with M10a, not times.** The code has changed since M10a (`ac615f9`), including the retrieval tuning after M8b, so a single engine's gain from 0.7 to 0.9 here is partly the code's. The speedups against QuickUMLS compare two engines in the same run.

## Open and memory

Speed Metal Oxide, from `retrieval-eval large` (Rust API):

#### Open and memory, UMLS 2026AB English

Median of 3 new processes each. The page cache holds the file (warm). Matching: 50 MedMentions abstracts, Jaccard 0.9. Memory in MiB: private is heap, resident includes mapped index pages.

| Retriever | Open | Open ms | Private added by open | Resident added by open | Documents/s | Private after matching | Resident after matching |
|---|---|---:|---:|---:|---:|---:|---:|
| CPMerge | validated | 1399.0 | 3.90 | 1988.6 | 56.35 | 7.5 | 1995.6 |
| CPMerge | trusted | 0.3 | 3.90 | 0.1 | 52.05 | 7.5 | 302.2 |

At 0.7 (M10a): 4.64 documents/s (trusted) and 575.5 MiB resident after matching. Opening costs the same at any threshold.

## Matcher against QuickUMLS

One thread, Python API for both, as in M10a: Speed Metal Oxide `Matcher.match(text, ...)` against QuickUMLS's `_match(doc, best_match=True, ignore_syntax=False)`. Each (option set, length) cell had a limit of 600 s. Where the two engines finished different numbers of documents (Overlap), the speedup compares medians over different document sets and is approximate.

### Speedup

| Measure and threshold | Length | QuickUMLS docs | QuickUMLS p50 ms | Speed Metal Oxide docs | Speed Metal Oxide p50 ms | Speedup (p50) | Speedup (documents/s) |
|---|---|---:|---:|---:|---:|---:|---:|
| Cosine 0.9 | title | 500 | 12.1 | 500 | 4.0 | 3.0× | 2.9× |
| Cosine 0.9 | abstract | 500 | 132.7 | 500 | 43.9 | 3.0× | 2.9× |
| Cosine 0.9 | long | 20 | 2285.7 | 20 | 711.6 | 3.2× | 3.2× |
| Dice 0.9 | title | 500 | 48.6 | 500 | 3.9 | 12.5× | 13.0× |
| Dice 0.9 | abstract | 500 | 545.7 | 500 | 45.2 | 12.1× | 12.3× |
| Dice 0.9 | long | 20 | 8419.1 | 20 | 727.2 | 11.6× | 11.8× |
| Overlap 0.9 | title | 72 | 5925.1 | 356 | 1169.0 | 5.1× | 4.9× |
| Overlap 0.9 | abstract | 7 | 71780.2 | 26 | 20085.4 | 3.6× | 3.6× |
| Overlap 0.9 | long | 0 | - | 1 | 315360.4 | - | - |

At 0.7 (M10a) the speedups were 2.7–3.2× (Cosine), 3.3–3.7× (Dice) and 3.0–4.9× (Overlap). At 0.9, Dice takes QuickUMLS about four times as long as Cosine, while Speed Metal Oxide takes the same time for both.

For Cosine and Dice, Speed Metal Oxide finds slightly more groups per document than QuickUMLS (for abstracts, 107.6 against 105.3). This wasn't investigated: the agreement check ([umls-2026AB-agreement-j0.9.md](../../compare/results/umls-2026AB-agreement-j0.9.md)) covers Jaccard only. Floating-point rounding in SimString's bounds for these measures, as in D12 item 4, is the likely cause.

### QuickUMLS

QuickUMLS load: 0.75 s, resident +713 MiB, private +714 MiB

Options: cosine 0.9

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 12.1 | 37.7 | 74.68 | 7.9 | 2.3 |
| QuickUMLS _match | abstract | 500 | 132.7 | 286.3 | 7.43 | 105.3 | 29.1 |
| QuickUMLS _match | long | 20 | 2285.7 | 2590.4 | 0.44 | 1605.4 | 440.9 |

Options: dice 0.9

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 48.6 | 166.7 | 17.90 | 7.9 | 2.3 |
| QuickUMLS _match | abstract | 500 | 545.7 | 1246.2 | 1.74 | 105.3 | 29.1 |
| QuickUMLS _match | long | 20 | 8419.1 | 10300.0 | 0.12 | 1604.7 | 440.9 |

Options: overlap 0.9

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 72 | 5925.1 | 41389.3 | 0.12 | 4.8 | 2.3 |
| QuickUMLS _match | abstract | 7 | 71780.2 | 134143.1 | 0.01 | 71.6 | 29.1 |
| QuickUMLS _match | long | 0 | - | - | - | - | 440.9 |

Stopped at the 600 s limit per cell: overlap 0.9 title: 72 of 500; overlap 0.9 abstract: 7 of 500; overlap 0.9 long: 0 of 20

QuickUMLS after matching: resident 11733 MiB, private 11099 MiB

### Speed Metal Oxide

Speed Metal Oxide open: 0.2 ms, resident +0 MiB, private +4 MiB

Options: cosine 0.9

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 4.0 | 13.4 | 217.15 | 7.9 |
| Speed Metal Oxide match | abstract | 500 | 43.9 | 103.8 | 21.85 | 107.6 |
| Speed Metal Oxide match | long | 20 | 711.6 | 865.4 | 1.39 | 1646.2 |

Options: dice 0.9

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 3.9 | 12.4 | 233.53 | 7.9 |
| Speed Metal Oxide match | abstract | 500 | 45.2 | 101.0 | 21.44 | 107.6 |
| Speed Metal Oxide match | long | 20 | 727.2 | 834.6 | 1.39 | 1646.1 |

Options: overlap 0.9

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 356 | 1169.0 | 6134.3 | 0.59 | 5.6 |
| Speed Metal Oxide match | abstract | 26 | 20085.4 | 44162.9 | 0.05 | 90.3 |
| Speed Metal Oxide match | long | 1 | 315360.4 | 315360.4 | 0.00 | 1438.0 |

Stopped at the 600 s limit per cell: overlap 0.9 title: 356 of 500; overlap 0.9 abstract: 26 of 500; overlap 0.9 long: 1 of 20

Speed Metal Oxide after matching: resident 1993 MiB, private 176 MiB

### Jaccard 0.9 on the current code

The matcher-only comparison at the default, repeated because M10a's Jaccard 0.9 cell (2.6–3.3×) predates the retrieval tuning after M8b. Run on 2026-12-13 after the series above, with `quickumls_timing.py --grid m8-0.9` (Jaccard 0.9 alone) and otherwise the same indexes, text, options and `--titles 500 --docs 500 --long 20 --budget 600`. Speed Metal Oxide: the same release wheel as above, whose core code matches `5574303`. Both halves took 76 s in all, and every cell finished.

| Length | QuickUMLS p50 ms | Speed Metal Oxide p50 ms | Speedup (p50) | Speedup (documents/s) | At `ac615f9` (M10a, p50) |
|---|---:|---:|---:|---:|---:|
| title | 3.8 | 1.3 | **2.9×** | 3.0× | 3.0× |
| abstract | 41.0 | 11.9 | **3.4×** | 3.4× | 2.6× |
| long | 760.6 | 178.5 | **4.3×** | 4.2× | 3.3× |

QuickUMLS's times equal M10a's (40.9 ms per abstract then), so here the change is Speed Metal Oxide's alone: 25% less time per abstract and 24% less per long document than at `ac615f9`. Groups per document: 7.7, 104.1 and 1,595.5 for Speed Metal Oxide against 7.5, 100.7 and 1,538.5 for QuickUMLS, the extra candidates of D12 item 4 ([agreement at 0.9](../../compare/results/umls-2026AB-agreement-j0.9.md)). QuickUMLS's spaCy parse (21.8 ms per abstract) is not counted.

The spaCy component comparison at 0.9 ([umls-2026AB-spacy-j0.9.md](../../compare/results/umls-2026AB-spacy-j0.9.md)) gives about 5× on similar documents. The gap between the two ratios lies in medspaCy's component itself: about 30% of its time goes to rewriting `doc.ents` once for every entity it adds, outside `_match` ([profile](../../compare/results/umls-2026AB-spacy-j0.9.md#where-medspacys-component-spends-its-time)).

QuickUMLS load: 0.60 s, resident +711 MiB, private +713 MiB

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | title | 500 | 3.8 | 10.9 | 245.60 | 7.5 | 1.7 |
| QuickUMLS _match | abstract | 500 | 41.0 | 80.3 | 24.49 | 100.7 | 21.8 |
| QuickUMLS _match | long | 20 | 760.6 | 871.4 | 1.31 | 1538.5 | 334.4 |

QuickUMLS after matching: resident 2547 MiB, private 2615 MiB

Speed Metal Oxide open: 0.2 ms, resident +0 MiB, private +4 MiB

| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | title | 500 | 1.3 | 3.6 | 727.56 | 7.7 |
| Speed Metal Oxide match | abstract | 500 | 11.9 | 24.7 | 82.38 | 104.1 |
| Speed Metal Oxide match | long | 20 | 178.5 | 203.2 | 5.50 | 1595.5 |

Speed Metal Oxide after matching: resident 724 MiB, private 45 MiB

## Threads

#### Threads, UMLS 2026AB English

One Matcher shared by every thread; each thread matches all 50 abstracts once (Jaccard 0.9). Every thread's results equal the single-thread results.

| Retriever | Threads | Documents/s | Speed-up | Efficiency |
|---|---:|---:|---:|---:|
| CPMerge | 1 | 54.6 | 1.00 | 100% |
| CPMerge | 2 | 114.3 | 2.09 | 105% |
| CPMerge | 4 | 218.8 | 4.01 | 100% |
| CPMerge | 8 | 433.6 | 7.95 | 99% |
| CPMerge | 16 | 655.7 | 12.02 | 75% |
| CPMerge | 24 | 869.1 | 15.93 | 66% |

At 0.7 (M10a): 4.8 documents/s on one thread, 14.96× on 24.
