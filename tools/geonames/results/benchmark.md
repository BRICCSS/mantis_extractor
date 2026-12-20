# GeoNames benchmark, 2026-12-10

Produced by `tools/geonames/bench.py`. Aggregate numbers only. Measured with version 0.0.1, before indexes had the prefix filter (M11), and not repeated since.

A raw extraction pass, to measure speed and show the output. No place names are disambiguated: a match only means that the text contains a GeoNames name or, at 0.8, something like one. Many matches aren't places, above all in MedMentions; this is intentional. See tools/geonames/README.md.

- **Machine:** 13th Gen Intel(R) Core(TM) i7-13620H, 31.7 GiB RAM, Windows-11-10.0.26300-SP0
- **Commit:** `84c241622694913ca1ffd68a814f81cf0ea173df`; rustc 1.100.1 (20ddd0171 2026-11-25)
- **CLI:** `cargo build --release -p speed-metal-oxide-cli` (speed-metal-oxide 0.0.1)
- **Python extension:** speed_metal_oxide 0.0.1, uv sync (maturin PEP 517 backend, release profile); Python 3.14.5
- **GeoNames:** downloaded (UTC) `allCountries.txt` 2026-12-11 (SHA-256 `9a080a73f023…`), `cities15000.txt` 2026-12-11 (SHA-256 `aaad4ac62ef7…`), `cities500.txt` 2026-12-11 (SHA-256 `8862b26f3df7…`)
- **Synthetic text manifest:** SHA-256 `54a884a6a568a58f49ddb64df2e71d5793f4c8ee5c14b663f2c9358024948394`
- **Exclude list:** 138 names

## Builds (R7.2)

`build --mapping mappings/<vocabulary>.toml --source-name geonames`, release CLI. Wall time and peak memory from `tools/retrieval-eval/measure_command.py` (peak private is committed memory). The count check counts, in Python, the rows the mapping keeps.

| Vocabulary | Rows | Pass keep_if | Count check: concepts | Index: concepts | Terms | Build s | Peak working set MiB | Peak private MiB | Data file MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 34,272 | 34,272 | 34,272 | 34,272 | 39,192 | 0.2 | 36 | 35 | 5.0 |
| cities500 | 237,769 | 237,769 | 237,769 | 237,769 | 244,559 | 1.4 | 195 | 209 | 27.3 |
| allCountries | 13,484,939 | 13,484,939 | 13,484,939 | 13,484,939 | 10,180,112 | 198.0 | 8,941 | 9,309 | 1,339.1 |
| allCountries-PA | 13,484,939 | 5,779,522 | 5,779,522 | 5,779,522 | 4,078,217 | 53.7 | 3,843 | 3,957 | 495.1 |

## Texts

| Text | Documents | Characters | MB (UTF-8, 10^6 bytes) |
|---|---:|---:|---:|
| GeoVirus: each article's text (annotations ignored) | 229 | 385,316 | 0.39 |
| synthetic, from cities500.txt (seed 1, 1000 documents of 200 words) | 1,000 | 1,191,573 | 1.20 |
| MedMentions full, first 1000 titles and abstracts | 1,000 | 1,591,570 | 1.59 |

## Matching (R5.4, R7.3)

Python `Extractor` with one `Source` over the index opened trusted (`Vocabulary.open`), Jaccard, other options default (window 5, best match). One thread, one call per document, after one untimed pass over the same documents (warm cache). p50 and p99 are per document. Each loop stops after 600 s; a stopped loop is marked. Groups and entries are counted again after dropping entries whose `term` is in `exclude.txt` (a group with no entries left is dropped).

Open (trusted, first open in the process, warm page cache): cities15000 0.3 ms, cities500 0.3 ms, allCountries 0.2 ms, allCountries-PA 0.2 ms.

### GeoVirus: each article's text (annotations ignored)

| Vocabulary | Threshold | Documents | s | Docs/s | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 229 | 0.89 | 258 | 0.43 | 3.17 | 17.72 | 1,011 | 1,585 | 9 | 959 | 1,524 |
| cities15000 | 0.8 | 229 | 1.01 | 226 | 0.38 | 3.59 | 19.55 | 1,112 | 1,806 | 10 | 1,065 | 1,738 |
| cities500 | 1.0 | 229 | 0.95 | 240 | 0.40 | 3.29 | 19.01 | 2,300 | 8,006 | 58 | 2,089 | 7,564 |
| cities500 | 0.8 | 229 | 1.18 | 194 | 0.33 | 4.21 | 22.57 | 2,603 | 9,158 | 58 | 2,364 | 8,518 |
| allCountries | 1.0 | 229 | 1.33 | 172 | 0.29 | 4.57 | 28.48 | 6,120 | 114,555 | 3173 | 4,712 | 106,583 |
| allCountries | 0.8 | 229 | 3.20 | 72 | 0.12 | 11.46 | 69.38 | 7,042 | 130,820 | 3180 | 5,721 | 121,896 |
| allCountries-PA | 1.0 | 229 | 1.18 | 194 | 0.33 | 4.12 | 23.69 | 5,606 | 87,512 | 2478 | 4,129 | 81,698 |
| allCountries-PA | 0.8 | 229 | 1.88 | 122 | 0.20 | 6.72 | 39.44 | 6,453 | 99,438 | 2485 | 4,986 | 92,493 |

### synthetic, from cities500.txt (seed 1, 1000 documents of 200 words)

| Vocabulary | Threshold | Documents | s | Docs/s | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 1,000 | 3.15 | 317 | 0.38 | 3.12 | 3.84 | 7,744 | 11,333 | 9 | 7,614 | 11,177 |
| cities15000 | 0.8 | 1,000 | 3.62 | 276 | 0.33 | 3.61 | 4.29 | 8,347 | 12,335 | 10 | 8,223 | 12,179 |
| cities500 | 1.0 | 1,000 | 3.46 | 289 | 0.35 | 3.43 | 4.31 | 30,060 | 46,413 | 69 | 29,432 | 45,425 |
| cities500 | 0.8 | 1,000 | 4.32 | 232 | 0.28 | 4.31 | 5.08 | 31,545 | 50,465 | 69 | 30,922 | 49,472 |
| allCountries | 1.0 | 1,000 | 5.75 | 174 | 0.21 | 5.39 | 9.69 | 39,727 | 587,054 | 3262 | 38,140 | 566,113 |
| allCountries | 0.8 | 1,000 | 12.65 | 79 | 0.09 | 12.18 | 20.36 | 41,321 | 656,049 | 3285 | 39,745 | 634,490 |
| allCountries-PA | 1.0 | 1,000 | 5.01 | 200 | 0.24 | 4.75 | 8.20 | 37,794 | 447,496 | 2624 | 36,247 | 433,839 |
| allCountries-PA | 0.8 | 1,000 | 7.88 | 127 | 0.15 | 7.55 | 12.22 | 39,355 | 500,089 | 2646 | 37,813 | 486,068 |

### MedMentions full, first 1000 titles and abstracts

| Vocabulary | Threshold | Documents | s | Docs/s | MB/s | p50 ms | p99 ms | Groups | Entries | Largest group | Groups after exclude | Entries after exclude |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 1,000 | 3.68 | 271 | 0.43 | 3.73 | 7.23 | 330 | 450 | 5 | 231 | 339 |
| cities15000 | 0.8 | 1,000 | 4.26 | 235 | 0.37 | 4.26 | 8.27 | 447 | 614 | 5 | 342 | 475 |
| cities500 | 1.0 | 1,000 | 3.87 | 258 | 0.41 | 3.87 | 7.59 | 1,208 | 2,588 | 25 | 820 | 1,905 |
| cities500 | 0.8 | 1,000 | 4.91 | 204 | 0.32 | 4.93 | 9.75 | 1,714 | 3,610 | 25 | 1,178 | 2,591 |
| allCountries | 1.0 | 1,000 | 4.89 | 205 | 0.33 | 4.86 | 9.91 | 7,496 | 51,347 | 272 | 3,465 | 26,835 |
| allCountries | 0.8 | 1,000 | 11.82 | 85 | 0.13 | 11.51 | 25.88 | 9,853 | 67,119 | 273 | 5,741 | 40,159 |
| allCountries-PA | 1.0 | 1,000 | 4.46 | 224 | 0.36 | 4.47 | 9.07 | 6,422 | 34,921 | 192 | 2,619 | 18,496 |
| allCountries-PA | 0.8 | 1,000 | 7.21 | 139 | 0.22 | 7.14 | 14.74 | 8,254 | 46,163 | 198 | 4,196 | 27,914 |
