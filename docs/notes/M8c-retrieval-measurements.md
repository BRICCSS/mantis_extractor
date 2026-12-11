# M8c. Long-list probes and repeated retrievals

## Decision

Try a forward linear scan on dense posting lists as the next experiment. At Jaccard 0.7, long-list probing took 65.1 ms per abstract, or 45.8% of total matching time. Lists with at least one entering candidate per four postings handled 93.9% of probes. Timing just the candidate-retention pass on those lists put the cost at 49.0 ms per abstract. That is the time available to improve, including candidate compaction and hit counting. Most probes already return immediately at the current cursor, so only a fraction of that time could be saved.

Use the candidate count and list length already available before each pass to select the scan once per list. Preserve the current early return and galloping search on sparse lists. Compare the prototype with the uninstrumented matcher, including its ordered-output digest. Extra comparisons on a long jump, or an extra branch on every stationary probe, could erase a gain.

A per-document candidate cache has a smaller ceiling on this workload. Repeated queries consumed 6.47 ms per abstract before paying for cache lookups, key storage or retained candidate vectors. For the migration guide, these measurements describe a single-threaded Rust matcher workload. Total spaCy pipeline latency still comes from the [pipeline measurements](M8b-umls-profiling.md).

## Workload and verification

Revision `bccb5e228b17518f372b9e597f613cfa19f25119`, Rust 1.100.1, release build of the file-backed matcher on the M8b Windows i9-12900K machine. Each process ran on logical CPU 2 (affinity mask 4). The index was the existing English UMLS 2026AB index. Inputs were the first 50 MedMentions titles and abstracts in file order, joined with a space. Matching used the M8b QuickUMLS stopword list, Jaccard 0.7, window 5, minimum length 3, syntax-aware spans, best match and the revision's default entry order.

Each process warmed up on all 50 documents and then timed two complete passes. Each pass hashed the full ordered groups of all 50 documents outside the matching interval. Every pass, including warm-ups and counter runs, produced `74642020cb516fc0`. The two counting passes also produced identical cursor histograms and byte-identical tables of list lengths and entering candidates.

## Probing

| Build | Timed passes | Mean ms/abstract | Pass range | Difference from baseline mean |
|---|---:|---:|---:|---:|
| Uninstrumented | 6 | 140.05 | 137.44–141.83 | — |
| Time all longer-list loops | 4 | 142.23 | 137.94–148.01 | +1.6% |
| Time dense lists only | 4 | 138.69 | 137.86–139.44 | −1.0% |
| Classify queries and time retrieval | 4 | 141.56 | 137.68–144.87 | +1.1% |
| Count lists and cursor advances | 2 | 150.26 | 147.50–153.02 | +7.3% |

These differences estimate instrumentation overhead together with run-to-run variation. The dense timer's negative difference is within the baseline spread. A build overlapped the second all-probe process, so both of its timed passes were excluded and the process was repeated after the other runs. Each retained probe-timing pass spent 45.5–46.1% of matching time in the longer-list loop.

The probe timer surrounded the full longer-list loop for each query and term size with longer lists to check. This includes seeking, counting hits, compacting candidates and stopping when none survive. It excludes short-list merging and final scoring. A second build timed individual dense lists to bound the proposed experiment. A third build counted cursor movement separately from timing.

One pass visited 1,511,608 longer lists and made 499,923,097 probes. Across list visits, the median list length was 799 postings and the median entering candidate count was 22. The 90th percentiles were 2,077 and 894 respectively. The counting run recorded the exact pair of values for every visit, aggregated by frequency.

| Entering candidates / postings | List visits | Share of probes | Advance 0 | Advance 1–3 | Advance ≥16 |
|---|---:|---:|---:|---:|---:|
| ≥1/4 | 472,362 | 93.87% | 78.98% | 17.48% | 0.44% |
| ≥1/16 to <1/4 | 214,949 | 4.38% | 41.68% | 22.37% | 13.57% |
| ≥1/64 to <1/16 | 213,633 | 1.22% | 29.22% | 15.48% | 39.08% |
| <1/64 | 610,664 | 0.53% | 16.22% | 10.75% | 67.34% |

The last three columns use probes within that row as the denominator. Over all probes, cursor advances in posting entries were 0 (76.41%), 1 (12.46%), 2–3 (5.17%), 4–7 (2.65%), 8–15 (1.46%) and ≥16 (1.75%). Zero includes both a cursor already at the first suitable posting and a cursor already at the end of the list.

## Repeated queries

The repeat timer surrounded only the retrieval call, after classification and before rescoring and group construction. A document-local set used the normalized query string as its key and was cleared at every document boundary, including the first document of each new pass.

| Query occurrence | Calls per 50 documents | Share of calls | Retrieval ms/abstract |
|---|---:|---:|---:|
| First in document | 27,139 | 85.11% | 131.90 |
| Repeat in document | 4,749 | 14.89% | 6.47 |

Repeats took 4.67% of retrieval time and 4.57% of total matching time in the same timed passes. The difference between call share and time share matters because a cache can save at most the cost of retrieving those repeats.

## Reproduction

The [measurement patch](../../tools/retrieval-eval/m8c.patch) contains the harness and temporary observers. From the repository root in PowerShell, prepare a fresh source copy under the ignored output directory. Use the [M8b index, corpus and stopwords](../../tools/retrieval-eval/README.md#profiling-on-real-umls-m8b).

```powershell
$out = 'target/m8c'
$tree = "$out/source"
$patch = 'tools/retrieval-eval/m8c.patch'
New-Item -Force -ItemType Directory $out | Out-Null
git archive --format=zip --output="$out/source.zip" bccb5e2 Cargo.toml crates tools/retrieval-eval
Expand-Archive "$out/source.zip" $tree
$words = Get-Content -Raw target/m10a/stopwords.json | ConvertFrom-Json
[IO.File]::WriteAllLines((Join-Path $PWD "$out/stopwords.txt"), [string[]]$words)
$extractor = "$tree/crates/core/src/extractor.rs"
$retriever = "$tree/crates/core/src/retrieve.rs"
git apply --directory=$tree --exclude=$extractor --exclude=$retriever $patch
$env:CARGO_TARGET_DIR = Join-Path $PWD "$out/replay-build"
foreach ($mode in 'baseline', 'probe', 'repeat', 'count', 'dense') {
    if ($mode -eq 'probe') {
        git apply --directory=$tree --include=$extractor --include=$retriever $patch
        if ($LASTEXITCODE) { throw 'Could not apply measurement hooks' }
    }
    $env:M8C_MODE = $mode
    cargo build --offline --release --manifest-path "$tree/tools/retrieval-eval/Cargo.toml" --bin m8c
    if ($LASTEXITCODE) { throw 'Benchmark build failed' }
    Copy-Item "$env:CARGO_TARGET_DIR/release/m8c.exe" "$out/$mode.exe"
}
foreach ($mode in 'baseline','probe','repeat','count','repeat','baseline','dense','baseline','dense','probe') {
    cmd /d /c "start /b /wait /affinity 4 target\m8c\$mode.exe"
    if ($LASTEXITCODE) { throw 'Benchmark run failed' }
}
```

The baseline builds with the original matching and retrieval code. The other binaries select one observer at compile time. Discard pass 0. Divide per-pass nanoseconds by 50 million for milliseconds per abstract. For shares of matching time, divide by the corresponding observer's matching time. The count build writes `lists-1.csv` and `lists-2.csv` under `target/m8c` and prints probe counts in buckets of 0, 1, 2–3, 4–7 and successive powers of two.
