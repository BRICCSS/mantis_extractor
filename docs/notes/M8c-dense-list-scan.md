# M8c follow-up. Linear scanning on dense posting lists

**Keep galloping search.** At Jaccard 0.7 the scan increased mean matching time from 137.28 to 146.50 ms per abstract (+9.22 ms, +6.7%). It was slower in all four paired comparisons, by 11.13, 9.44, 10.21 and 6.11 ms per abstract respectively. Even the fastest timed scan pass (144.21 ms) took longer than the slowest baseline pass (141.14 ms). The prototype is retained as a [benchmark patch](../../tools/retrieval-eval/m8c-dense-scan.patch).

## Experiment

The baseline at `be806ce` uses a galloping search for every longer posting list. The prototype selects a forward linear scan once per list when the number of entering candidates is at least one quarter of the list length. Both candidates and postings are sorted by term ID. The scan holds the current posting until a candidate passes it, then advances to the next posting at or above that candidate. Sparser lists keep the existing galloping search. The cutoff was fixed from [M8c's probe measurements](M8c-retrieval-measurements.md) before timing.

Both binaries used the same release harness, compiler, English UMLS 2026AB index, QuickUMLS stopwords and first 50 MedMentions documents as M8c. Each process ran on logical CPU 2 of the i9-12900K. It warmed up on all 50 documents, then timed two complete passes. Each pass hashed the full ordered match groups outside the matching interval. All builds completed before timing began.

At Jaccard 0.7 the process order was baseline/scan, scan/baseline, scan/baseline, baseline/scan. This gives four adjacent comparisons with both run orders represented equally. At each higher threshold we used the first two pairs as a regression check. Each timing is for the complete Rust matching call, including tokenization, retrieval, rescoring and match selection.

## Results

| Jaccard | Baseline ms/abstract | Scan ms/abstract | Increase | Ordered-group digest (both builds) |
|---:|---:|---:|---:|---|
| 0.7 | 137.28 | 146.50 | 6.7% | `74642020cb516fc0` |
| 0.8 | 48.96 | 53.82 | 9.9% | `d2fa249df6350cb1` |
| 0.9 | 13.57 | 14.54 | 7.1% | `73ec39baa878825b` |
| 1.0 | 5.25 | 5.47 | 4.2% | `d7075353fe8cb1f3` |

All 60 passes, including warm-ups, produced the same digest as the baseline at their respective threshold. The prototype also passed the release-mode retrieval tests against exhaustive search and the seeded oracle across all four similarity measures.

M8c found that 79% of dense-list probes left the cursor in place. Galloping search already handles those probes with an early return. The 49 ms per abstract previously measured on dense lists included hit counting and pruning as well as cursor advancement. The timings here measure the combined effect of the prototype.

## Reproduction

Use the inputs and PowerShell source-copy setup in the [M8c reproduction instructions](M8c-retrieval-measurements.md#reproduction). Start from baseline revision `be806ce`. Use a fresh build directory and keep the initial patch exclusions for `extractor.rs` and `retrieve.rs` for both binaries. The harness reads its stopwords from `target/m8c/stopwords.txt`.

To replay all four thresholds, give the scratch copy of the M8c benchmark an optional argument. In its `MatchOptions` literal add:

```rust
threshold: std::env::args().nth(1).map_or(0.7, |s| s.parse().unwrap()),
```

Set `M8C_MODE=baseline` for both builds. Build the unmodified core first and save the binary as `target/m8c-dense/baseline.exe`. Apply the prototype to the same scratch source tree with `git apply --directory=$tree tools/retrieval-eval/m8c-dense-scan.patch`. Build again and save the binary as `target/m8c-dense/scan.exe`. From the repository root, run each binary in the process order above, passing the threshold as the last argument:

```powershell
cmd /d /c "start /b /wait /affinity 4 target\m8c-dense\baseline.exe 0.7"
cmd /d /c "start /b /wait /affinity 4 target\m8c-dense\scan.exe 0.7"
```
