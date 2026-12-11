# Profiling the matcher on UMLS 2026AB (M8b)

UMLS release **2026AB**, the M10a indexes reused unchanged: every English (`LAT=ENG`) row of MRCONSO, every semantic type, lowercase on, Unicode normalization off. Text: the first 50 MedMentions abstracts (title and abstract), and for group mode the first 2,220. Options: window 5, minimum length 3, score overlap criteria, syntax rules, QuickUMLS's stopwords on both engines. Machine: Intel Core i9-12900K (8 performance and 8 efficiency cores, 24 threads), 128 GB RAM, Windows 11 Pro. Speed Metal Oxide at commit `9e7d152` (library unchanged by M8b), release build of `tools/retrieval-eval` with line tables, rustc 1.100.1. QuickUMLS: medspacy_quickumls 3.2 with pysimstring 1.3.0 in the `smo-compare` environment (Python 3.11.9, spaCy 3.8.7). Aggregate numbers only; how to reproduce is in the [README](../README.md#profiling-on-real-umls-m8b). Summary and ranked improvements: [docs/notes/M8b-umls-profiling.md](../../../docs/notes/M8b-umls-profiling.md).

Unless a section says otherwise, every timed run here was pinned to one performance core (logical CPU 2), so no run landed on an efficiency core.

## Matching speed

`retrieval-eval profile-loop`: one `Matcher` opened trusted, the 50 abstracts matched again and again for 30 s after one untimed pass (Rust API, built-in tokenizer, best match).

| Jaccard | passes | ms per abstract | groups per abstract |
|---|---:|---:|---:|
| 0.7 | 4 | 161.9 | 122.1 |
| 0.8 | 10 | 62.8 | 116.6 |
| 0.9 | 35 | 17.5 | 111.2 |
| 1 | 95 | 6.4 | 110.7 |

## Where the time goes (step 1)

samply 0.13.1 (Windows Performance Toolkit 10.1.26100) recording `profile-loop` on the 50 abstracts for 60 s at 1 kHz, release build with line tables; split into stages by [profile_stages.py](../profile_stages.py), which attributes each sample to the innermost stage on its stack, inlined frames included. These two runs were not pinned (samply starts the process) and ran at 201.9 and 8.6 ms per abstract, slower than the pinned runs above, probably on an efficiency core; the shares are what this section reports. An earlier pair of recordings of the previous build, analysed the same way, gave the same shares within one percentage point.

The line numbers are in `crates/core/src/retrieve.rs` at `9e7d152`: 119 is the gram lookup (`table.find`, a binary search over the gram table), 130 the threshold check for one term size (`min_overlap`), run for each of the index's 1,077 sizes for every query; 162–165 deduplicate the sorted merged postings; 175–179 probe the longer lists; 186 filters and keeps the candidates.

### Jaccard 0.7

68854 samples at 1 kHz, main thread.

| stage | share |
|---|---:|
| retrieval (`retrieve_ids`) | 98.1% |
| rescoring (`reported_similarity`) | 0.7% |
| building entries (`match_span` outside retrieval and rescoring) | 0.6% |
| other | 0.2% |
| query normalization | 0.2% |
| span generation and syntax rules | 0.1% |
| tokenizer | 0.0% |
| selection (`resolve`) | 0.0% |

| inside retrieval | share of all | share of retrieval |
|---|---:|---:|
| sorting the merged postings | 41.8% | 42.6% |
| probing the longer lists (`retain_mut`, `seek`) | 29.5% | 30.1% |
| `retrieve_ids` itself (merge loop, counting, size loop) | 19.9% | 20.3% |
| allocating and freeing | 4.1% | 4.2% |
| copying the shortest lists (`append_to`) | 1.4% | 1.5% |
| runs by size (`next_of_size`) | 0.8% | 0.8% |
| query n-grams (`retrieval_grams`) | 0.5% | 0.5% |

Samples whose innermost frame is `retrieve_ids` itself, by source line:

| line | share of all |
|---|---:|
| retrieve.rs line 165 | 3.8% |
| retrieve.rs line 164 | 1.9% |
| retrieve.rs line 179 | 1.8% |
| retrieve.rs line 175 | 1.6% |
| retrieve.rs line 162 | 1.6% |
| retrieve.rs line 163 | 1.2% |
| retrieve.rs line 119 | 0.7% |
| retrieve.rs line 130 | 0.6% |

### Jaccard 1.0

58587 samples at 1 kHz, main thread.

| stage | share |
|---|---:|
| retrieval (`retrieve_ids`) | 88.0% |
| building entries (`match_span` outside retrieval and rescoring) | 3.7% |
| query normalization | 2.8% |
| rescoring (`reported_similarity`) | 2.4% |
| span generation and syntax rules | 1.6% |
| tokenizer | 0.6% |
| other | 0.5% |
| selection (`resolve`) | 0.3% |

| inside retrieval | share of all | share of retrieval |
|---|---:|---:|
| `retrieve_ids` itself (merge loop, counting, size loop) | 33.5% | 38.0% |
| allocating and freeing | 23.2% | 26.4% |
| query n-grams (`retrieval_grams`) | 11.6% | 13.2% |
| probing the longer lists (`retain_mut`, `seek`) | 10.7% | 12.2% |
| runs by size (`next_of_size`) | 4.8% | 5.5% |
| sorting the merged postings | 3.2% | 3.6% |
| copying the shortest lists (`append_to`) | 0.9% | 1.0% |

Samples whose innermost frame is `retrieve_ids` itself, by source line:

| line | share of all |
|---|---:|
| retrieve.rs line 130 | 13.4% |
| retrieve.rs line 119 | 9.7% |
| retrieve.rs line 186 | 1.6% |
| retrieve.rs line 120 | 0.8% |
| retrieve.rs line 129 | 0.7% |
| retrieve.rs line 165 | 0.5% |
| retrieve.rs line 179 | 0.3% |
| retrieve.rs line 175 | 0.3% |

## Candidate volume (step 2)

`retrieval-eval candidates` replays each span through the core's public API on an in-memory index of the same vocabulary (built from the same MRCONSO and MRSTY with the same options), counting what each step handles, and checks that it finds exactly the groups `Matcher` finds with best match off. Posting-list lengths come from counting each query gram's terms by size; "lists touched" counts every posting in the runs CPMerge opens for a size (the longer ones are only probed, so this overstates what is read), and "merged" counts the postings of the shortest lists it copies and sorts.

### Candidate volume (50 first MedMentions abstracts, Jaccard)

- Vocabulary: 8463997 distinct terms (lowercased), loaded in 27 s and indexed in memory in 72 s.
- Term sizes (padded trigrams per term): 1077 distinct, from 1 to 2862; CPMerge's size loop visits every one for every query.
- 31888 spans queried, 637.8 per document; 24510 distinct normalized queries in all, and 542.8 distinct per document (15% of spans repeat a query already made in the same document).
- Posting-list length of each query gram over all term sizes (one value per gram in each span; 814 of 514131 occur in no term):

| | median | p90 | p99 | max | mean |
|---|---:|---:|---:|---:|---:|
| terms with the gram | 149259 | 662821 | 1712850 | 1988978 | 266882 |

#### Jaccard 0.7

The replay found the matcher's 9461 groups (best match off) exactly. 9461 of 31888 spans retrieve at least one candidate. Replay time over all spans: retrieval 10168 ms, rescoring 60 ms, concept links 23 ms.

Per span (the last column is the mean total per document):

| quantity | median | p90 | p99 | max | mean | per document |
|---|---:|---:|---:|---:|---:|---:|
| a. query grams | 15 | 30 | 41 | 57 | 16.12 | 10283 |
| b. term sizes searched | 11 | 22 | 30 | 42 | 11.66 | 7436 |
| c. postings in the lists touched | 240140 | 2370728 | 5185906 | 9139356 | 783562 | 499724296 |
| d. postings merged (shortest lists) | 3509 | 44915 | 106357 | 227123 | 14628 | 9329234 |
| e. candidates retrieved | 0 | 2 | 11 | 915 | 0.94 | 599 |
| f. candidates with reported score > 0 | 0 | 2 | 11 | 915 | 0.94 | 599 |
| g. candidates with reported score ≥ threshold | 0 | 2 | 11 | 915 | 0.94 | 598 |
| h. concept links built | 0 | 4 | 15 | 990 | 1.45 | 926 |
| i. entries in the group (distinct concepts) | 0 | 3 | 12 | 537 | 1.17 | 748 |

Per document (distribution over documents):

| quantity | median | p90 | p99 | max | mean |
|---|---:|---:|---:|---:|---:|
| postings in the lists touched | 506212250 | 626412788 | 793530799 | 793530799 | 499724296 |
| postings merged | 8950814 | 11491196 | 18141662 | 18141662 | 9329234 |
| candidates retrieved | 502 | 920 | 1678 | 1678 | 599 |
| candidates with score > 0 | 502 | 920 | 1678 | 1678 | 599 |
| concept links built | 834 | 1320 | 2608 | 2608 | 926 |
| entries | 701 | 1103 | 2073 | 2073 | 748 |

#### Jaccard 0.8

The replay found the matcher's 7950 groups (best match off) exactly. 7950 of 31888 spans retrieve at least one candidate. Replay time over all spans: retrieval 3957 ms, rescoring 23 ms, concept links 8 ms.

Per span (the last column is the mean total per document):

| quantity | median | p90 | p99 | max | mean | per document |
|---|---:|---:|---:|---:|---:|---:|
| a. query grams | 15 | 30 | 41 | 57 | 16.12 | 10283 |
| b. term sizes searched | 6 | 14 | 19 | 26 | 7.32 | 4671 |
| c. postings in the lists touched | 138429 | 1471049 | 3278143 | 5997705 | 487291 | 310774483 |
| d. postings merged (shortest lists) | 1231 | 15574 | 37474 | 89981 | 5071 | 3233940 |
| e. candidates retrieved | 0 | 1 | 4 | 110 | 0.41 | 261 |
| f. candidates with reported score > 0 | 0 | 1 | 4 | 110 | 0.41 | 261 |
| g. candidates with reported score ≥ threshold | 0 | 1 | 4 | 110 | 0.41 | 261 |
| h. concept links built | 0 | 3 | 9 | 150 | 0.80 | 511 |
| i. entries in the group (distinct concepts) | 0 | 2 | 8 | 126 | 0.70 | 446 |

Per document (distribution over documents):

| quantity | median | p90 | p99 | max | mean |
|---|---:|---:|---:|---:|---:|
| postings in the lists touched | 314856770 | 390534281 | 493212586 | 493212586 | 310774483 |
| postings merged | 3064314 | 3980264 | 6404029 | 6404029 | 3233940 |
| candidates retrieved | 253 | 335 | 547 | 547 | 261 |
| candidates with score > 0 | 253 | 335 | 547 | 547 | 261 |
| concept links built | 518 | 681 | 1005 | 1005 | 511 |
| entries | 456 | 590 | 856 | 856 | 446 |

#### Jaccard 0.9

The replay found the matcher's 7190 groups (best match off) exactly. 7190 of 31888 spans retrieve at least one candidate. Replay time over all spans: retrieval 957 ms, rescoring 12 ms, concept links 5 ms.

Per span (the last column is the mean total per document):

| quantity | median | p90 | p99 | max | mean | per document |
|---|---:|---:|---:|---:|---:|---:|
| a. query grams | 15 | 30 | 41 | 57 | 16.12 | 10283 |
| b. term sizes searched | 3 | 7 | 9 | 12 | 3.39 | 2165 |
| c. postings in the lists touched | 57180 | 690414 | 1551406 | 3158536 | 226376 | 144373275 |
| d. postings merged (shortest lists) | 261 | 3074 | 7771 | 23241 | 996 | 635510 |
| e. candidates retrieved | 0 | 1 | 2 | 14 | 0.25 | 157 |
| f. candidates with reported score > 0 | 0 | 1 | 2 | 14 | 0.25 | 157 |
| g. candidates with reported score ≥ threshold | 0 | 1 | 2 | 14 | 0.25 | 157 |
| h. concept links built | 0 | 2 | 7 | 90 | 0.55 | 351 |
| i. entries in the group (distinct concepts) | 0 | 2 | 7 | 90 | 0.53 | 339 |

Per document (distribution over documents):

| quantity | median | p90 | p99 | max | mean |
|---|---:|---:|---:|---:|---:|
| postings in the lists touched | 146264740 | 181985613 | 230039255 | 230039255 | 144373275 |
| postings merged | 612302 | 782778 | 1309593 | 1309593 | 635510 |
| candidates retrieved | 160 | 207 | 230 | 230 | 157 |
| candidates with score > 0 | 160 | 207 | 230 | 230 | 157 |
| concept links built | 355 | 426 | 718 | 718 | 351 |
| entries | 339 | 416 | 708 | 708 | 339 |

#### Jaccard 1

The replay found the matcher's 7076 groups (best match off) exactly. 7076 of 31888 spans retrieve at least one candidate. Replay time over all spans: retrieval 289 ms, rescoring 10 ms, concept links 5 ms.

Per span (the last column is the mean total per document):

| quantity | median | p90 | p99 | max | mean | per document |
|---|---:|---:|---:|---:|---:|---:|
| a. query grams | 15 | 30 | 41 | 57 | 16.12 | 10283 |
| b. term sizes searched | 1 | 1 | 1 | 1 | 0.94 | 599 |
| c. postings in the lists touched | 16877 | 107468 | 188008 | 304513 | 38335 | 24448717 |
| d. postings merged (shortest lists) | 37 | 244 | 580 | 1511 | 87.29 | 55667 |
| e. candidates retrieved | 0 | 1 | 1 | 1 | 0.22 | 142 |
| f. candidates with reported score > 0 | 0 | 1 | 1 | 1 | 0.22 | 142 |
| g. candidates with reported score ≥ threshold | 0 | 1 | 1 | 1 | 0.22 | 142 |
| h. concept links built | 0 | 2 | 7 | 90 | 0.52 | 330 |
| i. entries in the group (distinct concepts) | 0 | 2 | 7 | 90 | 0.52 | 330 |

Per document (distribution over documents):

| quantity | median | p90 | p99 | max | mean |
|---|---:|---:|---:|---:|---:|
| postings in the lists touched | 25073096 | 28924964 | 39525333 | 39525333 | 24448717 |
| postings merged | 54065 | 71811 | 114237 | 114237 | 55667 |
| candidates retrieved | 144 | 185 | 201 | 201 | 142 |
| candidates with score > 0 | 144 | 185 | 201 | 201 | 142 |
| concept links built | 328 | 412 | 705 | 705 | 330 |
| entries | 328 | 412 | 705 | 705 | 330 |

## Against QuickUMLS (step 3)

### SimString and CPMerge on the same 31888 queries

Per query, in µs: median, p90, p99, maximum and mean. CPMerge times come from `retrieval-eval candidates` (in-memory index of the same vocabulary).

| threshold | engine | median | p90 | p99 | max | mean | ms per document | candidates per query |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 0.7 | SimString | 168.5 | 1608.2 | 3909 | 14235 | 552.7 | 352.5 | 0.940 |
| 0.7 | CPMerge | 71.6 | 1012.2 | 2200 | 17508 | 318.9 | 203.4 | 0.940 |
| 0.8 | SimString | 79.1 | 564.4 | 1321 | 11124 | 206.6 | 131.7 | 0.409 |
| 0.8 | CPMerge | 32.2 | 412.7 | 922 | 7039 | 124.1 | 79.1 | 0.409 |
| 0.9 | SimString | 35.4 | 135.9 | 309 | 5226 | 61.0 | 38.9 | 0.240 |
| 0.9 | CPMerge | 13.4 | 67.7 | 295 | 4311 | 30.0 | 19.1 | 0.246 |
| 1 | SimString | 22.3 | 31.7 | 54 | 3946 | 24.7 | 15.8 | 0.222 |
| 1 | CPMerge | 7.9 | 15.0 | 23 | 1022 | 9.1 | 5.8 | 0.222 |

- Jaccard 0.7: the candidate count is the same for 31888 of 31888 queries; SimString's total time is 1.73 times CPMerge's.
- Jaccard 0.8: the candidate count is the same for 31885 of 31888 queries; SimString's total time is 1.66 times CPMerge's.
- Jaccard 0.9: the candidate count is the same for 31706 of 31888 queries; SimString's total time is 2.03 times CPMerge's.
- Jaccard 1: the candidate count is the same for 31888 of 31888 queries; SimString's total time is 2.73 times CPMerge's.

The CPMerge times above are the replay's, on an in-memory index; the matcher's own retrieval, from the profile (98% of 161.9 ms per abstract at Jaccard 0.7), is about 159 ms per abstract against the replay's 203 ms, so SimString's ratio to the matcher's retrieval is somewhat higher than these totals show.

### QuickUMLS's own steps

`quickumls_profile.py`: QuickUMLS's `_match` on the same 50 abstracts, parsed by `en_core_web_sm`, with timers around its steps, after one untimed pass over all 50. QuickUMLS's spans come from spaCy's tokens, so there are fewer of them (28,840) than Speed Metal Oxide's (31,888).


#### QuickUMLS, Jaccard 0.7 (50 first MedMentions abstracts)

50 documents, 308.6 ms per document with timers (1704 timed calls per document), 119.0 groups per document.

| step | share of `_match` | ms per document |
|---|---:|---:|
| span generation (`_make_ngrams`) | 0.9% | 2.66 |
| SimString search (`ss_db.get`) | 95.2% | 293.81 |
| concept lookup (`cuisem_db.get`) | 1.6% | 4.97 |
| rescoring (`get_similarity`) | 1.0% | 3.00 |
| other Python in `_get_all_matches` | 0.8% | 2.36 |
| timer cost inside `_get_all_matches` | 0.1% | 0.35 |
| selection (`_select_terms`) | 0.4% | 1.27 |
| rest of `_match` | 0.1% | 0.19 |

Per call (count, then median, p90, p99, max and mean, then the total per document):

| quantity | calls | median | p90 | p99 | max | mean | per document |
|---|---:|---:|---:|---:|---:|---:|---:|
| SimString search (µs) | 28840 | 149 | 1.48e+03 | 3.74e+03 | 1.3e+04 | 509 | 2.938e+05 |
| candidates per search | 28840 | 0 | 2 | 11 | 915 | 0.974 | 561.9 |
| concept rows per candidate | 28097 | 1 | 3 | 8 | 90 | 1.55 | 873.6 |
| concept lookup (µs) | 28097 | 6 | 15.1 | 34.6 | 1.31e+03 | 8.84 | 4968 |
| rescoring (µs) | 28097 | 4.7 | 7.5 | 12.6 | 745 | 5.34 | 3003 |

#### QuickUMLS, Jaccard 0.8 (50 first MedMentions abstracts)

50 documents, 119.8 ms per document with timers (1078 timed calls per document), 113.6 groups per document.

| step | share of `_match` | ms per document |
|---|---:|---:|
| span generation (`_make_ngrams`) | 2.2% | 2.68 |
| SimString search (`ss_db.get`) | 91.9% | 110.16 |
| concept lookup (`cuisem_db.get`) | 2.3% | 2.77 |
| rescoring (`get_similarity`) | 1.1% | 1.28 |
| other Python in `_get_all_matches` | 1.3% | 1.54 |
| timer cost inside `_get_all_matches` | 0.2% | 0.22 |
| selection (`_select_terms`) | 0.9% | 1.03 |
| rest of `_match` | 0.1% | 0.14 |

Per call (count, then median, p90, p99, max and mean, then the total per document):

| quantity | calls | median | p90 | p99 | max | mean | per document |
|---|---:|---:|---:|---:|---:|---:|---:|
| SimString search (µs) | 28840 | 71.6 | 522 | 1.27e+03 | 4.22e+03 | 191 | 1.102e+05 |
| candidates per search | 28840 | 0 | 2 | 4 | 110 | 0.432 | 249.3 |
| concept rows per candidate | 12464 | 1 | 4 | 8 | 90 | 1.98 | 493.9 |
| concept lookup (µs) | 12464 | 8.3 | 17.8 | 39.6 | 2.93e+03 | 11.1 | 2771 |
| rescoring (µs) | 12464 | 4.6 | 7.1 | 12.2 | 288 | 5.12 | 1277 |

#### QuickUMLS, Jaccard 0.9 (50 first MedMentions abstracts)

50 documents, 40.3 ms per document with timers (877 timed calls per document), 107.7 groups per document.

| step | share of `_match` | ms per document |
|---|---:|---:|
| span generation (`_make_ngrams`) | 6.5% | 2.61 |
| SimString search (`ss_db.get`) | 82.3% | 33.16 |
| concept lookup (`cuisem_db.get`) | 4.1% | 1.64 |
| rescoring (`get_similarity`) | 1.7% | 0.70 |
| other Python in `_get_all_matches` | 2.5% | 1.00 |
| timer cost inside `_get_all_matches` | 0.4% | 0.18 |
| selection (`_select_terms`) | 2.3% | 0.91 |
| rest of `_match` | 0.2% | 0.09 |

Per call (count, then median, p90, p99, max and mean, then the total per document):

| quantity | calls | median | p90 | p99 | max | mean | per document |
|---|---:|---:|---:|---:|---:|---:|---:|
| SimString search (µs) | 28840 | 34.2 | 126 | 289 | 3.21e+03 | 57.5 | 3.316e+04 |
| candidates per search | 28840 | 0 | 1 | 2 | 14 | 0.258 | 148.8 |
| concept rows per candidate | 7439 | 1 | 5 | 9 | 90 | 2.26 | 336.7 |
| concept lookup (µs) | 7439 | 8.8 | 16.9 | 44.7 | 232 | 11 | 1637 |
| rescoring (µs) | 7439 | 4.4 | 6.4 | 10.6 | 194 | 4.69 | 697.9 |

#### QuickUMLS, Jaccard 1.0 (50 first MedMentions abstracts)

50 documents, 20.5 ms per document with timers (855 timed calls per document), 107.5 groups per document.

| step | share of `_match` | ms per document |
|---|---:|---:|
| span generation (`_make_ngrams`) | 12.4% | 2.54 |
| SimString search (`ss_db.get`) | 69.6% | 14.26 |
| concept lookup (`cuisem_db.get`) | 6.2% | 1.27 |
| rescoring (`get_similarity`) | 2.7% | 0.55 |
| other Python in `_get_all_matches` | 3.6% | 0.73 |
| timer cost inside `_get_all_matches` | 0.8% | 0.17 |
| selection (`_select_terms`) | 4.3% | 0.88 |
| rest of `_match` | 0.3% | 0.07 |

Per call (count, then median, p90, p99, max and mean, then the total per document):

| quantity | calls | median | p90 | p99 | max | mean | per document |
|---|---:|---:|---:|---:|---:|---:|---:|
| SimString search (µs) | 28840 | 22.8 | 31.5 | 47.9 | 2.7e+03 | 24.7 | 1.426e+04 |
| candidates per search | 28840 | 0 | 1 | 1 | 1 | 0.239 | 137.7 |
| concept rows per candidate | 6884 | 2 | 5 | 9 | 90 | 2.35 | 323 |
| concept lookup (µs) | 6884 | 7.3 | 14.8 | 32.8 | 211 | 9.26 | 1275 |
| rescoring (µs) | 6884 | 3.6 | 5.3 | 9.1 | 1.34e+03 | 4.02 | 553.6 |

## Group mode in `nlp.pipe` (step 4)

`spacy_modes.py`: a blank English pipeline with only the component (Jaccard 0.7), `nlp.pipe` at batch size 1,000 (32 Docs per Rust call), one mode per process, after a warm-up on 20 other abstracts. The component's Rust call and its `_write` are timed; the rest is spaCy's.

### Pinned, 200 abstracts

#### ents mode (200 MedMentions abstracts after the first 20, batch size 1000)

speed_metal_oxide 0.0.1, spaCy 3.8.7, Python 3.11.9. 112.5 spans per document; 330 garbage collections during the run.

| part | ms per document | share |
|---|---:|---:|
| Rust call (`_match_token_arrays`, 7 calls) | 168.04 | 99.0% |
| writing to the Doc (`_write`) | 0.45 | 0.3% |
| spaCy: tokenizer and nlp.pipe | 1.22 | 0.7% |
| total | 169.71 | 100.0% |

#### group mode (200 MedMentions abstracts after the first 20, batch size 1000)

speed_metal_oxide 0.0.1, spaCy 3.8.7, Python 3.11.9. 439.6 spans per document; 556 garbage collections during the run.

| part | ms per document | share |
|---|---:|---:|
| Rust call (`_match_token_arrays`, 7 calls) | 166.98 | 98.5% |
| writing to the Doc (`_write`) | 1.23 | 0.7% |
| spaCy: tokenizer and nlp.pipe | 1.23 | 0.7% |
| total | 169.44 | 100.0% |

py-spy samples of the same two runs (Python stacks, 250 Hz, warm-up excluded): the Rust call is 98.9% of the samples in ents mode and 99.1% in group mode; `_write` 0.5% and 0.6%; spaCy 0.4% and 0.2%.

### Not pinned, 2,000 abstracts

The first run of step 4, before pinning; another measurement (a profile recording) ran on other cores during part of the group-mode run.

#### ents mode (2000 MedMentions abstracts after the first 20, batch size 1000)

speed_metal_oxide 0.0.1, spaCy 3.8.7, Python 3.11.9. 115.8 spans per document; 3485 garbage collections during the run.

| part | ms per document | share |
|---|---:|---:|
| Rust call (`_match_token_arrays`, 63 calls) | 163.67 | 99.1% |
| writing to the Doc (`_write`) | 0.48 | 0.3% |
| spaCy: tokenizer and nlp.pipe | 1.02 | 0.6% |
| total | 165.17 | 100.0% |

ms per document in each block of 100 documents, total and Rust call:

| documents | total | Rust call |
|---|---:|---:|
| 1 to 100 | 253.5 | 250.8 |
| 101 to 200 | 169.2 | 167.5 |
| 201 to 300 | 209.1 | 207.2 |
| 301 to 400 | 187.6 | 185.8 |
| 401 to 500 | 145.3 | 144.0 |
| 501 to 600 | 158.3 | 156.8 |
| 601 to 700 | 151.7 | 150.4 |
| 701 to 800 | 149.9 | 148.6 |
| 801 to 900 | 211.6 | 209.9 |
| 901 to 1000 | 149.2 | 147.7 |
| 1001 to 1100 | 159.1 | 157.8 |
| 1101 to 1200 | 153.6 | 152.3 |
| 1201 to 1300 | 151.2 | 149.9 |
| 1301 to 1400 | 148.1 | 146.8 |
| 1401 to 1500 | 144.0 | 142.5 |
| 1501 to 1600 | 151.3 | 150.0 |
| 1601 to 1700 | 200.7 | 199.0 |
| 1701 to 1800 | 143.5 | 142.3 |
| 1801 to 1900 | 146.4 | 145.2 |
| 1901 to 2000 | 120.0 | 119.0 |

#### group mode (2000 MedMentions abstracts after the first 20, batch size 1000)

speed_metal_oxide 0.0.1, spaCy 3.8.7, Python 3.11.9. 460.9 spans per document; 5833 garbage collections during the run.

| part | ms per document | share |
|---|---:|---:|
| Rust call (`_match_token_arrays`, 63 calls) | 162.03 | 98.7% |
| writing to the Doc (`_write`) | 1.24 | 0.8% |
| spaCy: tokenizer and nlp.pipe | 0.97 | 0.6% |
| total | 164.24 | 100.0% |

ms per document in each block of 100 documents, total and Rust call:

| documents | total | Rust call |
|---|---:|---:|
| 1 to 100 | 206.7 | 203.9 |
| 101 to 200 | 131.9 | 130.0 |
| 201 to 300 | 141.7 | 139.7 |
| 301 to 400 | 146.3 | 144.3 |
| 401 to 500 | 144.1 | 142.1 |
| 501 to 600 | 157.2 | 155.2 |
| 601 to 700 | 150.0 | 147.9 |
| 701 to 800 | 147.4 | 145.3 |
| 801 to 900 | 208.8 | 206.0 |
| 901 to 1000 | 150.0 | 148.0 |
| 1001 to 1100 | 159.1 | 157.1 |
| 1101 to 1200 | 154.5 | 152.4 |
| 1201 to 1300 | 153.8 | 151.6 |
| 1301 to 1400 | 171.6 | 169.2 |
| 1401 to 1500 | 175.8 | 173.4 |
| 1501 to 1600 | 186.8 | 184.5 |
| 1601 to 1700 | 204.1 | 201.2 |
| 1701 to 1800 | 179.3 | 176.9 |
| 1801 to 1900 | 174.3 | 172.0 |
| 1901 to 2000 | 141.5 | 139.9 |
