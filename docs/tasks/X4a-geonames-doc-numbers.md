# X4a: GeoNames numbers in the docs, from the X4 reruns

**Status:** Proposed 2026-12-22; questions answered the same day. Revised the same day to wait on [X4b](X4b-geonames-pinned-repeats.md), which replaces run 8's results: **don't start until X4b is committed.** Not part of the release plan.
**Assigned to:** whichever agent the maintainer chooses (local mode). Docs only: no benchmark, no index build, no GeoNames download. The `check_no_umls.py` step needs the UMLS 2026AB `META` folder on the maintainer's i9-12900K machine.
**Notes:** write [notes/X4a-geonames-doc-numbers.md](../notes/X4a-geonames-doc-numbers.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [notes/X4-benchmark-reruns.md](../notes/X4-benchmark-reruns.md), section "Places that quote the replaced GeoNames numbers"
- [notes/X4b-geonames-pinned-repeats.md](../notes/X4b-geonames-pinned-repeats.md): its Summary and its cities500 check, which decides rows E3–E5 and E13
- [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md), as X4b committed it: the source of every new number here
- [README.md](../../README.md): the GeoNames paragraphs (lines 131 and 133 at the time of writing), and the build claim in the opening paragraph (line 9), for R6
- [notes/X6-index-build-comparison.md](../notes/X6-index-build-comparison.md), "The README's claims", for R6
- [docs/examples/geonames/README.md](../examples/geonames/README.md), steps 1 and 5
- [notes/M9-geonames.md](../notes/M9-geonames.md), Measurements: which column each old figure came from

## Goal

The user-facing docs still quote M9's GeoNames numbers. M9 measured them with version 0.0.1 on an i7-13620H laptop, before indexes had the prefix filter. X4 run 8 (`2b5e9be`) measured them again on the i9-12900K desktop, with the defaults, the prefix filter included. X4b repeats run 8 with the same inputs and binaries, pinned to one performance core, with five timed passes per cell. Its results replace run 8's in `benchmark.md`. Update the docs to X4b's numbers. Measure nothing new.

## Rules

- **Results cited in the docs are measured with the defaults** (maintainer, 2026-12-22). X4b used them. Its only chosen settings are the source name and the thresholds, and the example itself recommends 1.0. So the docs say nothing about the prefix filter next to these numbers. They also add no words about pinning or repeats: the linked results file gives both.
- **Every new number comes from `benchmark.md` as X4b committed it.** `benchmark.json` (same commit) may be used only to settle a rounding. Matching figures are the medians the file reports: use the `Docs/s`, `MB/s` and `s` columns as they are, not the `Range` column.
- **Keep the docs' current rounding style,** as each table below gives it. Where a doc quotes a range across the three texts, the new range is the lowest and highest of the same three cells.
- **Peak memory in the example's build table is peak private (committed) memory,** as it was in M9b (M9's "Peak committed" column: 209 MiB, 3.9 GiB, 9.1 GiB). Use the `Peak private MiB` column, divided by 1,024.
- **Change only the sentences listed below.** Keep both docs' caveats that only speed is measured and that place names aren't disambiguated.
- **The "Run 8" column is for checking the method only.** It is what each rule gives on run 8's file; the reviewed version of this task applied those values directly. X4b's values should be close to them. Recompute every one from X4b's file. If a value moves by more than 20% from run 8's, say so in the notes. It isn't an error, since X4b was run to find out how noisy run 8 was.

## Old and new values

### README.md, the GeoNames paragraphs

| # | Where | Old | New wording | Source in `benchmark.md` (X4b) | Run 8 |
|---|---|---|---|---|---|
| R1 | ¶ "Nothing in the matching engine…" | "237,769-row `cities500`" | "*N*-row `cities500`" | Builds: cities500, Rows | 237,873 |
| R2 | same | "in about 1.4 seconds" | "in about *s* seconds", one decimal | Builds: cities500, Build s | 1.5 |
| R3 | same | " (measured before indexes had the [prefix filter](docs/guides/index-lifecycle.md#choose-between-speed-and-size))" | removed, link included; the sentence ends after "seconds." | n/a | |
| R4 | ¶ "On one Python thread…" | "**240–289 documents per second**" | "**low–high documents per second**", whole numbers with commas | Matching, cities500, 1.0, Docs/s, over GeoVirus, synthetic and MedMentions | 1,317–1,837 |
| R5 | same | "They also predate the prefix filter and haven't been repeated." | removed | n/a | |

Kept unchanged: the description of the three corpora, "These experiments only measure speed, not accuracy, and matches are not disambiguated, so many extractions are not truly places.", and the link to `benchmark.md#matching-r54-r73` (check the anchor still exists after X4b).

### README.md, the build claim in the opening paragraph (from X6, not X4b)

Added 2026-12-22 (maintainer). X6 checked the README's build claim and found that both halves hold: QuickUMLS's install took 9.5–10.8 times as long over two nights, and the index is 0.751 of its size on disk. X6's notes ("The README's claims") propose linking the sentence to the new result, which today it links to nothing. The numbers and wording don't change; this row only adds the link.

| # | Where | Old | New | Source |
|---|---|---|---|---|
| R6 | ¶ "This extraction engine is extremely fast…" (line 9 at the time of writing) | "Building indexes for concepts is also about 10x faster, using about three quarters of the size on disk." | "Building indexes for concepts is also [about 10x faster, using about three quarters of the size on disk](tools/retrieval-eval/results/umls-2026AB-build.md)." | [notes/X6-index-build-comparison.md](../notes/X6-index-build-comparison.md), "The README's claims"; the result is [tools/retrieval-eval/results/umls-2026AB-build.md](../../tools/retrieval-eval/results/umls-2026AB-build.md) |

R6 doesn't depend on X4b. Don't add X6's optional sentence on peak memory: it wasn't approved.

### docs/examples/geonames/README.md

**Step 1.** "about 240,000 rows" stays if the cities500 row count still rounds to about 240,000. X4b uses run 8's files, so it should: 237,873.

**Step 5, the paragraph before the build table.**

| # | Old | New |
|---|---|---|
| E1 | "on a laptop with an Intel i7-13620H and 32 GB of RAM (release build, GeoNames downloaded on 2026-12-11)." | "on a desktop with an Intel i9-12900K and 128 GB of RAM, running Windows 11 Pro (release build, GeoNames downloaded on 2026-12-22):" |
| E2 | "These were measured with version 0.0.1, before indexes had the [prefix filter](../../guides/index-lifecycle.md#choose-between-speed-and-size). Today's default builds a larger file and takes somewhat longer; `--no-prefix-filter` leaves the filter out:" | removed, with nothing in its place. The builds use the defaults, so there is nothing to explain (Rules). |

Machine and date sources: `benchmark.md`'s header (CPU, RAM, Windows build, download dates in UTC) and the X4 notes' Setup (128 GB, Windows 11 Pro). If X4b's header gives a different machine or download date, stop and write it in the notes.

**Step 5, the build table.** Rows in the docs' order. "Places kept" doesn't change unless X4b's counts differ from run 8's: about 240,000; 5,779,691 is 5.8 million; 13,485,520 is 13.5 million. Apply E3–E5 only if X4b's cities500 check found the same index (see E13).

| # | Row | Column | Old | Source (`benchmark.md` Builds, X4b) | Rounding | Run 8 |
|---|---|---|---|---|---|---|
| E3 | `cities500.txt`, P and A | Build | 1.4 s | cities500, Build s | one decimal, as now | 1.5 s |
| E4 | same | Peak memory | 0.2 GiB | cities500, Peak private MiB ÷ 1,024 | one decimal | 0.2 GiB (198 MiB) |
| E5 | same | Index file | 27 MiB | cities500, Data file MiB; `benchmark.json` `file_size` if the half needs settling | whole MiB, as now | 41 MiB (42,519,556 bytes) |
| E6 | `allCountries.txt`, P and A | Build | 54 s | allCountries-PA, Build s | whole seconds, as now | 56 s (55.7) |
| E7 | same | Peak memory | 3.9 GiB | allCountries-PA, Peak private MiB ÷ 1,024 | one decimal | 3.9 GiB (3,958 MiB) |
| E8 | same | Index file | 495 MiB | allCountries-PA, Data file MiB | whole MiB | 696 MiB (695.6) |
| E9 | `allCountries.txt`, none | Build | 3.3 minutes | allCountries, Build s ÷ 60 | one decimal | 3.5 minutes (212.7 s) |
| E10 | same | Peak memory | 9.1 GiB | allCountries, Peak private MiB ÷ 1,024 | one decimal | 9.7 GiB (9,903 MiB) |
| E11 | same | Index file | 1.3 GiB | allCountries, Data file MiB ÷ 1,024 | one decimal | 1.9 GiB (1,958.4 MiB) |

X4b's builds ran pinned to one performance core and run 8's didn't. `build` is single-threaded, so the times should be close.

**Step 5, the sentence after the table.**

| # | Old | New |
|---|---|---|
| E12 | "See the [full build results](../../notes/M9-geonames.md)." | "See the [full build results](../../../tools/geonames/results/benchmark.md#builds-r72)." (check the anchor after X4b) |
| E13 | "`cities500.txt` holds only classes P and A, so `keep_if` keeps every row of it." | "`cities500.txt` holds only classes P and A, so `keep_if` keeps every row of it and builds the same index as no filter." Only if X4b's notes report that the example's mapping built a data file byte for byte the same as the benchmark's cities500 index. If not, don't apply E3–E5 or E13, and write both sets of values in the notes for the maintainer. |

**Step 5, "Matching throughput".**

| # | Old | New wording | Source (`benchmark.md`, X4b) | Run 8 |
|---|---|---|---|---|
| E14 | "**Matching throughput,** also measured without the prefix filter." | "**Matching throughput,** on the same machine." | n/a | |
| E15 | "**240–289 documents per second**" | as R4 | as R4 | 1,317–1,837 |
| E16 | "(0.35–0.41 MB/s of UTF-8 text)" | "(low–high MB/s of UTF-8 text)", two decimals | Matching, cities500, 1.0, MB/s, over the three texts | 1.89–2.93 |
| E17 | "about 1,200–1,700 characters" | no change, if still true to the hundred | Texts: characters ÷ documents (unchanged inputs: 1,683, 1,152, 1,592) | no change |
| E18 | "after a warm-up pass on the laptop above" | "after a warm-up pass on the machine above" | n/a | |
| E19 | "in 3.46 seconds" | "in *s* seconds", two decimals | synthetic, cities500, 1.0, s (the median pass) | 0.61 |

**Step 5, "Settings for place names."** Not on the X4 notes' list, but it is an M9 number in step 5, and leaving it would keep one laptop number next to the new ones (maintainer, 2026-12-22: include it).

| # | Old | New wording | Source (`benchmark.md`, X4b) | Run 8 |
|---|---|---|---|---|
| E20 | "matching at 0.8 is 2.2–2.4 times slower than at 1.0" | "matching at 0.8 is low–high times slower than at 1.0", one decimal | allCountries, Docs/s at 1.0 ÷ Docs/s at 0.8, for each of the three texts | 1.5–2.2 (1.73, 1.50, 2.16) |

**Checked, not changed:**
- Step 6, "San Jose" matched 3,173 places: check that X4b still gives 3173 as the largest group for allCountries at 1.0 on GeoVirus. X4b checks that its groups equal run 8's, so it should. If it doesn't, stop and write it in the notes.
- Step 5, "spinal" matched "Espinal": an M9 observation with no number, not in `benchmark.md`. Kept.

### docs/notes/M9-geonames.md: one pointer line

The repo's convention is that a record gets a pointer when a later task replaces its content, and nothing else: M9a marked this file's loader sections "Replaced by M9a", and M11 added a line to X3's notes pointing to M11. This file needs one, because its Measurements section says "All from [results/benchmark.md](…), on the i7-13620H", and that file now holds later runs.

Add one line after the **Status** paragraph, and change nothing else:

> **Results replaced:** [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md) now holds later runs on the i9-12900K, with the prefix filter (first [X4](X4-benchmark-reruns.md), then [X4b](X4b-geonames-pinned-repeats.md)). M9's numbers below are from the version of that file before commit `2b5e9be`.

### docs/tasks/M9b-worked-example.md: no change

Task files have no precedent for pointers to newer results. Leave it as it is.

## Tests and checks

No test reads the top-level README. Two tests read the example's README: [crates/cli/tests/example.rs](../../crates/cli/tests/example.rs) runs its commands, and [tests/python/test_example.py](../../tests/python/test_example.py) runs its files and checks that the README quotes every file in full. No command or quoted file changes here, so both should pass unchanged. If either fails, stop and write why in the notes.

Run:

```
cargo test -p mantis-extractor-cli --test example
uv run pytest tests/python/test_example.py
uv run python tools/compare/check_no_umls.py --meta 'D:\temp_umls\2026AB\META' README.md docs/examples/geonames/README.md docs/notes/M9-geonames.md docs/notes/X4a-geonames-doc-numbers.md
```

Then the nine commands in [AGENTS.md](../../AGENTS.md). If `check_no_umls.py` reports a hit on a line this task didn't change, list it in the notes as pre-existing and don't fix it.

## Out of scope

- Any benchmark, build, download or new measurement, including counting rows or feature classes in the GeoNames files.
- Code, tests, tools, mappings, `tools/geonames/results/` and every other results file.
- Any sentence not listed above. This includes the Summary and Measurements of `docs/notes/M9-geonames.md` (only the pointer line is added), `docs/notes/M9b-worked-example.md`, `docs/tasks/M9b-worked-example.md`, the M9 row of `docs/plan.md`, and X4b's notes and results.
- `docs/plan.md`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `AGENTS.md`, CI, `pyproject.toml` and the workspace `Cargo.toml`.
- Any git commit, push or branch.

## Done when

- X4b is committed, and its notes report its checks.
- R1–R5, E1, E2, E6–E12 and E14–E20 are applied from X4b's file, and R6 from X6's result, as above. E3–E5 and E13 are applied too if X4b's cities500 check found the same index. The pointer line is in the M9 notes.
- The two example tests, `check_no_umls.py` and the nine AGENTS.md commands pass.

## Notes file

Write `docs/notes/X4a-geonames-doc-numbers.md` with these sections:
- **Summary:** each changed sentence, old against new, with its row ID from this file, the X4b cell it came from, and run 8's value next to it.
- **Checks:** the commands run and their results.
- **Deviations:** check `git diff` against this file.
- **Questions**
- **Draft commit message:** a plain description only.

Then stop.

## Questions answered

Maintainer, 2026-12-22:

1. **`--no-prefix-filter` (E2).** Results cited in the docs are measured with the defaults, the prefix filter included, so the docs don't need words to explain a setting. E2 is removed with nothing in its place, and the docs don't mention the filter or the flag next to these numbers.
2. **`keep_if` on cities500 (E13).** Measure it rather than hedge it. The check was first Part A of this task. It moved to X4b (step B3.2) because X4b rebuilds the indexes, which removes the run 8 data file the check compares against. X4b runs it with the same binary, data and measuring tool, on the same night.
3. **E20.** Include it.
