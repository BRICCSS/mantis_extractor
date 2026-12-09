### QuickUMLS comparison, synthetic 100,000 terms

QuickUMLS: install 11.1 s, index 87 MiB on disk, load 0.25 s, resident +11 MiB, private +11 MiB
| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | abstract | 50 | 22.5 | 59.0 | 42.92 | 0.1 | 28.5 |
| QuickUMLS _match | long | 4 | 310.5 | 380.3 | 3.09 | 1.2 | 369.4 |
QuickUMLS after matching: resident 208 MiB, private 920 MiB
Speed Metal Oxide: build 1.1 s, index 34 MiB on disk, open 0.2 ms, resident +0 MiB, private +0 MiB
| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | abstract | 50 | 5.6 | 10.8 | 162.90 | 0.1 |
| Speed Metal Oxide match | long | 4 | 66.6 | 86.3 | 14.27 | 2.0 |
Speed Metal Oxide after matching: resident 113 MiB, private 93 MiB

### QuickUMLS comparison, synthetic 1,000,000 terms

QuickUMLS: install 107.3 s, index 628 MiB on disk, load 0.12 s, resident +93 MiB, private +93 MiB
| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc | spaCy ms/doc |
|---|---|---:|---:|---:|---:|---:|---:|
| QuickUMLS _match | abstract | 50 | 28.5 | 95.4 | 33.37 | 3.0 | 30.8 |
| QuickUMLS _match | long | 4 | 397.6 | 465.1 | 2.51 | 32.2 | 380.9 |
QuickUMLS after matching: resident 380 MiB, private 1008 MiB
Speed Metal Oxide: build 12.3 s, index 268 MiB on disk, open 0.3 ms, resident +0 MiB, private +1 MiB
| Engine | Length | Docs | p50 ms | p99 ms | Documents/s | Groups per doc |
|---|---|---:|---:|---:|---:|---:|
| Speed Metal Oxide match | abstract | 50 | 6.9 | 14.4 | 139.80 | 4.6 |
| Speed Metal Oxide match | long | 4 | 95.4 | 104.8 | 10.73 | 58.5 |
Speed Metal Oxide after matching: resident 135 MiB, private 95 MiB

### Why the group counts differ (1,000,000 terms, 50 abstracts)

The engines differ only in tokenization. Given the same spaCy tokens (saved in the M3 format and replayed with `crates/cli/examples/match_tokens.rs`), Speed Metal Oxide returns exactly QuickUMLS's 150 groups, with the strict and the upstream invalid-middle rule alike. With the Python API's built-in tokenizer it returns 231: the same 150 plus 81 single-word groups, 79 of them a sentence-initial "The", one "For" and one "six". The synthetic vocabulary happens to contain the pseudo-words "the" and "for" as terms. spaCy tags "The" and "For" as DET and ADP, which the span rules exclude (reference §5), and marks "six" as a number. The built-in tokenizer supplies no POS tags and marks only digits as numbers, and the stopword check is case-sensitive (reference §5a), so "The" is a valid one-word span that matches "the" exactly.

For the timing comparison this means the built-in tokenizer excludes no token for its POS, so Speed Metal Oxide considered at least the windows QuickUMLS did, plus more. Its measured speed-up is not inflated by doing less work.
