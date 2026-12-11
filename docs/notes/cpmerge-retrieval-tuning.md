# CPMerge retrieval tuning

**Status:** Complete. M8b's first follow-up question is settled for this pass. It covered short-list merging, term-size pruning and buffer reuse. Changing trigram representation, caching gram lookups, tuning long-list probes and caching repeated queries remain optional ideas for future profiling.

## Changes

- For up to eight short posting lists, merge ascending term IDs and count hits directly. With one list, each ID starts with one hit. Larger sets of lists use the previous sort strategy to bound the cost of repeatedly copying partial merges. Eight is an implementation choice.
- Binary-search the index's distinct term sizes using the highest score attainable at each size. The comparisons use the same floating-point score function as retrieval. Overlap considers every size because containment can achieve a score of one at any size.
- Each source reuses posting-list cursors' storage, slice storage and merge buffers across spans in one matching call. Each query resets its cursors. The retriever still returns an owned vector of term IDs.

## Measurements

Baseline revision `8e0994b`. Both builds used the same release-mode harness, the file-backed English UMLS 2026AB index, the first 50 MedMentions titles and abstracts joined as in M8b, QuickUMLS stopwords, and default matcher options apart from the Jaccard threshold. Runs used one thread pinned to logical CPU 2 on the i9-12900K. Each process warmed up on all 50 documents at each threshold, then timed complete passes for at least three seconds and at least two passes. Hashing the full ordered match groups took place outside the timed interval.

Time per abstract in milliseconds, averaged over two processes per build. Run order was baseline, tuned, tuned, baseline.

| Jaccard threshold | Baseline | Tuned | Speedup |
|---:|---:|---:|---:|
| 0.7 | 164.38 | 138.11 | 1.19× |
| 0.8 | 62.93 | 48.19 | 1.31× |
| 0.9 | 18.06 | 13.52 | 1.34× |
| 1.0 | 6.71 | 5.18 | 1.30× |

During development, a single run of the pairwise merge alone took 138.7 ms per abstract at 0.7. Adding size pruning took 135.6 ms, and reusing buffers took 134.5 ms. At 1.0 the same builds took 8.9, 5.5 and 5.4 ms. These exploratory runs preceded the eight-list cutoff and varied more than the buffer-reuse difference. The repeated comparison above measures the combined change.

## Correctness

The baseline and tuned builds produced identical digests of the complete ordered match groups at all four thresholds. The exhaustive oracle checks ordered candidate IDs on 178,560 seeded cases across Jaccard, Dice, Cosine and Overlap. The randomized test now reuses one retriever per vocabulary across queries. A separate sparse-size regression checks cutoff scores and the adjacent floating-point thresholds above and below them. All nine repository checks passed, as did the release tests for concurrent matching, concurrent reload and several processes opening the same index.
