# X3 proposal: trade index size for matching speed

Status: proposal, accepted 2026-12-18. A scratch prototype was measured; no library code changed. The experiments under [Next experiments](#next-experiments) haven't been run; they are now task [X3](../tasks/X3-prefix-signature.md).

Prototype: [tools/retrieval-eval/x3-prefix-signature.patch](../../tools/retrieval-eval/x3-prefix-signature.patch).

Question from the maintainer: earlier results show speed varying with the threshold and document length. Does that point to an improvement, and could more memory buy more speed?

## Summary

- **Yes.** A prefix filter with 64-bit signatures matched 7.3× faster than the current retriever at Jaccard 0.9 and 13.9× faster at 0.7, with identical match groups.
- **Document length isn't a cost problem for Speed Metal Oxide.** Its time grows in proportion to length or close to it. The speedup over QuickUMLS grows with length because QuickUMLS slows down.
- **The threshold is a real cost.** It comes from postings that are merged, checked and discarded, not from final candidates.
- **The price is a larger index:** an estimated 0.5 to 1.4 GiB on top of today's 1.9 GiB, depending on the lowest threshold it serves.

## What the earlier results show

**Length.** Computed from the saved X2 runs: the exponent e in time ∝ tokens^e, fitted over the documents of each cell.

| Cell | Engine | 0.7 | 0.9 | 1.0 |
|---|---|---:|---:|---:|
| B: radiology reports | Speed Metal Oxide | 1.14 | 1.08 | 1.03 |
| B: radiology reports | QuickUMLS | 1.16 | 1.24 | 1.30 |
| C: discharge summaries | Speed Metal Oxide | 1.01 | 0.98 | 0.95 |
| C: discharge summaries | QuickUMLS | 1.34 | 1.65 | 1.72 |

An exponent of 1 means constant cost per token. Cell A (abstracts) gives 0.78–0.83 for Speed Metal Oxide, over a narrow range of lengths.

**Threshold.** From [M8b](M8b-umls-profiling.md), per span at 0.7: 14,628 postings merged to find 0.94 candidates. Rescoring and building entries took 1.3% of matching time. At 0.9, 996 postings are merged for 0.25 candidates.

**Already settled, not repeated here:** short-list merging, term-size pruning and buffer reuse ([tuning](cpmerge-retrieval-tuning.md)), linear scans on dense lists ([M8c](M8c-dense-list-scan.md)), Faerie (D13), and a cache within one document ([M8c](M8c-retrieval-measurements.md)).

## The idea

1. **Prefix filter on both sides.** Order all trigrams from rarest to most common. If a query X and a term Y share at least τ trigrams, then the rarest |X| − τ + 1 of X and the rarest |Y| − τ + 1 of Y share at least one. CPMerge already limits the query side. Storing each trigram's position within its term limits the term side too.
2. **Signature.** Each term gets 64 bits, one set per trigram (rank mod 64). The bits that differ between two signatures give a lower bound on how many trigrams differ, so a cheap XOR and bit count rejects most postings without losing a match.
3. **Full check** of the few that remain.

Both filters are exact, as D13 requires.

## Prototype results

UMLS 2026AB (8,463,997 terms, 341,988,166 postings), first 50 MedMentions abstracts, Rust API, one thread pinned to logical CPU 2 of the i9-12900K, M8c's stopwords, default options. Each process ran one untimed pass, then two timed ones.

Median ms per abstract (timed passes; speedup over the current retriever):

| Jaccard | Current (10) | Signature per term (4) | Signature beside each posting (8) |
|---:|---:|---:|---:|
| 0.7 | 134.28 | 33.16 (4.0×) | 9.69 (13.9×) |
| 0.8 | 49.41 | 11.21 (4.4×) | 4.34 (11.4×) |
| 0.9 | 14.28 | 3.31 (4.3×) | 1.96 (7.3×) |
| 1.0 | 5.37 | 1.52 (3.5×) | 1.25 (4.3×) |

- **Both variants include faster trigram lookup:** packed integer keys and a hash table instead of strings and binary search. Without it, the per-term variant takes 5.76 ms at 0.9 and 3.74 ms at 1.0.
- **The signature is essential.** The prefix filter alone takes 194.87 ms at 0.7, slower than today, and 11.18 ms at 0.9.
- **Work per span** at 0.7, 0.8, 0.9 and 1.0: 4,593, 1,271, 200 and 17 postings read; 3.42, 0.60, 0.26 and 0.22 fully checked.
- **Some baseline passes were disturbed** by other programs (up to 32.09 ms at 0.9). They are included; the medians hide them. The quietest baseline pass at 0.9 was 13.04 ms.

**Other measures** (one timed pass):

| Measure | Threshold | Current | Signature beside each posting |
|---|---:|---:|---:|
| Dice | 0.9 | 36.9 | 3.5 |
| Dice | 0.7 | 517.2 | 122.0 |
| Cosine | 0.9 | 38.3 | 3.6 |
| Cosine | 0.7 | 584.7 | 163.9 |

**Overlap is unconfirmed.** Both versions hit a 90-second limit on 5 abstracts, so neither speed nor results were compared. It should stay on CPMerge.

**Correctness so far:** the digest of the complete ordered match groups equals the current retriever's at every Jaccard, Dice and Cosine setting above. The exhaustive oracle hasn't been run on the prototype.

**Cache across documents** (Jaccard 0.9, 2,000 abstracts): the hit rate reached 41% with 776,445 stored queries. On top of the filter, time fell by about 30% (2.5 to 1.8 ms in the last 500 abstracts). It grows without limit and keeps input text in memory, so it isn't proposed.

## Index size

An index that serves thresholds from a floor upward needs only part of the postings. These sizes are **estimates** for Jaccard: the counts are measured, at 14 bytes per posting (term ID 4, position 2, signature 8).

| Floor | Postings kept | Signature beside each posting | Signature per term |
|---:|---:|---:|---:|
| 0.7 | 31.4% | 1,432 MiB | about 680 MiB |
| 0.8 | 21.5% | 981 MiB | about 490 MiB |
| 0.9 | 11.3% | 518 MiB | about 290 MiB |

The prototype itself keeps every posting and a 1,305 MiB list of each term's trigrams for the full check, all in private memory. The estimates assume the full check reads the term's text instead, which hasn't been built. Dice and Cosine need more postings than Jaccard at the same threshold, so a floor has to be defined per measure.

## Next experiments

The maintainer accepted the extra index size (2026-12-18) and asked for more measurements before choosing the floor.

1. **Floor: 0.7, 0.8 or 0.9.** Build the prototype cut to each floor. Measure real size, build time, and speed at 0.7, 0.8, 0.9 and 1.0, with CPMerge below the floor.
   - *Expectation:* a lower floor costs disk but little speed at 0.9, because postings are sorted by position and a 0.9 query reads the same ones either way.
   - *Proposed rule:* choose 0.7 if speed at 0.9 is within 10% of the 0.9 floor's. Otherwise choose the lowest floor that is.
2. **Full check from term text,** to drop the 1,305 MiB list. Dice and Cosine at 0.7 are the hard case: about 900 to 1,400 checks per span.
3. **Threads:** 1, 8 and 24. The filter reads memory faster, so it may scale differently.
4. **Memory-mapped data,** with private and resident memory per process, and the first match on a cold cache.
5. **Clinical notes:** X2's cells B and C, in the existing MIMIC harness, aggregates only.
6. **Exactness:** the oracle tests for all four measures, including thresholds exactly at attainable scores.

**Continue to library work only if** the results stay identical and matching is at least 3× faster at 0.9 on abstracts and on both MIMIC cells, at 1, 8 and 24 threads.

## Experiment or milestone

**An experiment first, then a milestone.** The X series is for measurements that change no library code and that the release doesn't wait for, which fits the six steps above. If they pass, the library work should be its own milestone, because it changes the core and two decisions:

- **D13** keeps CPMerge as the only retriever and says the index format doesn't change for retrieval.
- **D4** defines the file format. The new data would be optional sections, and existing indexes would need a rebuild to gain the speed.

Faster trigram lookup needs no format change, so it goes first, as Part A of the X3 task.

**Expected effect on pipelines** (estimates, at 0.9): about 1.3× for the `en_core_web_sm` pipeline on abstracts, where matching is a small share of the time, and up to about 3× in X1's MIMIC setup, where the component took 81% of worker time.

## Reproduction

From the repository root in PowerShell, with the M10a index, MedMentions and `target/m8c/stopwords.txt` in place. The index was built by version 0.0.1 and the library opens only its own version's files, so the copy is relabeled. The file layout is the same in both.

```powershell
$out = 'target/x3'
$tree = "$out/source"
New-Item -Force -ItemType Directory $tree | Out-Null
git archive --format=zip --output="$out/source.zip" c5ec71b Cargo.toml Cargo.lock rust-toolchain.toml crates tools/retrieval-eval
Expand-Archive "$out/source.zip" $tree
git apply --directory=$tree tools/retrieval-eval/x3-prefix-signature.patch
$toml = Join-Path $PWD "$tree/Cargo.toml"
[IO.File]::WriteAllText($toml, [IO.File]::ReadAllText($toml).Replace('version = "0.0.2"', 'version = "0.0.1"'))
$env:CARGO_TARGET_DIR = Join-Path $PWD "$out/build"
cargo build --offline --release --manifest-path "$tree/tools/retrieval-eval/Cargo.toml" --bin proto
cmd /d /c "start /b /wait /affinity 4 target\x3\build\release\proto.exe 2 1 0 50 50 3 jaccard 0.7 0.8 0.9 1.0"
```

Arguments: mode (0 current, 1 signature per term, 2 signature beside each posting, 3 prefix filter only), fast trigram lookup (0 or 1; no effect in mode 0), cache (0 or 1), documents, documents per reported block, passes, measure, thresholds. Discard pass 0. Building the prototype's data takes about 20 seconds and several GB of memory per process.

## Decisions (maintainer, 2026-12-18)

1. The experiments become a task file: [X3](../tasks/X3-prefix-signature.md).
2. The rule for choosing the floor stands: 0.7 if speed at 0.9 is within 10% of the 0.9 floor's.
3. Faster trigram lookup goes ahead in the same task, as a separate part with its own commit.
4. If the filter generalizes, the existing benchmarks can be repeated with it.
5. In the library, the extra index data will be a build option, on by default. An index built without it is smaller and matches with CPMerge, with the same results. That path needs only light testing.
