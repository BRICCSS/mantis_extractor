# X10: GMDN device names, a worked example and a MIMIC-IV run

**Status:** Written 2026-12-22. After the first release (M10), not part of the release plan, though the maintainer may start it earlier. Done; the report tool has since moved to `tools/gudid/` ([X11](X11-gudid-identifiers.md)), as `gmdn_report.py`, with its results in `tools/gudid/results/`.
**Assigned to:** whichever agent the maintainer chooses, in local mode on the maintainer's machine. Two parts. Part A writes the example and its test, then stops for review. Part B runs on MIMIC-IV-Note only after the maintainer has committed Part A.
**Notes:** write [notes/X10-gmdn-example.md](../notes/X10-gmdn-example.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R9.4–R9.8 (delimited input, the worked example, and the rule that a new example mapping must be checked against the source's real files), R12
- [decisions.md](../decisions.md): D5, D14
- [notes/M9a-source-agnostic-input.md](../notes/M9a-source-agnostic-input.md): the mapping format and its keys
- [examples/geonames/](../examples/geonames/README.md) and its tests [tests/python/test_example.py](../../tests/python/test_example.py) and [crates/cli/tests/example.rs](../../crates/cli/tests/example.rs): the pattern to follow
- [tests/python/test_several_sources_example.py](../../tests/python/test_several_sources_example.py): how an example's README commands and quoted files are tested
- [tools/mimic/README.md](../../tools/mimic/README.md): `run.py`, its settings, and what may and may not be committed from MIMIC

## Goal

Add a third worked example: matching text against the generic device names of the Global Medical Device Nomenclature (GMDN), as FDA's Global Unique Device Identification Database (GUDID) publishes them. Like the GeoNames example, it walks from a downloaded file to a mapping, a built index and a match.

Part B runs the example's index on all of MIMIC-IV-Note 2.2 and reports how long it took and which devices it found most often, by GMDN code and preferred name. The results are aggregate only. If the example proves interesting, it becomes another worked example in the paper. The paper itself is out of scope here.

## Background

**The data.** AccessGUDID publishes GUDID as a weekly "Delimited Full Release": a zip of pipe-delimited text files, from https://accessgudid.nlm.nih.gov/download. This example uses one file from it, `gmdnTerms.txt`, which has one row per device and its GMDN term:

| Column | Name | Use in the mapping |
|---:|---|---|
| 0 | `PrimaryDI` | not used (the device's identifier) |
| 1 | `gmdnPTName` | the preferred term |
| 2 | `gmdnPTDefinition` | not used (long text) |
| 3 | `gmdnCode` | the concept ID |
| 4 | `gmdnCodeStatus` | category, `Active` or `Obsolete` |
| 5 | `implantable` | category, `true` or empty |

**The file** in the maintainer's copy of the 2026-12-01 release (`AccessGUDID_Delimited_Full_Release_20261201`), checked on 2026-12-22 with a scratch script:
- 3.2 GB, 5,356,717 data rows after a header row; valid UTF-8; LF line endings;
- exactly 6 fields on every row; no empty `gmdnPTName` or `gmdnCode`;
- about 95,000 rows contain a `"` character, so quoting must be off;
- 13,720 distinct codes and 13,719 distinct names. Each code has exactly one name, and one name is shared by two codes. One code appears on up to 301,549 rows, and the median is 12;
- 5,079,828 rows with `Active` codes and 276,889 with `Obsolete`; 1,180,402 rows marked `implantable` `true`, and the rest empty.

Recheck these figures on the release you download and record any differences in the notes.

**The feasibility scan.** The same day, a scratch scan used exact, case-insensitive word matching against the distinct `gmdnPTName` values. It covered the first 1,000 notes of `discharge.csv` and the first 1,000 of `radiology.csv`.
- **Discharge:** 20 names matched, in 59 notes.
- **Radiology:** 7 names matched, in 22 notes.

Almost every match was a real device, for example incentive spirometer, intra-aortic balloon pump, gastric band, gastrostomy tube and aneurysm clip. Matches were few because GMDN names are formal. 54% have comma qualifiers ("Breast pump, electric"), they are long (median about 5 words), and some use British spelling ("anaesthesia"). This example uses the default threshold to see how much of that gap approximate matching closes without any change to the names.

## Decisions already made

Maintainer, 2026-12-22:

1. **Variant forms are out of scope.** The mapping uses `gmdnPTName` as it is. No dropped comma qualifiers, reordered words, abbreviations or synonyms. A small Python script that writes a transformed file for the mapping may follow as its own task. It would be a separate utility, not part of Mantis Extractor, showing how users can transform a file before building an index.
2. **The library's default threshold only** (Jaccard 0.9, `DEFAULT_THRESHOLD`), in the example and in Part B. Don't set `threshold` in the config or in `example.py`, so the default applies. The README says which value that is.
3. **Keep every code,** `Active` and `Obsolete`, with the status as a category. There is no `keep_if`.
4. **Real GMDN names may be quoted** in the README's sample output and in Part B's results, with attribution (question 1). The test fixture is synthetic.
5. **Minimum count 10, by notes.** Part B's results keep a GMDN code only if it matched in at least 10 distinct notes over both files together. Mention counts are shown beside the note counts. As in X1, totals and distinct counts still count every match, and the results say how many codes and mentions the rule left out.
6. **Part B is in this task,** after Part A is reviewed and committed.

## Part A: the example and its test

No library, CLI or Python package code changes. If the example needs any, stop and write the question in the notes.

### 1. The example, in `docs/examples/gmdn/`

| File | What it is |
|---|---|
| `README.md` | The walkthrough. |
| `gmdn.toml` | The mapping for `gmdnTerms.txt`. |
| `extractor.toml` | A `match --config` file with one `[[source]]`, `name = "gmdn"`, `type = "mapping"`, and no `threshold`. |
| `example.py` | The same in Python, short, like the GeoNames `example.py`. It prints each match's `qualified_id`, text, preferred term and categories. |

**The mapping,** following the GeoNames mapping's style and comments:
- `path = "gmdnTerms.txt"`, `delimiter = "|"`, `header = true`, `quoting = false`, `columns = 6`;
- `id = "gmdnCode"`;
- `terms = [{ column = "gmdnPTName", preferred = true }]`;
- `categories`: `gmdnCodeStatus` with prefix `status:`, and `implantable` with prefix `implantable:`. Empty values are skipped, so a device that isn't marked implantable gets no `implantable:` category;
- `required = ["gmdnPTName", "gmdnCode"]`;
- a header comment naming the file and the release, with the attribution (question 1).

All 5.4 million rows are read. Rows with the same `gmdnCode` add to one concept, so the index has one concept per code. Check that the built index holds 13,720 concepts (or the count for your release), and that each has one term.

**The README,** in the GeoNames example's style:
1. **What the example does,** and the files in the folder.
2. **Download.** Link the AccessGUDID download page, https://accessgudid.nlm.nih.gov/download. Say to take the Delimited Full Release, unzip it (R9.7: no compressed input), and put `gmdnTerms.txt` beside the mapping. Name the release used for the README's output. Add any other link, such as GUDID's data dictionary or the GMDN Agency's site, only after opening it and checking that it is the right page. Record each link and the date checked in the notes.
3. **Look at the columns.** Show the table above, and say why quoting is off and the header is on. Show a few lines of the file, with the definition column cut short.
4. **The mapping,** quoted in full, with what each key does. Say that rows add to their code's concept, so 5.4 million rows become about 13,700 concepts.
5. **Build an index and match from the command line.** Run `build --mapping`, then `match --index`, on one synthetic sentence written for the example (not taken from any note). Add one paragraph on what building the full file costs, measured as the GeoNames example's build table was: release build, wall time, peak memory and index size, with the machine named.
6. **Match with a config file:** `extractor.toml`, quoted in full.
7. **Match from Python:** `example.py`, quoted in full.
8. **What a match means and what the mapping can't do.** A match means the text holds something close to a GMDN preferred name. GMDN names are catalog names, so clinical shorthand doesn't match: "PICC", "G-tube", "Foley" and "pacemaker" against "Single-chamber implantable pacemaker, rate-responsive". Adding such forms means writing a transformed file before building (decision 1). Say that this is up to the user's own script, and don't write one.
9. **Attribution** (question 1).

The sample sentence names a few devices whose GMDN names appear in the real file, some written exactly and some reordered or with a qualifier dropped. That way the output shows what the default threshold finds and what it misses. Get the README's output from the real `gmdnTerms.txt`, and record its release name, download date and SHA-256 in the notes. As in the GeoNames example, `example.py` can take another sentence as an argument.

### 2. The fixture, `crates/core/tests/fixtures/synthetic/gmdnTerms.txt`

The fixture is a small file in the real file's exact format: the same header, pipe-delimited, 6 fields, LF line endings. It has 15 to 30 rows that are made up entirely:
- **Codes:** `9000001` onward. **Device IDs:** 14 digits starting with `99`. **Names and definitions:** device-like but invented, and never copied from GMDN.
- **Several rows per code,** so the test shows rows collapsing into one concept.
- **A `"` in a definition,** so the test shows that quoting is off.
- **At least one `Obsolete` code and some `implantable` `true` rows.**
- **One name on two codes,** as the real file has.

### 3. The test, `tests/python/test_gmdn_example.py`

Model it on [test_example.py](../../tests/python/test_example.py) and [test_several_sources_example.py](../../tests/python/test_several_sources_example.py). It runs offline on the fixture, copied in as `gmdnTerms.txt`.
- **`example.py` runs** with a sentence that names fixture devices, and prints the expected lines. The expected values are in the test.
- **The config through the CLI:** `match --config extractor.toml` gives the same matches as `example.py`. Skip with a message if the CLI is missing, as the other example tests do.
- **Rows collapse into concepts:** the index built from the fixture has one concept per fixture code, with the expected categories, including no `implantable:` category where the column is empty.
- **The README's code runs:** its `python` blocks and the `console` commands that can run on the fixture. The README's output comes from the real file and can't be checked in CI. Mark it in the README as coming from the named release. In the test, check only that its lines have the shape `gmdn:<digits>`.
- **The README quotes every file in full,** as `test_readme_quotes_every_file_in_full` does.

Comments name where each expected result comes from: this task file for the mapping, and M9a's notes for row and category handling.

Run every command in [AGENTS.md](../../AGENTS.md), then **stop for the maintainer's review.**

Estimate: 2 to 3 hours.

## Part B: the MIMIC-IV-Note run

### Rules for MIMIC data

MIMIC-IV-Note is credentialed data under the PhysioNet data use agreement. Only the maintainer reads note text.
- Never open, print or log note text, matched strings, or `note_id`, `subject_id` or `hadm_id`, and never put them in a message.
- Use only scripts that read the notes and return counts, timings and hashes, as `tools/mimic/run.py` does.
- Work files go under `target/` (ignored by git).

### Setup (untimed)

- **The commit:** `git status` shows no changes under `crates/`, `python/`, `tools/mimic/`, `tools/gmdn/`, the Cargo files, `pyproject.toml` or `uv.lock`. Build the release wheel and install it in the `mantis-compare-p6` environment, as [tools/mimic/README.md](../../tools/mimic/README.md) says. Record the commit and the wheel's SHA-256.
- **The index:** run `build --mapping docs/examples/gmdn/gmdn.toml` on the real `gmdnTerms.txt`, through `tools/retrieval-eval/measure_command.py`, writing to `target/gmdn/gmdn.mantis`, with default settings. Record the build's wall time, peak memory and the index size. Never commit the index.
- **The machine:** the i9-12900K, 128 GB RAM, Windows 11 Pro, with nothing else heavy running.

### Run

Use `tools/mimic/run.py full` with `--mantis-index target/gmdn/gmdn.mantis` and its own `--work target/gmdn-mimic`, at 24 workers. Everything else stays at `run.py`'s settings (the medspaCy tokenizer, QuickUMLS's stopwords, window 5, minimum length 3, best match), apart from the threshold. Pass `--threshold` with the library default, so the run matches the example (decision 2). The times are then comparable with X1's and M11's UMLS runs on the same notes.

If `run.py full` doesn't work unchanged with an index that isn't UMLS, stop and write what fails in the notes. Don't change `run.py`.

Estimate: well under M11's 25.6 minutes for UMLS, since the index is far smaller. Keep `run.py`'s time limit.

### Report, `tools/gmdn/`

Write a small `report.py`, with a `README.md` giving the commands. It reads the counts `run.py full` left in its work folder: matches and notes per concept, per file. It takes each code's preferred term and categories from the index, through `mantis_extractor`, never from note text. It writes `tools/gmdn/results/x10-mimic.md` and `x10-mimic.json`. Use the standard library and `mantis_extractor` only. Put tests in `tools/gmdn/tests/`, on made-up counts. They check the minimum-count rule and that the output has no identifier columns, text columns or local paths.

The results hold:
- **Timing:** the build (wall time, peak memory, index size), and the run (wall time, notes per second, per file and in total), with the worker count.
- **Totals:** notes read; notes with at least one match; mentions; distinct codes matched, per file and in total. These count every match, including codes under the minimum.
- **Top devices:** a table of every code with at least 10 notes, sorted by notes and then by code. Columns: `gmdnCode`, preferred term, `status:`, `implantable:`, notes, mentions, and notes per file. Also give the number of codes and mentions left out by the minimum.
- **Provenance:** the commit and the wheel's SHA-256; the commands, as run; the GUDID release name, `gmdnTerms.txt`'s SHA-256 and download date; the SHA-256 of `discharge.csv` and `radiology.csv`; the Python, spaCy, medspaCy and rustc versions; the machine and the date.

Before staging the results, run a check like `tools/mimic/check_results.py` on them: no rows under the minimum, no identifiers, no text columns, no local paths. Reuse `check_results.py` if it fits without changes. Otherwise add the check to `report.py`.

### For the notes

- What the default threshold found that the exact scan in [Background](#background) didn't, in aggregate terms only: the number of codes matched, and which kinds of devices lead the table.
- Whether matches look like false positives, judged from the preferred terms and counts alone. For example, a GMDN name that is also an everyday phrase. Only the maintainer may check matches against note text.
- Whether this looks worth a worked example in the paper, and what a variant-forms script (decision 1) would most likely add.

## Allowed dependencies

None new.

## Out of scope

- Library, CLI and Python package code. `tools/mimic/` may be read and run, but not changed.
- Variant forms of any kind (decision 1), and the transformation utility.
- Other GUDID files and columns: `device.txt` brand names, model and catalog numbers, company names, and device identifiers. The feasibility scan found almost no identifiers in MIMIC and very noisy brand names.
- Thresholds other than the default, and comparisons with QuickUMLS.
- The paper, the project README, guides, `plan.md`, `requirements.md` and `decisions.md`.
- Committing any GUDID or GMDN data other than the synthetic fixture, any index, or any MIMIC-derived data besides the aggregate results above.
- Any git commit, push or branch.

## Done when

- The example is in `docs/examples/gmdn/`, its README quotes every file in full, and it runs on the real `gmdnTerms.txt` and on the fixture.
- `tests/python/test_gmdn_example.py` and `tools/gmdn/tests/` pass, and every command in AGENTS.md passes.
- Part A is reviewed and committed.
- Part B's results are in `tools/gmdn/results/` and pass the check, with aggregate numbers only.
- The notes give the file checks against [Background](#background), the links and the dates they were checked, the build and run times against the estimates, any deviation, and a draft commit message for each part (plain description, no attribution).

## Questions for the maintainer

1. **Attribution and terms of use.** What does the README say about where the names come from? Proposed: GMDN terms are the property of the GMDN Agency (https://www.gmdnagency.org), and GUDID publishes them through AccessGUDID (NLM and FDA). Check the wording against the AccessGUDID download page and GMDN's terms before Part A is committed. The same wording goes in the mapping's header comment and in Part B's results.
2. **Name of the folder and the source.** Proposed: `docs/examples/gmdn/`, with source `gmdn`, so IDs look like `gmdn:12345`. The alternative is `gudid`, since the file comes from GUDID. But the concepts are GMDN's, and a later example might use other GUDID files.
