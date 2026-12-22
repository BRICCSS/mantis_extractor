# GeoNames benchmark, 2026-12-22

Produced by `tools/geonames/bench.py`. Aggregate numbers only.

A raw extraction pass, to measure speed and show the output. No place names are disambiguated: a match only means that the text contains a GeoNames name or, at 0.8, something like one. Many matches aren't places, above all in MedMentions; this is intentional. See tools/geonames/README.md.

- **Machine:** 12th Gen Intel(R) Core(TM) i9-12900K, 127.8 GiB RAM, Windows-11-10.0.26300-SP0
- **Affinity:** logical CPU 2 (mask 0x4)
- **Commit:** `436e26aced84573a98de1365ba3ec9ecac0f93f0`; rustc 1.100.1 (20ddd0171 2026-11-25)
- **Tool:** `tools/geonames/bench.py` SHA-256 `654ccd08765c2296…`, with uncommitted changes to the benchmark's tools
- **Repeats:** 5 timed passes per cell, in 5 rounds shuffled with seed 20261222
- **CLI:** `cargo build --release -p mantis-extractor-cli` (mantis-extractor 0.0.3)
- **Python extension:** mantis_extractor 0.0.3, uv sync (maturin PEP 517 backend, release profile); Python 3.13.5
- **Builds and run** (task X4b, Part B): the CLI (SHA-256 `c9d84f33e6e7bbe4…`) and the extension (`_core.pyd`, SHA-256 `7bb729f05788c37b…`) are X4 run 8's, built at `dd71e2f`; nothing under `crates/`, `python/` or the Cargo and lock files differs between it and `436e26a`. `bench.py` is X4b Part A's, not yet committed when this ran (SHA-256 in the Tool line). A fix made after the run, for passes the time limit stops at different documents, changes no figure here: every pass timed every document (docs/notes/X4b-geonames-pinned-repeats.md). Run on 2026-12-22 as `cmd /c start "" /b /wait /affinity 4 .venv\Scripts\python.exe tools/geonames/bench.py --no-cargo --thresholds 1.0,0.9,0.8 --repeats 5 --seed 20261222 --previous target/x4b/run8.json`, so builds and matching both ran on logical CPU 2. Every rebuilt index is byte for byte run 8's.
- **GeoNames:** downloaded (UTC) `allCountries.txt` 2026-12-22 (SHA-256 `d4b77ce6108b…`), `cities15000.txt` 2026-12-22 (SHA-256 `348432600721…`), `cities500.txt` 2026-12-22 (SHA-256 `36b83a4ee85f…`)
- **Synthetic text manifest:** SHA-256 `046dc513ea23dfcd4f5e5fd3199b9b94f44d57a182dea336c29d4db11e1c94f4`
- **Exclude list:** 138 names

## Builds (R7.2)

`build --mapping mappings/<vocabulary>.toml --source-name geonames`, release CLI. Wall time and peak memory from `tools/retrieval-eval/measure_command.py` (peak private is committed memory). The count check counts, in Python, the rows the mapping keeps.

| Vocabulary | Rows | Pass keep_if | Count check: concepts | Index: concepts | Terms | Build s | Peak working set MiB | Peak private MiB | Data file MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 34,301 | 34,301 | 34,301 | 34,301 | 39,223 | 0.2 | 37 | 39 | 7.5 |
| cities500 | 237,873 | 237,873 | 237,873 | 237,873 | 244,681 | 1.5 | 194 | 206 | 40.5 |
| allCountries | 13,485,520 | 13,485,520 | 13,485,520 | 13,485,520 | 10,180,721 | 207.0 | 8,941 | 9,905 | 1,958.4 |
| allCountries-PA | 13,485,520 | 5,779,691 | 5,779,691 | 5,779,691 | 4,078,360 | 56.4 | 3,842 | 3,958 | 695.6 |

## Texts

| Text | Documents | Characters | MB (UTF-8, 10^6 bytes) |
|---|---:|---:|---:|
| GeoVirus: each article's text (annotations ignored) | 229 | 385,316 | 0.39 |
| synthetic, from cities500.txt (seed 1, 1000 documents of 200 words) | 1,000 | 1,152,403 | 1.16 |
| MedMentions full, first 1000 titles and abstracts | 1,000 | 1,591,570 | 1.59 |

## Matching (R5.4, R7.3)

Python `Extractor` with one `Source` over the index opened trusted (`Vocabulary.open`), Jaccard, other options default (window 5, best match). One thread, one call per document, after one untimed pass over the same documents (warm cache). p50 and p99 are per document. Each loop stops after 600 s; a stopped loop is marked. Groups and entries are counted again after dropping entries whose `term` is in `exclude.txt` (a group with no entries left is dropped).

Each cell is timed 5 times. Every cell's untimed pass comes first; then 5 rounds each time every cell once, in an order shuffled with seed 20261222 (`rounds` in the JSON). `s`, `Docs/s` and `MB/s` are medians of the 5 passes and `Range` is the lowest and highest docs/s; p50 and p99 are over every timed document of every pass. Every pass of every cell gave the same matches.

Open (trusted, first open in the process, warm page cache): cities15000 0.8 ms, cities500 0.9 ms, allCountries 4.0 ms, allCountries-PA 3.1 ms.

### GeoVirus: each article's text (annotations ignored)

| Vocabulary | Threshold | Documents | s | Docs/s | Range | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 229 | 0.14 | 1,627 | 1,609–1,633 | 2.74 | 0.50 | 2.85 | 1,011 | 1,586 | 9 | 959 | 1,525 |
| cities15000 | 0.9 | 229 | 0.15 | 1,523 | 1,502–1,535 | 2.56 | 0.54 | 3.04 | 1,011 | 1,586 | 9 | 959 | 1,525 |
| cities15000 | 0.8 | 229 | 0.17 | 1,320 | 1,280–1,339 | 2.22 | 0.62 | 3.43 | 1,112 | 1,807 | 10 | 1,065 | 1,739 |
| cities500 | 1.0 | 229 | 0.15 | 1,552 | 1,535–1,595 | 2.61 | 0.51 | 2.98 | 2,300 | 8,007 | 58 | 2,089 | 7,565 |
| cities500 | 0.9 | 229 | 0.16 | 1,413 | 1,327–1,418 | 2.38 | 0.57 | 3.36 | 2,301 | 8,008 | 58 | 2,090 | 7,566 |
| cities500 | 0.8 | 229 | 0.20 | 1,146 | 1,133–1,153 | 1.93 | 0.72 | 3.94 | 2,603 | 9,159 | 58 | 2,364 | 8,519 |
| allCountries | 1.0 | 229 | 0.31 | 733 | 699–741 | 1.23 | 1.02 | 8.09 | 6,121 | 114,575 | 3173 | 4,713 | 106,592 |
| allCountries | 0.9 | 229 | 0.37 | 626 | 579–628 | 1.05 | 1.21 | 9.14 | 6,126 | 114,600 | 3173 | 4,718 | 106,617 |
| allCountries | 0.8 | 229 | 0.55 | 414 | 391–418 | 0.70 | 1.94 | 12.55 | 7,042 | 130,840 | 3180 | 5,721 | 121,905 |
| allCountries-PA | 1.0 | 229 | 0.25 | 905 | 878–909 | 1.52 | 0.84 | 6.10 | 5,606 | 87,536 | 2478 | 4,129 | 81,708 |
| allCountries-PA | 0.9 | 229 | 0.29 | 792 | 782–810 | 1.33 | 0.96 | 6.83 | 5,615 | 87,548 | 2478 | 4,138 | 81,720 |
| allCountries-PA | 0.8 | 229 | 0.39 | 586 | 569–592 | 0.99 | 1.35 | 8.85 | 6,453 | 99,462 | 2485 | 4,986 | 92,503 |

### synthetic, from cities500.txt (seed 1, 1000 documents of 200 words)

| Vocabulary | Threshold | Documents | s | Docs/s | Range | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 1,000 | 0.50 | 2,006 | 1,934–2,009 | 2.33 | 0.48 | 0.83 | 7,843 | 11,409 | 9 | 7,699 | 11,259 |
| cities15000 | 0.9 | 1,000 | 0.53 | 1,870 | 1,862–1,877 | 2.17 | 0.52 | 0.86 | 7,895 | 11,468 | 9 | 7,751 | 11,318 |
| cities15000 | 0.8 | 1,000 | 0.62 | 1,613 | 1,609–1,646 | 1.87 | 0.60 | 0.95 | 8,367 | 12,374 | 10 | 8,227 | 12,220 |
| cities500 | 1.0 | 1,000 | 0.61 | 1,631 | 1,597–1,638 | 1.89 | 0.60 | 0.98 | 29,633 | 45,099 | 69 | 29,061 | 44,297 |
| cities500 | 0.9 | 1,000 | 0.68 | 1,468 | 1,464–1,478 | 1.71 | 0.66 | 1.06 | 29,863 | 45,473 | 69 | 29,291 | 44,671 |
| cities500 | 0.8 | 1,000 | 0.84 | 1,188 | 1,185–1,213 | 1.38 | 0.81 | 1.31 | 31,134 | 49,217 | 69 | 30,561 | 48,394 |
| allCountries | 1.0 | 1,000 | 2.07 | 483 | 451–486 | 0.56 | 1.74 | 5.55 | 39,754 | 549,197 | 3262 | 38,170 | 530,017 |
| allCountries | 0.9 | 1,000 | 2.27 | 441 | 433–444 | 0.51 | 1.92 | 5.77 | 39,895 | 551,411 | 3262 | 38,312 | 532,248 |
| allCountries | 0.8 | 1,000 | 3.12 | 321 | 316–322 | 0.37 | 2.62 | 8.37 | 41,332 | 608,455 | 3285 | 39,755 | 588,793 |
| allCountries-PA | 1.0 | 1,000 | 1.67 | 598 | 595–608 | 0.69 | 1.38 | 4.29 | 37,353 | 419,440 | 2624 | 35,832 | 407,506 |
| allCountries-PA | 0.9 | 1,000 | 1.78 | 561 | 557–564 | 0.65 | 1.51 | 4.40 | 37,506 | 420,771 | 2624 | 35,986 | 408,852 |
| allCountries-PA | 0.8 | 1,000 | 2.33 | 429 | 413–434 | 0.50 | 1.97 | 6.43 | 38,895 | 466,115 | 2646 | 37,380 | 453,851 |

### MedMentions full, first 1000 titles and abstracts

| Vocabulary | Threshold | Documents | s | Docs/s | Range | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 1,000 | 0.56 | 1,800 | 1,793–1,810 | 2.87 | 0.55 | 1.12 | 330 | 450 | 5 | 231 | 339 |
| cities15000 | 0.9 | 1,000 | 0.60 | 1,658 | 1,642–1,669 | 2.64 | 0.60 | 1.21 | 330 | 450 | 5 | 231 | 339 |
| cities15000 | 0.8 | 1,000 | 0.69 | 1,439 | 1,430–1,453 | 2.29 | 0.69 | 1.39 | 447 | 614 | 5 | 342 | 475 |
| cities500 | 1.0 | 1,000 | 0.55 | 1,828 | 1,774–1,838 | 2.91 | 0.54 | 1.11 | 1,208 | 2,588 | 25 | 820 | 1,905 |
| cities500 | 0.9 | 1,000 | 0.64 | 1,575 | 1,572–1,595 | 2.51 | 0.62 | 1.26 | 1,215 | 2,609 | 25 | 827 | 1,926 |
| cities500 | 0.8 | 1,000 | 0.78 | 1,279 | 1,271–1,283 | 2.04 | 0.77 | 1.57 | 1,714 | 3,610 | 25 | 1,178 | 2,591 |
| allCountries | 1.0 | 1,000 | 0.75 | 1,337 | 1,332–1,347 | 2.13 | 0.73 | 1.56 | 7,496 | 51,394 | 272 | 3,465 | 26,846 |
| allCountries | 0.9 | 1,000 | 0.96 | 1,043 | 1,033–1,048 | 1.66 | 0.94 | 1.97 | 7,498 | 51,455 | 272 | 3,474 | 26,907 |
| allCountries | 0.8 | 1,000 | 1.62 | 618 | 606–624 | 0.98 | 1.58 | 3.34 | 9,852 | 67,040 | 273 | 5,740 | 40,044 |
| allCountries-PA | 1.0 | 1,000 | 0.68 | 1,473 | 1,455–1,486 | 2.35 | 0.66 | 1.41 | 6,422 | 34,970 | 192 | 2,619 | 18,507 |
| allCountries-PA | 0.9 | 1,000 | 0.81 | 1,228 | 1,185–1,253 | 1.96 | 0.80 | 1.66 | 6,425 | 35,038 | 192 | 2,629 | 18,575 |
| allCountries-PA | 0.8 | 1,000 | 1.15 | 869 | 852–877 | 1.38 | 1.13 | 2.34 | 8,254 | 46,212 | 198 | 4,196 | 27,925 |

## Compared with the previous run

Previous run: commit `9ca1bb1`, 2026-12-21, 12th Gen Intel(R) Core(TM) i9-12900K, affinity not recorded, 1 timed pass per cell. Ratio is this run's median docs/s over the previous run's. Same matches compares groups, entries, the largest group and both after-exclude counts. Vocabularies are listed by term count; under each table, one line per threshold says whether docs/s falls as the term count grows.

### GeoVirus: each article's text (annotations ignored)

| Vocabulary | Threshold | Previous docs/s | Docs/s | Range | Ratio | Same matches |
|---|---:|---:|---:|---:|---:|---|
| cities15000 | 1.0 | 1,650 | 1,627 | 1,609–1,633 | 0.99 | yes |
| cities500 | 1.0 | 1,317 | 1,552 | 1,535–1,595 | 1.18 | yes |
| allCountries-PA | 1.0 | 908 | 905 | 878–909 | 1.00 | yes |
| allCountries | 1.0 | 716 | 733 | 699–741 | 1.02 | yes |
| cities15000 | 0.8 | 1,349 | 1,320 | 1,280–1,339 | 0.98 | yes |
| cities500 | 0.8 | 1,045 | 1,146 | 1,133–1,153 | 1.10 | yes |
| allCountries-PA | 0.8 | 597 | 586 | 569–592 | 0.98 | yes |
| allCountries | 0.8 | 413 | 414 | 391–418 | 1.00 | yes |

- At 1.0: this run falls steadily as the term count grows; the previous run falls steadily as the term count grows.
- At 0.9: this run falls steadily as the term count grows.
- At 0.8: this run falls steadily as the term count grows; the previous run falls steadily as the term count grows.

### synthetic, from cities500.txt (seed 1, 1000 documents of 200 words)

| Vocabulary | Threshold | Previous docs/s | Docs/s | Range | Ratio | Same matches |
|---|---:|---:|---:|---:|---:|---|
| cities15000 | 1.0 | 2,033 | 2,006 | 1,934–2,009 | 0.99 | yes |
| cities500 | 1.0 | 1,628 | 1,631 | 1,597–1,638 | 1.00 | yes |
| allCountries-PA | 1.0 | 610 | 598 | 595–608 | 0.98 | yes |
| allCountries | 1.0 | 486 | 483 | 451–486 | 0.99 | yes |
| cities15000 | 0.8 | 1,242 | 1,613 | 1,609–1,646 | 1.30 | yes |
| cities500 | 0.8 | 1,206 | 1,188 | 1,185–1,213 | 0.99 | yes |
| allCountries-PA | 0.8 | 337 | 429 | 413–434 | 1.27 | yes |
| allCountries | 0.8 | 325 | 321 | 316–322 | 0.99 | yes |

- At 1.0: this run falls steadily as the term count grows; the previous run falls steadily as the term count grows.
- At 0.9: this run falls steadily as the term count grows.
- At 0.8: this run falls steadily as the term count grows; the previous run falls steadily as the term count grows.

### MedMentions full, first 1000 titles and abstracts

| Vocabulary | Threshold | Previous docs/s | Docs/s | Range | Ratio | Same matches |
|---|---:|---:|---:|---:|---:|---|
| cities15000 | 1.0 | 1,501 | 1,800 | 1,793–1,810 | 1.20 | yes |
| cities500 | 1.0 | 1,837 | 1,828 | 1,774–1,838 | 1.00 | yes |
| allCountries-PA | 1.0 | 1,037 | 1,473 | 1,455–1,486 | 1.42 | yes |
| allCountries | 1.0 | 1,357 | 1,337 | 1,332–1,347 | 0.98 | yes |
| cities15000 | 0.8 | 911 | 1,439 | 1,430–1,453 | 1.58 | yes |
| cities500 | 0.8 | 1,285 | 1,279 | 1,271–1,283 | 1.00 | yes |
| allCountries-PA | 0.8 | 862 | 869 | 852–877 | 1.01 | yes |
| allCountries | 0.8 | 628 | 618 | 606–624 | 0.98 | yes |

- At 1.0: this run doesn't fall steadily: cities500 (1,828) is not slower than cities15000 (1,800); the previous run doesn't fall steadily: cities500 (1,837) is not slower than cities15000 (1,501); allCountries (1,357) is not slower than allCountries-PA (1,037).
- At 0.9: this run falls steadily as the term count grows.
- At 0.8: this run falls steadily as the term count grows; the previous run doesn't fall steadily: cities500 (1,285) is not slower than cities15000 (911).
