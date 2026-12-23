# X11: GUDID device identifiers, model and catalog numbers on MIMIC-IV-Note

**Status:** Written 2026-12-22. Not part of the release plan. Follows [X10](X10-gmdn-example.md). Done 2026-12-22 (Part A `eff63a8`, Part B `08ba846`); results in [tools/gudid/results/x11-mimic.md](../../tools/gudid/results/x11-mimic.md). Part B adds `--ignore-syntax` (question 3 in the notes), a needs-a-digit filter and tables capped at 50 rows.
**Assigned to:** whichever agent the maintainer chooses, in local mode on the maintainer's machine. Two parts. Part A moves X10's tool, lets `run.py` match several indexes in one run, and writes the mappings, the report and their tests, then stops for review. Part B builds the indexes and does one run on MIMIC-IV-Note only after the maintainer has committed Part A.
**Notes:** write [notes/X11-gudid-identifiers.md](../notes/X11-gudid-identifiers.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [tasks/X10-gmdn-example.md](X10-gmdn-example.md) and [notes/X10-gmdn-example.md](../notes/X10-gmdn-example.md): the GMDN run this one follows, and its rules for MIMIC data
- [tools/gmdn/](../../tools/gudid/README.md) (now `tools/gudid/`): the report and results that move in Part A
- [tools/mimic/README.md](../../tools/mimic/README.md) and [run.py](../../tools/mimic/run.py): the runner this task extends, and what may and may not be committed from MIMIC
- [python/mantis_extractor/spacy_component.py](../../python/mantis_extractor/spacy_component.py): its docstring and `effective_cross_source` (several sources, `result_type`, and how `"ents"` resolves overlaps between sources)
- [notes/M5-several-sources.md](../notes/M5-several-sources.md) and [tasks/X7-several-sources-example.md](X7-several-sources-example.md): several sources in one pass, and the check that each source finds what it would find alone
- [notes/M9a-source-agnostic-input.md](../notes/M9a-source-agnostic-input.md): the mapping format, including `keep_if` and `empty`
- [requirements.md](../requirements.md): R9.4–R9.8, R12; [decisions.md](../decisions.md): D5

## Goal

X10 matched GMDN's generic device names in every MIMIC-IV note in 8.5 minutes. This task asks a sharper question with the same machinery: **do MIMIC-IV notes contain the identifiers of specific devices?** Three exact-match vocabularies from the same GUDID release:

- **device identifiers** (barcode IDs, GS1 and HIBCC) from `identifiers.txt`;
- **model numbers** (`versionModelNumber`) from `device.txt`;
- **catalog numbers** (`catalogNumber`) from `device.txt`.

At Jaccard 1.0 every match is exact. The result replaces X10's weaker statement for the paper, which rests on a scan of 2,000 notes ("found no number of the length of a GUDID device identifier"), with a count over all 2.65 million notes. It also prepares the planned Veterans Affairs run with the same files.

## Background

From the maintainer's copy of the 2026-12-01 release (`AccessGUDID_Delimited_Full_Release_20261201`), checked on 2026-12-22 with scratch scripts. Recheck these on the release you use, and record any differences in the notes.

**`identifiers.txt`:** header `PrimaryDI|deviceId|deviceIdType|deviceIdIssuingAgency|containsDINumber|pkgQuantity|pkgDiscontinuedate|pkgStatus|pkgType`.
- **Size:** 6,919,216 rows and 6,841,725 distinct `deviceId` values. On 5,295,328 rows, `deviceId` equals `PrimaryDI`.
- **Types:** Primary 5,295,312, Package 1,131,183, Unit of Use 317,479, Secondary 86,747, Previous 50,608, Direct Marking 37,887.
- **Agencies:** GS1 6,071,421, all 14-digit numbers. HIBCC 847,486, alphanumeric and 9 to 19 characters long, stored without the leading `+` that a barcode prints. NDC/NHRIC 220; ICCBBA 89.

**`device.txt`:** 5,295,312 rows, one per primary device.

| | `versionModelNumber` | `catalogNumber` |
|---|---:|---:|
| Distinct values | 4,581,656 | 2,696,637 |
| All digits | 539,147 | 390,905 |
| All digits, 4 or fewer | 10,679 | 10,082 |
| Same value used by more than one company | 136,800 | 88,367 |
| Most shared values | `1` (459 companies), `1.0`, `2`, `N/A` | `N/A`, `1`, `NA`, `1001`, `1000`, `2010` |

2,157,734 values appear in both columns. About 170,000 model numbers and 28,000 catalog numbers have more than 5 tokens, so at the default window they can't match whole.

**The X10 feasibility scan** looked at the first 1,000 notes of each file and found no run of 12 to 14 digits at all.

## Decisions already made

Maintainer, 2026-12-22:

1. **Threshold 1.0,** exact matching, for all three vocabularies.
2. **Identifiers, model numbers and catalog numbers,** as three separate vocabularies.
3. **Exact forms only.** Values are matched as GUDID publishes them. A GS1 ID written as a 12-digit UPC, or a HIBCC ID with its `+`, isn't added as a variant (as in X10, decision 1). How the pipeline tokenizes the published forms is checked in Part A.
4. **Keep everything in the indexes, and filter after matching.** No value is dropped before the build. The report filters matched model and catalog numbers that are made only of digits and punctuation with 4 or fewer digits (`1000`, `1.0`, `2-1`), and reports both the raw and the filtered figures. The point is to show that matching the whole corpus with all the noise is fast enough that cleaning up afterwards is practical (question 1).
5. **Concepts:**
   - **Device identifiers:** `PrimaryDI` is the concept and `deviceId` the term. Categories are the ID type (`type:`) and issuing agency (`agency:`).
   - **Model and catalog numbers:** the number itself is the concept and the term. The company names are categories (`company:`), so a number shared by several companies is one concept with several categories.
6. **No corpus-wide count of ID-shaped strings.** The results report matches against GUDID only.
7. **Consolidate under `tools/gudid/`.** X10's `tools/gmdn/` moves there, and this task's mappings, report and results go beside it.
8. **One run with three sources.** All three indexes are matched in one pass over the notes, so every note is tokenized once, not three times. That needs a small change to `tools/mimic/run.py` (section 2). The run shows the several-sources feature on real data at full scale. Its time is for the three vocabularies together; per-vocabulary times aren't measured.
9. **The paper's worked example for several sources.** This run is the one the paper uses to show matching several vocabularies in one pass. The X7 example shows the feature on synthetic text; this one shows it on a real corpus. The results present it that way (section 5).

## Part A: the move, `run.py`, the mappings and the report

No library, CLI or Python package changes. The only change to `tools/mimic/` is section 2. If something needs more, stop and write the question in the notes.

### 1. Move `tools/gmdn/` to `tools/gudid/`

- **Files:** move them with `git mv`, so history follows: `report.py` becomes `gmdn_report.py`, and `tests/test_report.py` becomes `tests/test_gmdn_report.py`. Rename both, because this task's report goes in the same folder. That also lets `tools/gudid/tests` and `tools/mimic/tests` run in one pytest call, which today fails because both have a `report` module.
- **Results:** `results/x10-mimic.md` and `.json` move unchanged.
- **References:** update every reference to `tools/gmdn`: the script's own docstring, `COMMANDS` and README, the X10 notes, the X10 task file, `docs/plan.md`'s X10 row, and the results' relative links.
- **Regenerate X10's results** with `gmdn_report.py write --commit e785eb0` (the run's commit), so the recorded commands name the new path. Check that every count in `x10-mimic.json` is unchanged, and say so in the notes.
- **README:** `tools/gudid/README.md` gets one section per run, X10's and X11's.

### 2. Several indexes in one `run.py` run

Today `run.py` builds a pipeline with one source, named `umls`, and counts `doc.ents` by label, which is the bare concept ID. Change it so that `--mantis-index` can be given more than once, as `NAME=PATH` (for example `ids=target/gudid/identifiers.mantis`). A single path with no name keeps today's behavior exactly.

**Each source must count as if it ran alone.** This is the important part.
- In `"ents"` mode, the component resolves overlaps across sources by source order (`effective_cross_source`). Where two sources match the same span, only the first is kept. 2,157,734 values are both model and catalog numbers, so in `"ents"` mode the second source would lose those matches.
- So, with more than one source, `run.py` uses `result_type="group"` with no cross-source mode. Each source then resolves overlaps only within itself.
- Count per source from the span group. Use one span per group (the first entry, as `"ents"` would take). Key every count by `qualified_id` (`source:concept_id`), so the shards keep the sources apart.
- With one source, keep `"ents"` and today's keys, so X1's and X10's work folders and reports still read the same.

**Tests,** in `tools/mimic/tests/test_run.py`, on synthetic data with `spacy.blank("en")` as the existing tests do:
- **One source is unchanged:** the same counts, keys and per-note digests as before the change.
- **Three sources equal three single runs:** on made-up notes with fixture indexes, the per-source counts of one run with three sources equal those of three one-source runs (M5's P2). Include a value that two sources both match on the same span, and check that both count it.
- **Argument parsing:** `NAME=PATH`, a bare path, duplicate names, and a mix of the two forms (an error).

Keep the change small and say in the notes what it touched. The run name gains the source names, so it can't collide with X1's or X10's runs. `report.py` and `check_results.py` in `tools/mimic/` don't change.

### 3. The mappings, in `tools/gudid/mappings/`

They read files in `tools/gudid/data/`: `identifiers.txt` and `device.txt`, unzipped from the release. Make sure that folder is ignored by git, and never commit its contents.

- **`identifiers.toml`:**
  - pipe-delimited, header on, quoting off, 9 columns;
  - `id = "PrimaryDI"`, `terms = [{ column = "deviceId", preferred = true }]`;
  - `categories`: `deviceIdType` with prefix `type:`, `deviceIdIssuingAgency` with prefix `agency:`;
  - `required = ["PrimaryDI", "deviceId"]`.
- **`models.toml`:**
  - `device.txt`, pipe-delimited, header on, quoting off, 34 columns;
  - `id = "versionModelNumber"`, `terms = [{ column = "versionModelNumber", preferred = true }]`;
  - `categories`: `companyName` with prefix `company:`;
  - `keep_if = [{ column = "versionModelNumber", empty = false }]`, so a device without a model number is skipped rather than an error. Check the exact `keep_if` syntax in M9a's notes.
- **`catalog.toml`:** the same for `catalogNumber`.

Check two things against the real files and write the answers in the notes:
- whether a mapping accepts the same column as `id` and as a term (if not, stop and ask);
- whether `device.txt`'s quoting and column count hold on every row.

**Build every index with `--lowercase`.** HIBCC IDs and model numbers contain letters, and notes may write them in another case. At 1.0 that changes nothing else.

### 4. How the pipeline sees these values

Before any run, pass synthetic sentences through `tools/mimic/run.py`'s own `build_pipeline`, with the three sources as section 2 builds them, at threshold 1.0, with indexes built from the synthetic fixtures (section 6). Do the published forms match whole?
- a 14-digit GS1 ID alone, after `(01)`, and inside `(01)…(17)…` barcode text;
- a HIBCC ID with and without a leading `+`, and followed by a `/` and more characters;
- model numbers with hyphens, dots and slashes (`5076-52`, `010.7179`, `AB/12`), and with letters in another case;
- a value with more than 5 tokens (it shouldn't match at window 5; record it).

Write what matches and what doesn't in the notes. Use it to say, in the results, what "no matches" does and doesn't rule out. This is a check of the pipeline, not a change to it.

### 5. The report, `tools/gudid/ids_report.py`

It reads the one `run.py full` work folder (Part B) and writes `tools/gudid/results/x11-mimic.md` and `.json`. Use the standard library and `run.py`'s shard reader only, as `gmdn_report.py` does. It splits the counts by source from their `qualified_id` keys.

**For the run as a whole:** the wall time, notes per second, worker count, peak memory, and the tokenizer's share of worker time. Compare it with X10's 8.5 minutes for one source.

**Per vocabulary** (identifiers, models, catalog):
- **Build:** wall time, peak memory, index size, concepts and terms.
- **Raw totals,** counting every match: notes with a match, mentions and distinct concepts, per file and in total.
- **Filtered totals** for models and catalog: the same after dropping concepts made only of digits and punctuation with 4 or fewer digits. Also how many concepts and mentions the filter dropped, and how long the filter took. The time is expected to be tiny; it supports decision 4.
- **The table:** every concept with at least 10 notes over both files, after the filter, sorted by notes and then by value. Columns:
  - for identifiers: `PrimaryDI`, brand name and company (from `device.txt`), the `type:` and `agency:` categories, notes, mentions, and notes per file;
  - for models and catalog: the value, the number of companies and up to three company names, notes, mentions, and notes per file.
- **What a match means,** from section 4: which forms the run can and can't find.
- **For the paper,** written by the report so a rerun keeps it:
  - **A worked example of several sources** (decision 9): three vocabularies, about 14 million terms together, with different concept schemes (a device per `PrimaryDI`, a value per model or catalog number) and their own categories, matched in one pass over 2.65 million notes. Give the run time, and say how the output keeps the sources apart (`source`, `qualified_id`). Say that each source finds what it would find alone (section 2's test), and that a value matched by two sources on the same span counts for both.
  - the identifier result over the whole corpus, even if zero;
  - the share of model and catalog matches the filter removed, and how long the filter took. Then update X10's "For the paper" text in `gmdn_report.py`, which now cites a 2,000-note scan, to point to this result. Regenerate X10's results again.
- **Provenance,** as in X10: the commit given with `--commit`, the wheel, the GUDID release and the SHA-256 of `identifiers.txt` and `device.txt`, MIMIC's hashes, versions, the machine, and the commands with local paths as placeholders.

**Matched values are vocabulary entries.** At 1.0 a model number's concept ID is also the text that matched. These values come from GUDID, a public vocabulary, so listing them is like listing a GMDN term. Only values seen in at least 10 notes are listed, as in X10. In Part B, show the maintainer the table before it's committed, in case a listed value looks like something other than a device number.

A `check` command, as in `gmdn_report.py`, fails on identifier keys (`note_id`, `subject_id`, `hadm_id`, `rows`, `text` and so on), local paths, unexpected columns and rows under the minimum. `write` runs it too.

### 6. Fixtures and tests

- **Fixtures** in `tools/gudid/tests/fixtures/`: small, made-up `identifiers.txt` and `device.txt` in the real formats, with the real headers.
  - **IDs:** GS1-style 14-digit IDs starting with `99`; HIBCC-style IDs starting with `+H999` in text and `H999` in the file.
  - **Model and catalog numbers:** invented, including short all-digit ones (`1000`) and placeholders (`N/A`), and one value shared by two made-up companies.
- **Tests** in `tools/gudid/tests/test_ids_report.py`, on made-up counts as `test_gmdn_report.py` does:
  - the mappings build from the fixtures, with the expected concept and term counts and categories;
  - the post-match filter, with examples on each side of the line: `1000`, `1.0`, `2-1` and `12345` dropped or kept as decision 4 says;
  - the minimum of 10 notes after the filter;
  - raw and filtered totals;
  - counts split by source from `qualified_id` keys;
  - a `write` round trip that passes the check, and the check finding each kind of problem.
- **`run.py`'s tests** are in section 2.

Run every command in [AGENTS.md](../../AGENTS.md), plus `uv run pytest tools/gudid/tests tools/mimic/tests` in one call. Then **stop for the maintainer's review.**

Estimate: 3 to 5 hours.

## Part B: the indexes and the run

The same rules for MIMIC data as X10: never open, print or log note text, matched strings in context, or MIMIC identifiers; use only scripts that return counts; work files go under `target/`.

### Setup

- **The commit:** a clean tree under the paths `gmdn_report.py`'s `git_commit` watches. Build the release CLI and wheel, install the wheel in `mantis-compare-p6`, and record the commit and the wheel's SHA-256.
- **Indexes:** build all three through `tools/retrieval-eval/measure_command.py`, with `--lowercase`, into `target/gudid/`. Give the CLI as an absolute path (see the X10 notes). Never commit them.
  - Expect minutes, not seconds, and several GiB of peak memory. For comparison, GeoNames `allCountries` P and A (5.8 million places) took 56 s and 3.9 GiB.
  - If a build takes more than 15 minutes or 32 GiB, stop and write it in the notes.
- **Inputs:** copy X1's `target/mimic/inputs.json` into the work folder, after checking both CSV hashes again, as X10 did.
- **Memory:** each of the 24 workers opens all three indexes, memory-mapped. Before the full run, run `run.py probe` or a short `scale` on the probe sample with the three sources. Check that the workers' memory and the time per note look reasonable, and use them for the run's estimate. If total private memory would pass 64 GiB, stop and write it in the notes.

### The run

One `run.py full` with all three sources:

```console
python tools/mimic/run.py full --mimic-dir "$MIMIC" --work target/gudid-mimic \
    --mantis-index ids=target/gudid/identifiers.mantis \
    --mantis-index models=target/gudid/models.mantis \
    --mantis-index catalog=target/gudid/catalog.mantis \
    --threshold 1.0 --workers 24 --estimate 1200
```

Estimate: 10 to 20 minutes. X10 took 8.5 minutes for one source, mostly the tokenizer, and this run tokenizes once. Exact retrieval is cheap, but three sources each generate and look up spans, and models and catalog will produce many more matches to collect. Keep `run.py`'s time limit.

Then `ids_report.py write --commit <the commit>` and `check`. Show the maintainer the tables before staging.

### For the notes

- **The answer:** how many notes contain a GUDID device identifier, per file, in total and by agency.
- **Noise:** how much of the model and catalog matches the filter removed, and what remains at the top of each table. Judge from the values and companies only.
- **Timing:** the run time against X10's single source, and what three sources and their matches added.
- **Next:** what the Veterans Affairs run should change. For example, whether UPC-12 or `+`-prefixed HIBCC forms are worth adding there (decision 3), and whether model numbers need a company name nearby to count.

## Allowed dependencies

None new.

## Out of scope

- Library, CLI and Python package code, and any `tools/mimic/` change beyond section 2.
- Per-vocabulary run times (decision 8).
- Variant forms (UPC-12, `+` HIBCC, `(01)`-prefixed strings as their own terms), and filtering before the build.
- A count of ID-shaped strings that ignores GUDID (decision 6).
- Thresholds other than 1.0, and GMDN at 1.0.
- A worked example in `docs/examples/` for these files.
- Veterans Affairs data.
- Committing GUDID files, indexes, or anything from MIMIC other than the aggregate results above.
- Any git commit, push or branch.

## Done when

- `tools/gmdn/` is now `tools/gudid/`. Its references are updated, X10's results are regenerated with unchanged counts, and both test folders pass in one pytest call.
- `run.py` matches several indexes in one run, each counted as if alone, and one index works exactly as before. Its tests pass.
- The three mappings build from the real files and from the fixtures. Section 4's checks are in the notes.
- Part A is reviewed and committed.
- Part B's results are in `tools/gudid/results/x11-mimic.md` and `.json`, pass the check, and were shown to the maintainer before staging. X10's "For the paper" now points to them.
- The notes give the file checks against Background, the build and run times against the estimates, any deviation, and a draft commit message for each part (plain description, no attribution).

## Questions for the maintainer

1. **"4 or fewer digits."** Proposed: drop a matched value made only of digits and punctuation, with at most 4 digits (`1000`, `1.0`, `2-1`), and keep any value with a letter (`A12`). Placeholders such as `N/A` and `NA` have no digits, so this rule keeps them. Should they be dropped too? Proposed: yes, by a second, named filter, with its own counts in the results.
2. **Model numbers across companies.** A value like `5076` is one concept, carrying every company that uses it. The table shows how many companies and up to three names, because a match in a note can't say which company's device is meant. Is that enough for the paper?
