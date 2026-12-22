# X4a: GeoNames numbers in the docs, from X4 run 8

**Status:** Proposed 2026-12-22; questions answered the same day. Ready to assign. Not part of the release plan.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's i9-12900K machine, the one that ran X4 run 8). Part A needs that machine, idle, for about a minute. Part B is docs only. The `check_no_umls.py` step needs the UMLS 2026AB `META` folder on the same machine.
**Notes:** write [notes/X4a-geonames-doc-numbers.md](../notes/X4a-geonames-doc-numbers.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [notes/X4-benchmark-reruns.md](../notes/X4-benchmark-reruns.md): Setup, and the section "Places that quote the replaced GeoNames numbers"
- [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md), as committed in `2b5e9be`: the source of every new number in Part B
- [notes/M9b-worked-example.md](../notes/M9b-worked-example.md): how M9b measured cities500 with the example's own mapping; Part A does the same check
- [README.md](../../README.md), the GeoNames paragraphs (lines 131 and 133 at the time of writing)
- [docs/examples/geonames/README.md](../examples/geonames/README.md), steps 1 and 5
- [notes/M9-geonames.md](../notes/M9-geonames.md), Measurements: which column each old figure came from

## Goal

The user-facing docs still quote M9's GeoNames numbers. M9 measured them with version 0.0.1 on an i7-13620H laptop, before indexes had the prefix filter. X4 run 8 (commit `2b5e9be`) replaced M9's results file with a run on the i9-12900K desktop, with the defaults, the prefix filter included. Update the docs to match.

Part A confirms that run 8's cities500 build is the build the example's own mapping makes. Part B changes the docs. Part A comes first, and Part B's rows E3–E5 and E13 depend on its result.

## Rules

- **Results cited in the docs are measured with the defaults** (maintainer, 2026-12-22). Run 8 used them: the release CLI, the prefix filter, default matching options. Its only chosen settings are the source name and the thresholds the example itself recommends. So the docs say nothing about the prefix filter next to these numbers.
- **Every new number in Part B comes from `benchmark.md` as committed.** `benchmark.json` (same commit) may be used only to settle a rounding, as noted in the tables below. Part A's own timings go in the notes, not the docs.
- **Keep the docs' current rounding style,** as each table below gives it. Where a doc quotes a range across the three texts, the new range is the lowest and highest of the same three cells.
- **Peak memory in the example's build table is peak private (committed) memory,** as it was in M9b (M9's "Peak committed" column: 209 MiB, 3.9 GiB, 9.1 GiB). Use the `Peak private MiB` column, divided by 1,024.
- **Change only the sentences listed below.** Keep both docs' caveats that only speed is measured and that place names aren't disambiguated.

## Part A: check the cities500 row with the example's own mapping

**Why.** The example's build table labels its cities500 row "this mapping's (P and A)", the `keep_if` in `docs/examples/geonames/geonames.toml`. Run 8 built cities500 from `tools/geonames/mappings/cities500.toml`, which has no `keep_if`. M9b showed that this made no difference on the 2026-12-11 download. Part A shows it for the 2026-12-22 download, the one run 8 used. The other two rows need no check: `mappings/allCountries-PA.toml` differs from the example's mapping only in `path`, and the allCountries row is meant to have no `keep_if`.

**Same inputs as run 8.** Check each one before building, and record it in the notes:
- **CLI:** `target/release/mantis-extractor.exe` with SHA-256 `c9d84f33e6e7bbe4fc62596cb53af24c275421081bfd4f5838a08bababfe5638`, the binary run 8 used. Don't rebuild it. Nothing under `crates/`, `python/` or the Cargo and lock files has changed since `dd71e2f` (check with `git diff --stat dd71e2f HEAD -- crates python Cargo.toml Cargo.lock pyproject.toml uv.lock`). If the hash differs, stop and write it in the notes.
- **Data:** `tools/geonames/data/cities500.txt` with SHA-256 `36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16`, as in `benchmark.json`. If it differs, stop.
- **Run 8's index:** `tools/geonames/data/indexes/cities500.mantis` points to `cities500.mantis.18f375af4fc75594.mantisdata`, size 42,519,556 bytes. Record that file's SHA-256. Don't change, rebuild or delete anything under `tools/geonames/data/`.

**Steps.** Work in `target/x4a/` (git-ignored).
1. Copy `docs/examples/geonames/geonames.toml` to `target/x4a/geonames.toml`, and change only `path`, to `"../../tools/geonames/data/cities500.txt"` (paths are relative to the mapping file). Show the one-line difference with `git diff --no-index` in the notes.
2. Before each build, check that the machine is idle, as X4's night did: whole-machine CPU load 5% or less over one second, for example with `(Get-Counter '\Processor(_Total)\% Processor Time' -SampleInterval 1 -MaxSamples 1).CounterSamples.CookedValue`. Record each load.
3. Build three times, each to its own output, with `measure_command.py` as `bench.py` calls it:

   ```
   .venv\Scripts\python.exe tools/retrieval-eval/measure_command.py --label cities500-example-1 --out target/x4a/build-1.json --stdout target/x4a/build-1.log -- target/release/mantis-extractor.exe build --mapping target/x4a/geonames.toml --output target/x4a/run-1/cities500.mantis --source-name geonames
   ```

   Do the same with `-2` and `-3`.
4. For each build, run `target/release/mantis-extractor.exe info` on its pointer, and record `concept_count`, `term_count` and `prefix_filter`. Compute the SHA-256 of its data file (the `.mantisdata` its pointer names).

**What it decides.**
- **Same index:** each build has 237,873 concepts and 244,681 terms, has the prefix filter, and its data file is byte for byte the same as run 8's (same SHA-256). Then the example's mapping makes exactly run 8's cities500 index, and Part B quotes run 8's numbers for that row (E3–E5) and uses the first wording of E13.
- **Different index:** if any of those checks fails, don't apply E3–E5 or E13. Finish the rest of Part B, and write both sets of values in the notes for the maintainer to decide.
- **Timings:** put the three builds' seconds, peak working set and peak private memory in the notes, next to run 8's (1.5 s, 194 MiB, 198 MiB). They don't go in the docs, and they decide nothing on their own. If their median rounds differently from run 8's in the docs' style (1.5 s, 0.2 GiB), say so in the notes.

## Part B: old and new values in the docs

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
| E1 | "on a laptop with an Intel i7-13620H and 32 GB of RAM (release build, GeoNames downloaded on 2026-12-11)." | "on a desktop with an Intel i9-12900K and 128 GB of RAM, running Windows 11 Pro (release build, GeoNames downloaded on 2026-12-22):" |
| E2 | "These were measured with version 0.0.1, before indexes had the [prefix filter](../../guides/index-lifecycle.md#choose-between-speed-and-size). Today's default builds a larger file and takes somewhat longer; `--no-prefix-filter` leaves the filter out:" | removed, with nothing in its place. The builds use the defaults, so there is nothing to explain (Rules). |

Machine and date sources: `benchmark.md` header (i9-12900K, 127.8 GiB, Windows 11 build 26300; downloads dated 2026-12-22 UTC) and the X4 notes' Setup (128 GB, Windows 11 Pro).

**Step 5, the build table.** Rows in the docs' order. "Places kept" doesn't change (about 240,000; 5,779,691 is 5.8 million; 13,485,520 is 13.5 million). E3–E5 apply only if Part A finds the same index.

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
| E13 | "`cities500.txt` holds only classes P and A, so `keep_if` keeps every row of it." | "`cities500.txt` holds only classes P and A, so `keep_if` keeps every row of it and builds the same index as no filter." Only if Part A finds the same index. |

**Step 5, "Matching throughput".**

| # | Old | New | Source (`benchmark.md`) |
|---|---|---|---|
| E14 | "**Matching throughput,** also measured without the prefix filter." | "**Matching throughput,** on the same machine." | n/a |
| E15 | "**240–289 documents per second**" | "**1,317–1,837 documents per second**" | as R4 |
| E16 | "(0.35–0.41 MB/s of UTF-8 text)" | "(1.89–2.93 MB/s of UTF-8 text)" | Matching, cities500, 1.0, MB/s: GeoVirus 2.22, synthetic 1.89, MedMentions 2.93 |
| E17 | "about 1,200–1,700 characters" | no change | Texts: 385,316 / 229 = 1,683; 1,152,403 / 1,000 = 1,152; 1,591,570 / 1,000 = 1,592; still about 1,200–1,700 to the hundred |
| E18 | "after a warm-up pass on the laptop above" | "after a warm-up pass on the machine above" | n/a |
| E19 | "in 3.46 seconds" | "in 0.61 seconds" | synthetic, cities500, 1.0, s 0.61 |

**Step 5, "Settings for place names."** Not on the X4 notes' list, but it is an M9 number in step 5, and leaving it would keep one laptop number next to the new ones (maintainer, 2026-12-22: include it).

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

Run after Part B:

```
cargo test -p mantis-extractor-cli --test example
uv run pytest tests/python/test_example.py
uv run python tools/compare/check_no_umls.py --meta 'D:\temp_umls\2026AB\META' README.md docs/examples/geonames/README.md docs/notes/M9-geonames.md docs/notes/X4a-geonames-doc-numbers.md
```

Then the nine commands in [AGENTS.md](../../AGENTS.md). They build in `target/` but must not replace `target/release/mantis-extractor.exe` before Part A is done, so run Part A first. If `check_no_umls.py` reports a hit on a line this task didn't change, list it in the notes as pre-existing and don't fix it.

## Out of scope

- Any benchmark, build, download or measurement other than Part A's three cities500 builds. That includes rerunning `bench.py` and counting rows or feature classes in the GeoNames files by any other means.
- Code, tests, tools, mappings (`tools/geonames/mappings/` and the example's `geonames.toml`), everything under `tools/geonames/data/`, `tools/geonames/results/` and every other results file.
- Committing anything from `target/x4a/`.
- Any sentence not listed above. This includes the Summary and Measurements of `docs/notes/M9-geonames.md` (only the pointer line is added), `docs/notes/M9b-worked-example.md`, `docs/tasks/M9b-worked-example.md` and the M9 row of `docs/plan.md`.
- `docs/plan.md`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `AGENTS.md`, CI, `pyproject.toml` and the workspace `Cargo.toml`.
- Any git commit, push or branch.

## Done when

- Part A's checks and three builds are done and recorded.
- R1–R5, E1, E2, E6–E12 and E14–E20 are applied as above, and E3–E5 and E13 too if Part A found the same index. The pointer line is in the M9 notes.
- The two example tests, `check_no_umls.py` and the nine AGENTS.md commands pass.

## Notes file

Write `docs/notes/X4a-geonames-doc-numbers.md` with these sections:
- **Summary:** Part A's result in one line, then each changed sentence, old against new, with its row ID from this file.
- **Part A:** the input checks (CLI, data and run 8 index hashes; the `git diff --stat` result), the mapping difference, the idle loads, and a table of the three builds (seconds, peak working set, peak private, concepts, terms, prefix filter, data file SHA-256) next to run 8's.
- **Checks:** the commands run and their results.
- **Deviations:** check `git diff` against this file.
- **Questions**
- **Draft commit message:** a plain description only.

Then stop.

## Questions answered

Maintainer, 2026-12-22:

1. **`--no-prefix-filter` (E2).** Results cited in the docs are measured with the defaults, the prefix filter included, so the docs don't need words to explain a setting. E2 is removed with nothing in its place, and the docs don't mention the filter or the flag next to these numbers.
2. **`keep_if` on cities500 (E13).** Measure it rather than hedge it: Part A builds cities500 with the example's own mapping, using the same binary, the same data and the same measuring tool as run 8, and compares the index byte for byte with run 8's.
3. **E20.** Include it.
