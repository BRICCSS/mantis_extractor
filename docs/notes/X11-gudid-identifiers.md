# X11 notes: GUDID device identifiers, model and catalog numbers

Part A done on 2026-12-22 and committed as `eff63a8`. Part B done the same day at that commit; see [Part B](#part-b-the-mimic-iv-note-run) at the end. Part A, as first written: Stopped for review. [Question 3](#question-3-the-span-rules-hide-every-gs1-id), the span rules, came up during Part A. The maintainer chose (a) the same day, so `run.py` has an `--ignore-syntax` flag and the X11 run uses it. Part B hasn't started.

## Summary

Section by section:

1. **The move.** `git mv tools/gmdn tools/gudid`, with `report.py` renamed `gmdn_report.py` and `tests/test_report.py` renamed `tests/test_gmdn_report.py`. References are updated in the script's docstring and `COMMANDS`, the README, the test, the X10 notes (one sentence at the top, since paths further down are as they were) and the X10 task file's status line. `docs/plan.md`'s X10 row didn't name the folder. X10's results were regenerated with `gmdn_report.py write --commit e785eb0`: only the two command strings changed, every count in `x10-mimic.json` is unchanged (compared with the copy from before), and `check` passes. The results' relative links needed no change, since the folder depth is the same.
2. **Several indexes in `run.py`.** See [the run.py change](#the-runpy-change).
3. **The mappings** in `tools/gudid/mappings/`, reading `tools/gudid/data/` (ignored through `tools/gudid/.gitignore`, checked with `git check-ignore`). `models.toml` and `catalog.toml` read files that `split_device.py` writes, not `device.txt` (deviation 1).
4. **How the pipeline sees these values:** [below](#section-4-how-the-pipeline-sees-these-values). The default span rules can't match a value that is a single number token, which covers every GS1 ID.
5. **The report:** `tools/gudid/ids_report.py`, with `write` and `check`, standard library plus `run.py`'s shard reader and three helpers from `gmdn_report.py`.
6. **Fixtures and tests:** `tools/gudid/tests/fixtures/identifiers.txt` and `device.txt` with the real headers and 8 made-up devices; `tools/gudid/tests/test_ids_report.py`, 37 tests; 6 tests added to `tools/mimic/tests/test_run.py` (the three-source one also checks the per-note keys).

New files: `tools/gudid/split_device.py`, `tools/gudid/ids_report.py`, `tools/gudid/.gitignore`, `tools/gudid/mappings/{identifiers,models,catalog}.toml`, `tools/gudid/tests/test_ids_report.py`, `tools/gudid/tests/fixtures/{identifiers,device}.txt`. `tools/gudid/README.md` now has one section per run.

No library, CLI or Python package code changed.

## The run.py change

Everything in `tools/mimic/run.py`; `report.py` and `check_results.py` are unchanged.

- **Arguments:** `--mantis-index` can be given more than once, as `NAME=PATH`. `parse_mantis_indexes` turns the list into either one bare path (today's behavior) or a dict of named sources. Two bare paths, a mix of the two forms, a name outside `A-Z a-z 0-9 _ - .`, an empty path, or the same name twice (ignoring case) is an error. It sets `args.mantis_index` and a new `args.mantis_sources`, so nothing downstream that reads `mantis_index` changed. `--index-copies` with several sources is an error.
- **The pipeline:** with sources, `build_pipeline` gives the component one source per index, each with the run's settings, and `result_type="group"`, `span_group_name="mantis_sources"`, `cross_source=None`. With one index it builds exactly what it did before (`umls`, `"ents"`).
- **Counting:** a new `entities(doc)` returns `doc.ents` as before when there is no span group. Otherwise it takes the first span per source and offsets, labelled `source:concept_id`. `process_batch` counts whatever `entities` returns, so every counter in the shards is keyed by `qualified_id`.
- **Run name:** `tag()` appends the source names, so the run is `full-mantis-ids-models-catalog-j1` and can't collide with X1's or X10's runs.
- **`--ignore-syntax` (question 3, deviation 7):** passes `ignore_syntax=True` to the component, for every source. It is recorded in `config.json` and adds `-syntaxfree` to the run name: `full-mantis-syntaxfree-ids-models-catalog-j1`. With `--engine quickumls` it is an error.
- **Per-note keys (deviation 2):** in a run with several sources only, each shard also holds `labels`: for each note, its sorted distinct `source:concept_id` keys. `merge_into` and `load_shards` carry it when present. One-source shards don't have it, and old work folders still load.

Tests in `tools/mimic/tests/test_run.py`: one source gives the same entities as `doc.ents`; three sources (two sharing an index, so they match the same spans) count per source exactly what three one-source runs count, mentions and notes, and both sharing sources count the same span; the per-note keys add up to the per-key note counts, and one-source records don't have them; argument parsing; run names; and a lone 14-digit ID that matches only with `--ignore-syntax`.

## Checks against the files and the task's Background

Release `AccessGUDID_Delimited_Full_Release_20261201`, copied into `tools/gudid/data/` from the maintainer's copy (hashes identical).
- `identifiers.txt`: SHA-256 `f3178aefa142ca7719b7dd683fcf952afd40095b247713e74fdd02ee7fe858a2`.
- `device.txt`: SHA-256 `d517450c33b31976eb6cc46a8a87be9acd114e2517fdbc27709a30d4bf449b2a`.

**`identifiers.txt`.** Rows, distinct `deviceId` values, types and agencies as in Background. 9 fields on every row, no `"`, LF line endings, no empty `PrimaryDI` or `deviceId`. Two `deviceId` values have a space at an edge.

**`device.txt`.** 5,295,312 rows, 34 fields on every row, LF line endings. 251,609 rows contain a literal `"`, so quoting must stay off; with it off, every row has 34 fields. Empty values: `catalogNumber` 2,253,314, `versionModelNumber` 28, `companyName` 8, `brandName` 1.

**Edge spaces.** 35,323 model numbers and 8,573 catalog numbers have a space at the start or end. Background's distinct counts are of trimmed values. The exact values, which the mappings use as concept IDs, are:

| | Distinct exact | Trimmed (Background) | Trimmed and lowercased |
|---|---:|---:|---:|
| `versionModelNumber` | 4,592,138 | 4,581,656 | 4,579,064 |
| `catalogNumber` | 2,697,252 | 2,696,637 | 2,696,539 |

The mapping reader doesn't trim IDs, but terms are trimmed when indexed. So `ABC ` and `ABC` are two concepts with one term. At 1.0 a span's group then holds both, and `entities` counts the group's first entry. Nothing is counted twice, but a value can appear under either form. Values stay as published (decision 3). If the tables show such pairs, the report could merge them by trimming, as a post-match step.

**Section 3's two questions.**
- **The same column as `id` and as a term:** accepted. All three mappings build from the fixtures and from the real files.
- **`device.txt`'s quoting and column count:** they hold on every row (above).

## Index builds (a check; Part B measures them)

Release CLI at HEAD (`bb78763` plus this work's uncommitted tools, no Rust changes), `build --mapping ... --source-name <source> --lowercase`, into `target/gudid-check/`, timed with `date`, not `measure_command.py`:

| Source | Mapping | Wall time | Concepts | Terms | Index data file |
|---|---|---:|---:|---:|---:|
| `ids` | `identifiers.toml` | 47 s | 5,295,312 | 6,841,725 | 1,152,602,640 bytes (1.07 GiB) |
| `models` | `models.toml` | 30 s | 4,592,138 | 4,579,052 | 647,208,928 bytes (617 MiB) |
| `catalog` | `catalog.toml` | 15 s | 2,697,252 | 2,696,539 | 350,895,656 bytes (335 MiB) |

The terms total 14,117,316, the task's "about 14 million". All three builds took 1.5 minutes, well under the 15-minute stop. Peak memory wasn't measured here.
- **`ids`:** concepts are the 5,295,312 primary devices, and terms the 6,841,725 distinct `deviceId` values.
- **`models` and `catalog`:** the number of terms is 12 and 0 below the trimmed and lowercased counts. I didn't look into the 12 models; they are probably values that the index's normalization makes equal.

`split_device.py` on the real `device.txt`: 8.5 s, `models.txt` 5,295,284 rows (5,295,312 less the 28 empty) and `catalog.txt` 3,041,998 rows (less the 2,253,314 empty).

## Section 4: how the pipeline sees these values

`run.build_pipeline` with the three sources as section 2 builds them (medspaCy base, QuickUMLS's stopwords, threshold 1.0, window 5, minimum length 3), on fixture indexes built with `--lowercase`, in `mantis-compare-p6` (wheel from `e785eb0`; the component is unchanged since). Synthetic sentences only.

| Form | Example | Tokens | Default rules | With `ignore_syntax` |
|---|---|---|---|---|
| GS1 ID alone | `99000000000017` | 1, a number | **no** | yes |
| GS1 after `(01)`, with or without a space | `(01)99000000000017` | `(` `01` `)` + the ID | **no** | yes |
| GS1 in barcode text | `(01)99000000000017(17)271231(10)LOT42` | brackets split off | **no** | yes |
| GS1 package ID, to its primary device | `99000000000918` | 1, a number | **no** | yes |
| HIBCC ID, any case | `H999HXH2201`, `h999hxh2201` | 1 | yes | yes |
| HIBCC with `+` | `+H999HXH2201` | `+` split off | yes | yes |
| HIBCC followed by `/` and more | `+H999HXH2201/$$3271231LOT7` | `/` split off | yes | yes |
| Hyphens, any case | `VX-5076-52`, `vx-5076-52` | `VX` `-` `5076` `-` `52` | yes | yes |
| Dot with letters | `QX.4417` | 1 | yes | yes |
| Dot, digits only | `010.7179` | 1, a number | **no** | yes |
| Slash | `HX/12b`, `AB/12C` | `HX` `/` `12b` | **no** | yes |
| Short numbers | `1000`, `12345` | 1, a number | **no** | yes |
| Short number with a hyphen | `2-1` | `2` `-` `1` | yes | yes |
| Placeholder | `N/A` | `N` `/` `A` | **no** | yes |
| Two sources, same span | `1000` (a model and a catalog number) | 1, a number | **no** | yes, both count |
| More than 5 tokens | `AA-1-BB-2-CC-3-DD` (13), `Mark 7 Rev 2 Series B` (6) | | no | no |

Why, from the code (`crates/core/src/spans.rs`, reference §5a):
- **Numbers:** a span can't start at a `like_num` token unless it has more than one token. The one exception is a document's last token. spaCy marks `99000000000017`, `010.7179` and `12345` as `like_num`. `2-1` matches because its span has three tokens.
- **Slashes:** `/` is punctuation and not one of the dashes allowed inside a span, so with `stop_at_invalid_middle` on (the default) the span stops there.
- **`ignore_syntax`:** this is a component-wide setting, not a per-source one (the component rejects it inside a source's settings). With it on, every window is a candidate, and every form above matches whole except those of more than 5 tokens.

### Question 3: the span rules hide every GS1 ID

With the default rules, the run **can't find a GS1 device identifier at all**, except as a note's last token. That covers 6,071,421 of the 6,919,216 IDs. It also misses every all-digit model or catalog number (539,147 and 390,905 distinct values), every value with a slash, and the placeholders the filter is meant to show. "No GS1 match" would say nothing about the notes. Section 4 asks for a check, not a change, so I've changed nothing. Options:

**Answer (maintainer, 2026-12-22): (a).**

- **(a) Run with `ignore_syntax` on (recommended).**
  - **What it needs:** a `--ignore-syntax` flag in `run.py`, passed to the component, recorded in `config.json`, and added to the run name, for example `-syntaxfree`. That is a second small change to `tools/mimic/` beyond section 2, so it needs your go-ahead. `ids_report.py` already reads `ignore_syntax` from the run's config and words "What a match means" to match.
  - **What it changes:** the setting applies to all three sources, and the rules for stopwords and punctuation at span edges no longer apply. At 1.0 a match still has to equal a whole term, so the main effect is many more short-number and placeholder matches. Those are what the filter is there to measure, which strengthens decision 4's point.
  - **Cost:** more candidate windows per note. The Part B probe would measure it before the full run.
- **(b) Keep the default rules** and report the identifier result as HIBCC only. The results would say plainly that GS1 IDs and all-digit numbers can't match.
- **(c) A per-source `ignore_syntax`** in the component. That is a library change, out of scope here, and a candidate for a follow-up task.

## Deviations

1. **`split_device.py` and three-column inputs for models and catalog** (maintainer, 2026-12-22, "Prep script"). The mapping reader rejects a row with an empty ID before `keep_if` runs (`crates/core/src/mapping.rs`, `read_table`), so `keep_if = [{ column = ..., empty = false }]` can't skip the 2,253,314 devices without a catalog number. `split_device.py` writes `models.txt` and `catalog.txt` as `PrimaryDI|<value>|companyName`, one row per device with a non-empty value, values unchanged. The mappings read those, with 3 columns instead of 34, and have no `keep_if`. No value is dropped, so decision 4 holds. Whether `keep_if` should run before the empty-ID check is a question for a follow-up task.
2. **Per-note keys in the shards** (`labels`, several sources only). Section 5 asks for notes with a match per source, raw and filtered. A note counts once however many concepts it has, so this can't be derived from per-concept note counts. The keys let the report apply the filters after matching and time them over every match, which is decision 4's point. They stay in `target/`, like the per-note digests, and `check` rejects a `labels` key in the results.
3. **The placeholder filter** is in, as question 1 proposes. It is a second, named filter (`placeholder`) for values that, lowercased and reduced to letters and digits, are `na`, `none`, `unknown` or `notapplicable`. Its counts are reported apart from `short_number`'s. `short_number` drops values with no letter and at most 4 digits, so `-` (no digits) is dropped too.
4. **One more fixture device**, `99000000000079`, for section 4's forms: catalog `010.7179` and model `Mark 7 Rev 2 Series B` (6 tokens). The fixtures have 8 devices: identifiers 8 concepts and 10 terms, models 7 and 7, catalog 7 and 7 (CLI counts).
5. **Build file names.** The report reads `build-<source>.json` and `.log` from `--build`, one pair per source. The README and `COMMANDS` give the loop that writes them.
6. **The mapping tests match instead of counting.** The Python API doesn't give an index's concept and term counts. The tests build each mapping in memory and check that every fixture value matches its own concept with the expected categories, and that the identifiers give 8 devices. The counts above come from the CLI.
7. **`--ignore-syntax` in `run.py`** (question 3, maintainer's go-ahead): a second change to `tools/mimic/` beyond section 2. Part B's run command gains `--ignore-syntax`; `ids_report.py`'s `COMMANDS` and the README have it.

## Commands run

All pass:

```
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace --exclude mantis-extractor-python
uv sync
uv run ruff format --check
uv run ruff check
uv run pyright
uv run pytest                                   # 152 passed, 1 skipped
uv run python -m mypy.stubtest mantis_extractor._core
uv run pytest tools/gudid/tests tools/mimic/tests   # 98 passed
```

## For Part B

- **The run:** add `--ignore-syntax` to the task's command. Check in the probe how much it costs per note against the X10 rate.
- **Watched paths and X10:** `gmdn_report.py`'s `git_commit` watches `tools/mimic/`, which this task changes. When X10's results are regenerated in Part B (after its "For the paper" is pointed at X11), `--commit e785eb0` will report `clean: false`, though nothing that decides X10's matches changed for a single source. Either say so in the results, or narrow X10's watch to `tools/mimic/run.py` at `e785eb0`'s content. Decide when it comes up.
- **Memory:** the three index data files are 2.0 GiB together, memory-mapped and shared by the 24 workers.

## Draft commit message (Part A)

```
Add X11 Part A: GUDID identifier mappings, several sources in run.py

Move tools/gmdn to tools/gudid (report.py becomes gmdn_report.py) and
regenerate X10's results with unchanged counts. Let tools/mimic/run.py
match several indexes in one run (--mantis-index NAME=PATH, repeated),
counting each source from one span group as if it ran alone, with one
index unchanged, and add --ignore-syntax so lone number tokens such as
GS1 IDs can match. Add mappings for GUDID device identifiers, model numbers
and catalog numbers, split_device.py to write the model and catalog
inputs, ids_report.py with its post-match filters and check, made-up
fixtures and tests.
```

## Part B: the MIMIC-IV-Note run

At `eff63a8`, with a clean tree. Results: [tools/gudid/results/x11-mimic.md](../../tools/gudid/results/x11-mimic.md) and `.json`; `ids_report.py check` passes and provenance is clean.

### Setup

- **Builds:** release CLI and wheel at `eff63a8`, the wheel installed in `mantis-compare-p6`. Wheel SHA-256 `14d1e3fdd45cb6598ca55cfefc2b5e484a5268a300cbbb667a2cee7b09a6fa73`. It differs from X10's wheel at `e785eb0`; wheel builds aren't byte-reproducible.
- **MIMIC:** both CSV files rehashed; hashes and sizes match X1's `inputs.json`, which was copied into `target/gudid-mimic/`. The probe sample was copied from X1's `target/mimic/samples/` (same seed), because `probe` doesn't draw it and the new work folder had none.
- **Indexes,** through `measure_command.py` into `target/gudid/`, well under the 15-minute and 32 GiB stops:

| Source | Wall time | Peak private | Concepts | Terms | Index data file |
|---|---:|---:|---:|---:|---:|
| `ids` | 52.7 s | 5,253 MiB | 5,295,312 | 6,841,725 | 1.07 GiB |
| `models` | 31.8 s | 3,635 MiB | 4,592,138 | 4,579,052 | 617 MiB |
| `catalog` | 19.8 s | 2,071 MiB | 2,697,252 | 2,696,539 | 335 MiB |

- **Probe** (2,000 notes, one pinned worker, three sources, `--ignore-syntax`): 854 MiB private for the worker, so about 21 GiB for 24, under the 64 GiB stop. Matching cost 6.1 µs per token on discharge summaries and 7.4 µs on radiology, against the tokenizer's 3.5 µs. It projected 4.37 worker-hours, or 17.5 minutes at 24 workers with the assumed 15× speedup.

### The run

`run.py full` with the three sources, `--threshold 1.0 --ignore-syntax --workers 24 --estimate 1200`. Run name `full-mantis-syntaxfree-ids-models-catalog-j1`. One complete session, no errors.

- **Wall time: 23.4 minutes** (1,406 s), 1,887 notes/s, against the task's 10–20 minutes and the probe's 17.5. The probe assumes a 15× speedup at 24 workers; the run got about 20× on CPU seconds (28,139 worker CPU seconds), but each note took longer with 24 workers than with the probe's one pinned worker: 16,934 worker seconds for discharge summaries against the probe's 8,767, and 11,768 for radiology against 6,955. The main process also took 240 s to read the CSV files.
- **Against X10:** X10 matched one source in 8.5 minutes. Here the tokenizer was 36% of worker time on discharge summaries and 23% on radiology, against 75% and 53% in X10. Three sources with every window a candidate made matching the larger part of the work. Per-vocabulary times weren't measured (decision 8).
- **Memory:** 21.0 GiB private for all workers together at the peak.

### The answer

- **Device identifiers: none.** No note in either file contains any of the 6,841,725 identifiers, as published, with the span rules off so that GS1 IDs could match. MIMIC-IV-Note can't show how often device identifiers are written; that is for the Veterans Affairs run.
- **Model and catalog numbers: words and shorthand, not devices.** Raw, models matched in 99.8% of notes (119.6 million mentions) and catalog numbers in 73.0% (20.1 million). The top values were English words that companies registered as numbers (`AND` with 21.5 million mentions, `Right`, `Left`, `Normal`, `PATIENT`; catalog `HAS`, `Soft`, `WBC`, `PLT`). The number filters barely moved this (models 99.7%, catalog 64.6% of notes).

### Deviation 8: a third filter and capped tables (maintainer, 2026-12-22)

Shown the first tables (4,073 model and 1,724 catalog rows, half of them words), the maintainer chose to add a third named filter and to cap the tables:
- **`no_digit`** drops a value with no digit at all. Totals are now given after each stage: `raw`, `after_number_filters` (short numbers and placeholders) and `filtered` (all three). With it, models match in 25.7% of notes (1.9 million mentions) and catalog numbers in 11.3% (0.6 million). The three filters removed 98.4% of model and 97.0% of catalog mentions. Applying them and recounting every stage over every match took 45 s; the rule was added without rebuilding an index or rerunning the match.
- **Tables:** the top 50 per source after all filters (`TABLE_ROWS`), with the number of further values at the minimum and their mentions. The task asked for every value with at least 10 notes (2,102 models and 1,228 catalog numbers after all filters). `check` fails on more than 50 rows.

Even after the digit rule, the top values are clinical shorthand: units and sizes (`4 MM`, `5 mL`), lab and gas names (`CO2`, `PO2`, `SpO2`, `A1C`), what are probably chloride results written as `Cl-102`, vertebrae (`T12`, `T11`), and doses (`325-650`, `600MG`). Judged from the values and companies only, no listed value looks like a device reference.

### X10's paper point

X10's "Next: Veterans Affairs data" point now cites this result instead of the 2,000-note scan (`gmdn_report.py`, with a test). X10's results weren't rewritten with `write`: `target/wheels` now holds the `eff63a8` wheel under the same file name, so `write` would have recorded the wrong wheel in X10's provenance, and `tools/mimic/` has changed since `e785eb0`. Instead the report was written to a scratch folder, and only the changed paragraph was copied into `x10-mimic.json` and `.md`. A script checked that the totals, codes, timing and provenance are unchanged, and `gmdn_report.py check` passes.

### For the Veterans Affairs run

- **Identifiers:** worth repeating with `--ignore-syntax`; VA text may carry identifiers that de-identified MIMIC doesn't. Whether to add UPC-12 or `+`-prefixed HIBCC forms (decision 3) is open; the `+` form already matches, since the tokenizer splits it off.
- **Model and catalog numbers:** not useful alone. They would need context, such as a company or brand name within a few tokens, or a list of values reviewed by hand. Counting only values with both a letter and a digit still left clinical shorthand at the top.
- **Library:** a follow-up task could make the span rules separate options (a single number token allowed, extra punctuation inside a span), possibly per source; see question 3.

## Draft commit message (Part B)

```
Add X11 Part B: GUDID identifiers, model and catalog numbers on MIMIC

One run with three sources over all 2.65 million notes took 23.4 minutes.
No note contains a GUDID device identifier. Model and catalog numbers match
mostly words and clinical shorthand; a needs-a-digit filter, applied after
matching in 45 s, joins the number filters, and the tables list the top 50.
X10's paper point now cites this result.
```
