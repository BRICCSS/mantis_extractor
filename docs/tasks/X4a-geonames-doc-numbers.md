# X4a: GeoNames numbers in the docs, from X4 run 8

**Status:** Proposed 2026-12-22, for the maintainer's review. Not part of the release plan.
**Assigned to:** whichever agent the maintainer chooses (local mode). Docs only: no benchmark, no index build, no GeoNames download. The `check_no_umls.py` step needs the UMLS 2026AB `META` folder on the maintainer's i9-12900K machine.
**Notes:** write [notes/X4a-geonames-doc-numbers.md](../notes/X4a-geonames-doc-numbers.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [notes/X4-benchmark-reruns.md](../notes/X4-benchmark-reruns.md), section "Places that quote the replaced GeoNames numbers"
- [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md), as committed in `2b5e9be`: the only source of every new number here
- [README.md](../../README.md), the GeoNames paragraphs (lines 131 and 133 at the time of writing)
- [docs/examples/geonames/README.md](../examples/geonames/README.md), steps 1 and 5
- [notes/M9-geonames.md](../notes/M9-geonames.md), Measurements: which column each old figure came from

## Goal

The user-facing docs still quote M9's GeoNames numbers. M9 measured them with version 0.0.1 on an i7-13620H laptop, before indexes had the prefix filter. X4 run 8 (commit `2b5e9be`) replaced M9's results file with a run on the i9-12900K desktop, with the prefix filter. Update the docs to match. Measure nothing new.

## Rules

- **Every new number comes from `benchmark.md` as committed.** Don't rerun anything to check it. `benchmark.json` (same commit) may be used only to settle a rounding, as noted in the tables below.
- **Keep the docs' current rounding style,** as each table below gives it. Where a doc quotes a range across the three texts, the new range is the lowest and highest of the same three cells.
- **Peak memory in the example's build table is peak private (committed) memory,** as it was in M9b (M9's "Peak committed" column: 209 MiB, 3.9 GiB, 9.1 GiB). Use the `Peak private MiB` column, divided by 1,024.
- **Change only the sentences listed below.** Keep both docs' caveats that only speed is measured and that place names aren't disambiguated.

## Old and new values

### README.md, the GeoNames paragraphs

| # | Where | Old | New | Source in `benchmark.md` |
|---|---|---|---|---|
| R1 | ¶ "Nothing in the matching engine…" | "237,769-row `cities500`" | "237,873-row `cities500`" | Builds: cities500, Rows 237,873 |
| R2 | same | "in about 1.4 seconds" | "in about 1.5 seconds" | Builds: cities500, Build s 1.5 |
| R3 | same | " (measured before indexes had the [prefix filter](docs/guides/index-lifecycle.md#choose-between-speed-and-size))" | removed, link included; the sentence ends after "seconds." | n/a |
| R4 | ¶ "On one Python thread…" | "**240–289 documents per second**" | "**1,317–1,837 documents per second**" | Matching, cities500, 1.0, Docs/s: GeoVirus 1,317, synthetic 1,628, MedMentions 1,837 |
| R5 | same | "They also predate the prefix filter and haven't been repeated." | removed | n/a |

Kept unchanged: the description of the three corpora, "These experiments only measure speed, not accuracy, and matches are not disambiguated, so many extractions are not truly places.", and the link to `benchmark.md#matching-r54-r73` (the anchor still exists).

### docs/examples/geonames/README.md

**Step 1.** "about 240,000 rows" stays: the new count, 237,873, still rounds to about 240,000. No change.

**Step 5, the paragraph before the build table.**

| # | Old | New |
|---|---|---|
| E1 | "on a laptop with an Intel i7-13620H and 32 GB of RAM (release build, GeoNames downloaded on 2026-12-11)." | "on a desktop with an Intel i9-12900K and 128 GB of RAM, running Windows 11 Pro (release build, GeoNames downloaded on 2026-12-22)." |
| E2 | "These were measured with version 0.0.1, before indexes had the [prefix filter](../../guides/index-lifecycle.md#choose-between-speed-and-size). Today's default builds a larger file and takes somewhat longer; `--no-prefix-filter` leaves the filter out:" | "The builds include the [prefix filter](../../guides/index-lifecycle.md#choose-between-speed-and-size), the default:" (see Questions, 1) |

Machine and date sources: `benchmark.md` header (i9-12900K, 127.8 GiB, Windows 11 build 26300; downloads dated 2026-12-22 UTC) and the X4 notes' Setup (128 GB, Windows 11 Pro).

**Step 5, the build table.** Rows in the docs' order. "Places kept" doesn't change (about 240,000; 5,779,691 is 5.8 million; 13,485,520 is 13.5 million).

| # | Row | Column | Old | New | Source (`benchmark.md`, Builds) | Rounding |
|---|---|---|---|---|---|---|
| E3 | `cities500.txt`, P and A | Build | 1.4 s | 1.5 s | cities500, 1.5 | one decimal, as now |
| E4 | same | Peak memory | 0.2 GiB | 0.2 GiB (no change) | cities500, peak private 198 MiB = 0.19 GiB | one decimal |
| E5 | same | Index file | 27 MiB | 41 MiB | cities500, 40.5 MiB; `benchmark.json` `file_size` 42,519,556 bytes = 40.55 MiB | whole MiB, as now |
| E6 | `allCountries.txt`, P and A | Build | 54 s | 56 s | allCountries-PA, 55.7 | whole seconds, as now |
| E7 | same | Peak memory | 3.9 GiB | 3.9 GiB (no change) | allCountries-PA, peak private 3,958 MiB = 3.87 GiB | one decimal |
| E8 | same | Index file | 495 MiB | 696 MiB | allCountries-PA, 695.6 MiB | whole MiB |
| E9 | `allCountries.txt`, none | Build | 3.3 minutes | 3.5 minutes | allCountries, 212.7 s = 3.545 minutes | one decimal |
| E10 | same | Peak memory | 9.1 GiB | 9.7 GiB | allCountries, peak private 9,903 MiB = 9.67 GiB | one decimal |
| E11 | same | Index file | 1.3 GiB | 1.9 GiB | allCountries, 1,958.4 MiB = 1.91 GiB | one decimal |

**Step 5, the sentence after the table.**

| # | Old | New |
|---|---|---|
| E12 | "See the [full build results](../../notes/M9-geonames.md)." | "See the [full build results](../../../tools/geonames/results/benchmark.md#builds-r72)." |
| E13 | "`cities500.txt` holds only classes P and A, so `keep_if` keeps every row of it." | See Questions, 2. |

**Step 5, "Matching throughput".**

| # | Old | New | Source (`benchmark.md`) |
|---|---|---|---|
| E14 | "**Matching throughput,** also measured without the prefix filter." | "**Matching throughput,** on the same machine." | n/a |
| E15 | "**240–289 documents per second**" | "**1,317–1,837 documents per second**" | as R4 |
| E16 | "(0.35–0.41 MB/s of UTF-8 text)" | "(1.89–2.93 MB/s of UTF-8 text)" | Matching, cities500, 1.0, MB/s: GeoVirus 2.22, synthetic 1.89, MedMentions 2.93 |
| E17 | "about 1,200–1,700 characters" | no change | Texts: 385,316 / 229 = 1,683; 1,152,403 / 1,000 = 1,152; 1,591,570 / 1,000 = 1,592; still about 1,200–1,700 to the hundred |
| E18 | "after a warm-up pass on the laptop above" | "after a warm-up pass on the machine above" | n/a |
| E19 | "in 3.46 seconds" | "in 0.61 seconds" | synthetic, cities500, 1.0, s 0.61 |

**Step 5, "Settings for place names."** The X4 notes don't list this sentence, but it is an M9 number in step 5 (see Questions, 3).

| # | Old | New | Source (`benchmark.md`) |
|---|---|---|---|
| E20 | "matching at 0.8 is 2.2–2.4 times slower than at 1.0" | "matching at 0.8 is 1.5–2.2 times slower than at 1.0" | allCountries Docs/s at 1.0 against 0.8: GeoVirus 716 / 413 = 1.73, synthetic 486 / 325 = 1.50, MedMentions 1,357 / 628 = 2.16 |

**Checked, not changed:**
- Step 6, "San Jose" matched 3,173 places: `benchmark.md` still gives 3173 as the largest group for allCountries at 1.0 on GeoVirus.
- Step 5, "spinal" matched "Espinal": an M9 observation with no number, not in `benchmark.md`. Kept.

### docs/notes/M9-geonames.md: one pointer line

The repo's convention is that a record gets a pointer when a later task replaces its content, and nothing else: M9a marked this file's loader sections "Replaced by M9a", and M11 added a line to X3's notes pointing to M11. This file needs one, because its Measurements section says "All from [results/benchmark.md](…), on the i7-13620H", and that file now holds X4's numbers.

Add one line after the **Status** paragraph, and change nothing else:

> **Results replaced by X4 (2026-12-21):** [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md) now holds X4 run 8, on the i9-12900K with the prefix filter; see [X4-benchmark-reruns.md](X4-benchmark-reruns.md). M9's numbers below are from the version of that file before commit `2b5e9be`.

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
- Any sentence not listed above. This includes the Summary and Measurements of `docs/notes/M9-geonames.md` (only the pointer line is added), `docs/notes/M9b-worked-example.md`, `docs/tasks/M9b-worked-example.md` and the M9 row of `docs/plan.md`.
- `docs/plan.md`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `AGENTS.md`, CI, `pyproject.toml` and the workspace `Cargo.toml`.
- Any git commit, push or branch.

## Done when

- R1–R5 and E1–E20 are applied as above (or as the maintainer's answers to the questions change them), and the pointer line is in the M9 notes.
- The two example tests, `check_no_umls.py` and the nine AGENTS.md commands pass.

## Notes file

Write `docs/notes/X4a-geonames-doc-numbers.md` with these sections:
- **Summary:** each changed sentence, old against new, with its row ID from this file.
- **Checks:** the commands run and their results.
- **Deviations:** check `git diff` against this file.
- **Questions**
- **Draft commit message:** a plain description only.

Then stop.

## Questions for the maintainer

1. **E2, `--no-prefix-filter`.** The proposed sentence drops "`--no-prefix-filter` leaves the filter out", since no GeoNames build without the filter was measured on this machine. Keep a short mention of the flag, for readers who want a smaller file? Default: drop it. The link to the index lifecycle guide explains the trade-off.
2. **E13, `keep_if` on cities500.** `tools/geonames/mappings/cities500.toml` has no `keep_if`. Run 8's cities500 row is therefore a build without it, while the table's row says "this mapping's (P and A)". M9b showed that the example's `keep_if` made no difference on the 2026-12-11 download (same time, memory and file). Nothing shows it for the 2026-12-22 download without counting feature classes, which this task leaves out. Options:
   - **a.** Keep the row's label. Change E13 to "`cities500.txt` holds only classes P and A, so `keep_if` keeps every row of it: the row above was built without it, which [M9b](../notes/M9b-worked-example.md) found gives the same build." (default)
   - **b.** Set the row's `keep_if` cell to "none" and keep E13 as it is.
   - **c.** Allow the executing agent to count feature classes in `tools/geonames/data/cities500.txt` (a count, not timed) to confirm it.
3. **E20 isn't on the X4 notes' list.** It is an M9 ratio in step 5, so leaving it would keep one laptop number next to the new ones. Default: include it. Strike it to leave the sentence as it is.
