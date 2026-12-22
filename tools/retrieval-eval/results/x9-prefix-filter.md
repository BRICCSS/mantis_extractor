# The prefix filter's share of one-core speed (X9)

Mantis Extractor with the prefix filter (the default, **Automatic**) against **CPMerge** alone, on the same index, on one pinned core. Task: [X9](../../../docs/tasks/X9-prefix-filter-speed.md). Notes: [X9-prefix-filter-speed.md](../../../docs/notes/X9-prefix-filter-speed.md). Aggregate numbers only.

- **Code:** commit `db2a05c` plus X9 Part A's changes to `tools/retrieval-eval`, not committed at run time (SHA-256 of `git diff`: `fabe1df241133d3a…`); no library code changed since `b5c2c11`. Binary `tools/retrieval-eval/target/release/retrieval-eval.exe`, SHA-256 `3894300a4ea52080…`, rustc 1.100.1. Rust API, no Python.
- **Index:** `target/m10a/mantis/umls-2026AB.mantis`, built at `dd71e2f` with the default settings: `prefix_filter` true, 8,463,997 terms, 3,549,700 concepts, data file 3,655,193,724 bytes (3,486 MiB), SHA-256 `77452413327c658e…`. Both variants open this same file; CPMerge is `Matcher::with_retrieval(RetrievalAlgorithm::CpMerge)`.
- **Vocabulary:** UMLS 2026AB, English, lowercased.
- **Text:** all 4,392 MedMentions documents (title and abstract joined by a space), `corpus_pubtator.txt` at MedMentions commit `14578232`, SHA-256 `94edc44763e191ac…`.
- **Options:** the library's defaults, Jaccard 0.9.
- **Machine:** Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro (build 26300.10251). Each run pinned to logical CPU 2 (mask 0x4), a performance core, with `cmd /c start "" /b /wait /affinity 4`. CPU load 5% or less before each run.
- **Date:** 2026-12-22, 19:42–19:56 UTC.
- **Order:** ten processes, one variant each, in an order drawn with Python's `random.Random("20261222-x9").shuffle` on five of each: automatic, automatic, cpmerge, cpmerge, automatic, cpmerge, automatic, automatic, cpmerge, cpmerge.
- **Command,** run `n` with variant `v`:

  ```
  cmd /c start "" /b /wait /affinity 4 tools\retrieval-eval\target\release\retrieval-eval.exe threads --index target/m10a/mantis/umls-2026AB.mantis --medmentions tools/medmentions/data/full/data/corpus_pubtator.txt --label "UMLS 2026AB English" --max 1 --threshold 0.9 --abstracts 4392 --retrieval v --out target/x9/run-n-v.md
  ```

Each run opens the index, matches every document once untimed, then times one thread matching every document once. Per-run values: [x9-prefix-filter.csv](x9-prefix-filter.csv).

## One thread, Jaccard 0.9

| Retriever | Median documents/s | Median ms per document | Range, documents/s | Range |
|---|---:|---:|---:|---:|
| Automatic (prefix filter) | 484.0 | 2.07 | 470.6–493.9 | 4.8% |
| CPMerge alone | 74.7 | 13.39 | 69.6–75.6 | 8.0% |

**The prefix filter makes one-core matching 6.48× as fast** (median over median). The slowest Automatic run against the fastest CPMerge run gives 6.23×, and the fastest against the slowest 7.10×.

**Same matches:** all ten runs give the same digest (`10628546538909602629`). The digest hashes every document's match groups in order, so the two variants return the same matches on every document, up to a 64-bit hash collision.

## Limits

These are Rust API times on MedMentions abstracts at one threshold, not threshold-speed's per-document protocol (X2, M11), so they aren't directly comparable with those times; the ratio is the result. The timed pass includes hashing each result into the digest, for both variants, so the ratio slightly understates the filter's gain. MIMIC-IV, the other thresholds and QuickUMLS are left for a later full run (the task's "Later" section). The earlier figure, from 50 abstracts with threads not pinned, is in [m11.md](m11.md#threads): 59 and 292 documents/s, 4.9×.
