# GeoNames benchmark, 2026-12-21

Produced by `tools/geonames/bench.py`. Aggregate numbers only.

A raw extraction pass, to measure speed and show the output. No place names are disambiguated: a match only means that the text contains a GeoNames name or, at 0.8, something like one. Many matches aren't places, above all in MedMentions; this is intentional. See tools/geonames/README.md.

- **Machine:** 12th Gen Intel(R) Core(TM) i9-12900K, 127.8 GiB RAM, Windows-11-10.0.26300-SP0
- **Commit:** `9ca1bb12176a1bf477941f6dfaed0fa3d0ee0fb9`; rustc 1.100.1 (20ddd0171 2026-11-25)
- **CLI:** `cargo build --release -p mantis-extractor-cli` (mantis-extractor 0.0.3)
- **Python extension:** mantis_extractor 0.0.3, uv sync (maturin PEP 517 backend, release profile); Python 3.13.5
- **Builds and run** (task X4, run 8, first pass): the CLI (SHA-256 `c9d84f33e6e7bbe4…`) and the extension (`_core.pyd`, SHA-256 `7bb729f05788c37b…`) were built at `dd71e2f`. Commit `9ca1bb1` differs from it only in task files under `docs/`. Run on 2026-12-21 (local time; 2026-12-22 UTC) as `.venv\Scripts\python.exe tools/geonames/bench.py --no-cargo`, alone on an idle machine.
- **GeoNames:** downloaded (UTC) `allCountries.txt` 2026-12-22 (SHA-256 `d4b77ce6108b…`), `cities15000.txt` 2026-12-22 (SHA-256 `348432600721…`), `cities500.txt` 2026-12-22 (SHA-256 `36b83a4ee85f…`)
- **Synthetic text manifest:** SHA-256 `046dc513ea23dfcd4f5e5fd3199b9b94f44d57a182dea336c29d4db11e1c94f4`
- **Exclude list:** 138 names

## Builds (R7.2)

`build --mapping mappings/<vocabulary>.toml --source-name geonames`, release CLI. Wall time and peak memory from `tools/retrieval-eval/measure_command.py` (peak private is committed memory). The count check counts, in Python, the rows the mapping keeps.

| Vocabulary | Rows | Pass keep_if | Count check: concepts | Index: concepts | Terms | Build s | Peak working set MiB | Peak private MiB | Data file MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 34,301 | 34,301 | 34,301 | 34,301 | 39,223 | 0.2 | 37 | 38 | 7.5 |
| cities500 | 237,873 | 237,873 | 237,873 | 237,873 | 244,681 | 1.5 | 194 | 198 | 40.5 |
| allCountries | 13,485,520 | 13,485,520 | 13,485,520 | 13,485,520 | 10,180,721 | 212.7 | 8,941 | 9,903 | 1,958.4 |
| allCountries-PA | 13,485,520 | 5,779,691 | 5,779,691 | 5,779,691 | 4,078,360 | 55.7 | 3,842 | 3,958 | 695.6 |

## Texts

| Text | Documents | Characters | MB (UTF-8, 10^6 bytes) |
|---|---:|---:|---:|
| GeoVirus: each article's text (annotations ignored) | 229 | 385,316 | 0.39 |
| synthetic, from cities500.txt (seed 1, 1000 documents of 200 words) | 1,000 | 1,152,403 | 1.16 |
| MedMentions full, first 1000 titles and abstracts | 1,000 | 1,591,570 | 1.59 |

## Matching (R5.4, R7.3)

Python `Extractor` with one `Source` over the index opened trusted (`Vocabulary.open`), Jaccard, other options default (window 5, best match). One thread, one call per document, after one untimed pass over the same documents (warm cache). p50 and p99 are per document. Each loop stops after 600 s; a stopped loop is marked. Groups and entries are counted again after dropping entries whose `term` is in `exclude.txt` (a group with no entries left is dropped).

Open (trusted, first open in the process, warm page cache): cities15000 0.8 ms, cities500 1.1 ms, allCountries 4.4 ms, allCountries-PA 2.9 ms.

### GeoVirus: each article's text (annotations ignored)

| Vocabulary | Threshold | Documents | s | Docs/s | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 229 | 0.14 | 1,650 | 2.78 | 0.50 | 3.05 | 1,011 | 1,586 | 9 | 959 | 1,525 |
| cities15000 | 0.8 | 229 | 0.17 | 1,349 | 2.27 | 0.61 | 3.32 | 1,112 | 1,807 | 10 | 1,065 | 1,739 |
| cities500 | 1.0 | 229 | 0.17 | 1,317 | 2.22 | 0.59 | 3.05 | 2,300 | 8,007 | 58 | 2,089 | 7,565 |
| cities500 | 0.8 | 229 | 0.22 | 1,045 | 1.76 | 0.77 | 4.38 | 2,603 | 9,159 | 58 | 2,364 | 8,519 |
| allCountries | 1.0 | 229 | 0.32 | 716 | 1.21 | 1.00 | 8.27 | 6,121 | 114,575 | 3173 | 4,713 | 106,592 |
| allCountries | 0.8 | 229 | 0.55 | 413 | 0.69 | 1.89 | 12.68 | 7,042 | 130,840 | 3180 | 5,721 | 121,905 |
| allCountries-PA | 1.0 | 229 | 0.25 | 908 | 1.53 | 0.84 | 6.84 | 5,606 | 87,536 | 2478 | 4,129 | 81,708 |
| allCountries-PA | 0.8 | 229 | 0.38 | 597 | 1.01 | 1.32 | 8.70 | 6,453 | 99,462 | 2485 | 4,986 | 92,503 |

### synthetic, from cities500.txt (seed 1, 1000 documents of 200 words)

| Vocabulary | Threshold | Documents | s | Docs/s | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 1,000 | 0.49 | 2,033 | 2.36 | 0.48 | 0.85 | 7,843 | 11,409 | 9 | 7,699 | 11,259 |
| cities15000 | 0.8 | 1,000 | 0.81 | 1,242 | 1.44 | 0.67 | 1.58 | 8,367 | 12,374 | 10 | 8,227 | 12,220 |
| cities500 | 1.0 | 1,000 | 0.61 | 1,628 | 1.89 | 0.59 | 1.02 | 29,633 | 45,099 | 69 | 29,061 | 44,297 |
| cities500 | 0.8 | 1,000 | 0.83 | 1,206 | 1.40 | 0.81 | 1.26 | 31,134 | 49,217 | 69 | 30,561 | 48,394 |
| allCountries | 1.0 | 1,000 | 2.06 | 486 | 0.56 | 1.71 | 5.77 | 39,754 | 549,197 | 3262 | 38,170 | 530,017 |
| allCountries | 0.8 | 1,000 | 3.08 | 325 | 0.38 | 2.59 | 8.42 | 41,332 | 608,455 | 3285 | 39,755 | 588,793 |
| allCountries-PA | 1.0 | 1,000 | 1.64 | 610 | 0.71 | 1.35 | 4.15 | 37,353 | 419,440 | 2624 | 35,832 | 407,506 |
| allCountries-PA | 0.8 | 1,000 | 2.97 | 337 | 0.39 | 2.41 | 9.20 | 38,895 | 466,115 | 2646 | 37,380 | 453,851 |

### MedMentions full, first 1000 titles and abstracts

| Vocabulary | Threshold | Documents | s | Docs/s | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 1,000 | 0.67 | 1,501 | 2.39 | 0.63 | 1.60 | 330 | 450 | 5 | 231 | 339 |
| cities15000 | 0.8 | 1,000 | 1.10 | 911 | 1.45 | 1.03 | 2.45 | 447 | 614 | 5 | 342 | 475 |
| cities500 | 1.0 | 1,000 | 0.54 | 1,837 | 2.93 | 0.54 | 1.10 | 1,208 | 2,588 | 25 | 820 | 1,905 |
| cities500 | 0.8 | 1,000 | 0.78 | 1,285 | 2.05 | 0.76 | 1.67 | 1,714 | 3,610 | 25 | 1,178 | 2,591 |
| allCountries | 1.0 | 1,000 | 0.74 | 1,357 | 2.16 | 0.72 | 1.59 | 7,496 | 51,394 | 272 | 3,465 | 26,846 |
| allCountries | 0.8 | 1,000 | 1.59 | 628 | 1.00 | 1.55 | 3.19 | 9,852 | 67,040 | 273 | 5,740 | 40,044 |
| allCountries-PA | 1.0 | 1,000 | 0.96 | 1,037 | 1.65 | 0.89 | 2.33 | 6,422 | 34,970 | 192 | 2,619 | 18,507 |
| allCountries-PA | 0.8 | 1,000 | 1.16 | 862 | 1.37 | 1.13 | 2.40 | 8,254 | 46,212 | 198 | 4,196 | 27,925 |
