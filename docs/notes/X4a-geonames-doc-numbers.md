# X4a notes: GeoNames numbers in the docs, from the X4 reruns

**Status:** done (2026-12-22), from X4b's results before the maintainer committed them (see Deviations). They were committed unchanged in `88f9d81`.

## Summary

Every new number comes from [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md) as X4b wrote it; `benchmark.json` settled one rounding (E5). Matching figures are the medians (`Docs/s`, `MB/s`, `s`), not the `Range` column. No value moved more than 20% from run 8's: the largest change is R4's lower end, 1,317 → 1,552 (+18%), GeoVirus on cities500, one of the cells X4b found slow in run 8.

### README.md

| # | Old | New | X4b cell | Run 8 |
|---|---|---|---|---|
| R1 | 237,769-row `cities500` | 237,873-row `cities500` | Builds, cities500, Rows: 237,873 | 237,873 |
| R2 | in about 1.4 seconds | in about 1.5 seconds | Builds, cities500, Build s: 1.5 | 1.5 |
| R3 | " (measured before indexes had the [prefix filter](…))" | removed, with its link; the sentence ends after "seconds." | – | – |
| R4 | **240–289 documents per second** | **1,552–1,828 documents per second** | Matching, cities500, 1.0, Docs/s: GeoVirus 1,552, synthetic 1,631, MedMentions 1,828 | 1,317–1,837 |
| R5 | "They also predate the prefix filter and haven't been repeated." | removed | – | – |
| R6 | "Building indexes for concepts is also about 10x faster, using about three quarters of the size on disk." | the same words, linked to [tools/retrieval-eval/results/umls-2026AB-build.md](../../tools/retrieval-eval/results/umls-2026AB-build.md) | X6's result, not X4b | – |

The link to `benchmark.md#matching-r54-r73` is kept; the heading "Matching (R5.4, R7.3)" is still there.

### docs/examples/geonames/README.md

Step 1's "about 240,000 rows" stays: cities500 has 237,873.

| # | Old | New | X4b cell | Run 8 |
|---|---|---|---|---|
| E1 | on a laptop with an Intel i7-13620H and 32 GB of RAM (release build, GeoNames downloaded on 2026-12-11). | on a desktop with an Intel i9-12900K and 128 GB of RAM, running Windows 11 Pro (release build, GeoNames downloaded on 2026-12-22): | header: i9-12900K, 127.8 GiB, Windows 11 (10.0.26300), downloaded 2026-12-22; X4 notes' Setup for 128 GB and Pro | same |
| E2 | "These were measured with version 0.0.1, … `--no-prefix-filter` leaves the filter out:" | removed | – | – |
| E3 | cities500 build 1.4 s | 1.5 s | Builds, cities500, Build s: 1.5 | 1.5 s |
| E4 | cities500 peak 0.2 GiB | 0.2 GiB (unchanged) | Builds, cities500, Peak private: 206 MiB = 0.20 GiB | 0.2 GiB (198 MiB) |
| E5 | cities500 index 27 MiB | 41 MiB | Builds, cities500, Data file MiB: 40.5; `file_size` 42,519,556 bytes = 40.55 MiB, so 41 | 41 MiB |
| E6 | allCountries P and A build 54 s | 56 s | Builds, allCountries-PA, Build s: 56.4 | 56 s (55.7) |
| E7 | allCountries P and A peak 3.9 GiB | 3.9 GiB (unchanged) | Builds, allCountries-PA, Peak private: 3,958 MiB = 3.87 GiB | 3.9 GiB (3,958 MiB) |
| E8 | allCountries P and A index 495 MiB | 696 MiB | Builds, allCountries-PA, Data file MiB: 695.6 | 696 MiB |
| E9 | allCountries, no filter, build 3.3 minutes | 3.5 minutes | Builds, allCountries, Build s: 207.0 = 3.45 minutes (see Questions) | 3.5 minutes (212.7 s) |
| E10 | allCountries, no filter, peak 9.1 GiB | 9.7 GiB | Builds, allCountries, Peak private: 9,905 MiB = 9.67 GiB | 9.7 GiB (9,903 MiB) |
| E11 | allCountries, no filter, index 1.3 GiB | 1.9 GiB | Builds, allCountries, Data file MiB: 1,958.4 = 1.91 GiB | 1.9 GiB |
| E12 | See the [full build results](../../notes/M9-geonames.md). | See the [full build results](../../../tools/geonames/results/benchmark.md#builds-r72). | heading "Builds (R7.2)" is there | – |
| E13 | so `keep_if` keeps every row of it. | so `keep_if` keeps every row of it and builds the same index as no filter. | X4b's cities500 check: three builds of the example's mapping, each data file byte for byte run 8's and the benchmark's cities500 data file (`206e1f04…`) | – |
| E14 | **Matching throughput,** also measured without the prefix filter. | **Matching throughput,** on the same machine. | – | – |
| E15 | **240–289 documents per second** | **1,552–1,828 documents per second** | as R4 | 1,317–1,837 |
| E16 | (0.35–0.41 MB/s of UTF-8 text) | (1.89–2.91 MB/s of UTF-8 text) | Matching, cities500, 1.0, MB/s: GeoVirus 2.61, synthetic 1.89, MedMentions 2.91 | 1.89–2.93 |
| E17 | about 1,200–1,700 characters | unchanged | Texts: 385,316 ÷ 229 = 1,683; 1,152,403 ÷ 1,000 = 1,152; 1,591,570 ÷ 1,000 = 1,592 | unchanged |
| E18 | after a warm-up pass on the laptop above | after a warm-up pass on the machine above | – | – |
| E19 | in 3.46 seconds | in 0.61 seconds | Matching, synthetic, cities500, 1.0, s: 0.61 | 0.61 |
| E20 | matching at 0.8 is 2.2–2.4 times slower than at 1.0 | matching at 0.8 is 1.5–2.2 times slower than at 1.0 | allCountries Docs/s, 1.0 ÷ 0.8: GeoVirus 733 ÷ 414 = 1.77, synthetic 483 ÷ 321 = 1.50, MedMentions 1,337 ÷ 618 = 2.16 | 1.5–2.2 |

"Places kept" is unchanged: X4b's counts are run 8's (237,873; 5,779,691; 13,485,520).

**Checked, not changed:** step 6's "San Jose" matched 3,173 places: X4b's largest group for allCountries at 1.0 on GeoVirus is 3173. Step 5's "spinal" matched "Espinal" is kept.

### docs/notes/M9-geonames.md

One line added after the Status paragraph, as the task gives it: "**Results replaced:** [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md) now holds later runs on the i9-12900K, with the prefix filter (first X4, then X4b). M9's numbers below are from the version of that file before commit `2b5e9be`." Nothing else in the file changed.

## Checks

- `cargo test -p mantis-extractor-cli --test example`: 2 passed.
- `uv run pytest tests/python/test_example.py`: 3 passed.
- `uv run python tools/compare/check_no_umls.py --meta 'D:\temp_umls\2026AB\META' README.md docs/examples/geonames/README.md docs/notes/M9-geonames.md docs/notes/X4a-geonames-doc-numbers.md`: 8 hits, all pre-existing on lines this task didn't change, and the same in the committed versions of the two READMEs: README lines 11, 55, 67, 72, 90, 107 and 114 (six of them the README's own extraction example), and the example's line 173. The terms aren't repeated here, so these notes pass the check. Not fixed, as the task says. None in the M9 notes or these notes.
- The nine AGENTS.md commands pass: `cargo fmt` and `clippy` clean; `cargo test` 147 passed, 7 ignored; `uv sync` didn't rebuild; ruff format and check clean; pyright 0 errors; `pytest` 144 passed, 1 skipped; stubtest no issues.

## Deviations

`git diff` checked against the task file.

1. **X4b isn't committed yet.** The task says not to start until it is. The maintainer asked for all of X4 to run back to back while they were away, so X4a used X4b's results as they are in the working tree. X4b's results were then committed in `88f9d81` with the same `benchmark.md` and `benchmark.json` that these values come from, so none needs checking again.
2. Nothing else: only the listed sentences changed, and `docs/tasks/M9b-worked-example.md` didn't.

## Questions

1. **E9's rounding.** The allCountries build took 207.0 s (`benchmark.json` has the same one-decimal value), which is 3.45 minutes. I rounded half up to 3.5 minutes, which is also run 8's value. The time measured to one decimal could be anything from 206.95 to 207.05 s, so the half can't be settled from the file; "3.5 minutes" and "about 3.5 minutes" both hold.

## Draft commit message

```
Update the GeoNames numbers in the README and worked example from X4b

The docs quoted M9's laptop measurements from version 0.0.1. They now give X4b's pinned
medians on the i9-12900K with the default prefix filter: 1,552-1,828 documents per second
on cities500 at 1.0, a 1.5 s cities500 build, and the new build table. The README's build
claim links to X6's result, and M9's notes point to the newer results.
```
