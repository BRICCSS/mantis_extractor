# X10 notes: GMDN device names example

Part A done on 2026-12-22 and committed as `e785eb0`. Part B (the MIMIC-IV-Note run) done the same day, at that commit; see [Part B](#part-b-the-mimic-iv-note-run) at the end. The tool has since moved to `tools/gudid/` in [X11](../tasks/X11-gudid-identifiers.md): `tools/gmdn/report.py` is now `tools/gudid/gmdn_report.py`, its tests `tools/gudid/tests/test_gmdn_report.py`, and its results `tools/gudid/results/`. Paths below are as they were at the time.

## Summary

New files:
- `docs/examples/gmdn/gmdn.toml`: the mapping for `gmdnTerms.txt`. Pipe-delimited, header on, quoting off, 6 columns. `gmdnCode` is the ID and `gmdnPTName` the preferred term. Categories are `status:` and `implantable:`, and both name and code are required. There is no `keep_if`.
- `docs/examples/gmdn/extractor.toml`: one `[[source]]` named `gmdn`, with `lowercase = true` and no threshold.
- `docs/examples/gmdn/example.py`: builds the index (lowercase, source name `gmdn`), opens it, and matches at the default threshold. It prints the ID, text, matched term, similarity and categories.
- `docs/examples/gmdn/README.md`: the walkthrough (download, columns, mapping, CLI, config, Python, what a match means, attribution). It quotes every file in full.
- `crates/core/tests/fixtures/synthetic/gmdnTerms.txt`: 16 made-up rows in the real format, with codes `9000001`–`9000008` and device IDs starting with `99`. Several rows share a code, a definition contains `"`, there are two `Obsolete` codes and some `implantable` `true` rows, and one name is on two codes.
- `tests/python/test_gmdn_example.py`: 6 tests (below).

No library, CLI or package code changed.

## Checks of the file against the task's Background

Release `AccessGUDID_Delimited_Full_Release_20261201`. The file was copied from the maintainer's download (file date 2026-12-01). `gmdnTerms.txt` SHA-256: `a9b711193f34c5b0aa2b6d631874342bfc77416a2baa75866a39a45a753df321`.

Every figure in Background matched: 5,356,717 rows, valid UTF-8, LF line endings, 6 fields everywhere, and 13,720 codes with 13,719 names. The built index reports `concept_count` 13,720 and `term_count` 13,719, since the shared name is one term.

## Build cost (the README's figure)

Release CLI at the committed HEAD. Two builds through `tools/retrieval-eval/measure_command.py`, with `build --mapping gmdn.toml --output gmdn.mantis --source-name gmdn --lowercase`:

| Build | Wall time | Peak working set | Peak private | Index data file |
|---|---:|---:|---:|---:|
| 1 | 6.6 s | 34 MiB | 31 MiB | 9,362,640 bytes (8.9 MiB) |
| 2 | 6.4 s | 32 MiB | 30 MiB | same size |

Machine: Intel i9-12900K, 128 GB RAM, Windows 11 Pro.

## Links checked (2026-12-22)

- https://accessgudid.nlm.nih.gov/download: the delimited files aren't in the main list. They are under "Supplemental Downloads", "Delimited .TXT Files", which leads to https://accessgudid.nlm.nih.gov/download/delimited. The latest is `AccessGUDID_Delimited_Full_Release_20261201.zip` (409 MB), and the one before is dated 2026-11-02. The link is labelled "Monthly Delimited". **The task file says "weekly"; that's wrong, and the README says "about monthly".**
- https://accessgudid.nlm.nih.gov/terms: AccessGUDID's terms of use (quoted under question 1).
- https://www.gmdnagency.org and https://www.gmdnagency.org/copyright/: the GMDN Agency's own site and its copyright notice.

## Deviations

- **`lowercase = true`** in the build, the config and `example.py`. The task said "default settings". Without it, a capitalized GMDN name ("Incentive spirometer") and lowercase text differ in their character trigrams. The task's Part B build should use `--lowercase` too.
- **README definitions removed.** The sample rows in step 2 show `...` in place of the definition, which the task asked to show cut short. This keeps GMDN text in the repository to a minimum while question 1 is open.
- **Attribution wording** has changed from the task's proposal, to follow AccessGUDID's terms: the GMDN® trademark notice, "under licence from the GMDN Agency", and NLM's suggested "uses publicly available data from NLM" with its disclaimer. The mapping's header comment keeps the shorter wording. It is quoted in the README, so changing it means changing both.
- **Section numbering:** the README has 7 numbered sections plus Attribution. The task listed 9 items, and "look at the columns" and the build-cost paragraph are folded into sections 2 and 4.

## Findings for the README and Part B

These come from trying phrases against the real index at the default 0.9. Only synthetic phrases were used, and no MIMIC text.
- **Plurals match:** "gastrostomy tubes" scores 0.93 and "aneurysm clips" 0.92.
- **Reordered names don't match:** "electric breast pump" scores 0.68 against "Breast pump, electric".
- **A hyphen is enough to miss:** "peripherally inserted central venous catheter" scores 0.87.
- **Shorthand finds nothing:** "PICC line", "Foley catheter", "VP shunt", "pacemaker".
- **Names with commas never match, even verbatim.** By default spans stop at a comma (`stop_at_invalid_middle`, D12 item 2), and about 54% of GMDN names have one. Python can turn the rule off; the CLI and the config can't. I kept the default and explained it in the README.
- **Long names can't match whole.** 39% of GMDN names have more than 5 words, the default `window`. The README says so.

Part B's coverage will therefore be limited to short names without commas, and their plurals. That is worth knowing before reading its table.

## Tests

`tests/python/test_gmdn_example.py`, all on the fixture:
1. `example.py` prints the expected lines. These cover an exact match, case folding, one name on two codes, a plural, and a comma name that isn't matched.
2. `match --config` equals `example.py` (IDs, offsets, text, categories).
3. 16 rows give 8 concepts and 7 terms, with the right categories, including none for an empty `implantable`.
4. The fixture has the real header (equal to the README's), 6 fields, a literal `"`, and no CRLF.
5. The README's console commands run on the fixture, and its real-data outputs have the right shape and offsets.
6. The README quotes every file in full.

Every AGENTS.md command passes. pytest gives 152 passed and 1 skipped; the skip is the existing slow test in `test_parallel.py`.

## Questions

1. **Reuse of GMDN names. Answered by the maintainer on 2026-12-22: option (a).** Keep real names with the attribution. The files are easy to get, and the maintainer will check with agency partners later. The details as they stood:
   - **AccessGUDID's terms** say: "GMDN® is a registered trademark of The GMDN Agency. All rights reserved." They also say: "The information provided on this site includes data supplied by The GMDN Agency ("GMDN Content"), which is used under licence from The GMDN Agency." Extracting GMDN content for commercial services or AI training needs a licence.
   - **The GMDN Agency's copyright page** says: "No part of this database may be reproduced, stored in a retrieval system, or transmitted ... without the prior permission in writing of GMDN Agency Ltd, or as expressly permitted by law."
   - **Neither** says whether names copied from GUDID files may be reproduced.
   - **What the repository would hold:** the README quotes 4 real GMDN names (in the sample rows and outputs), plus a few more in section 7. Part B's results would list every code seen in at least 10 notes, with its name.
   - **Options:** (a) keep the names and rely on the attribution; (b) keep only codes and counts in Part B's results, and use generic wording in the README; (c) ask the GMDN Agency.
   - The fixture is entirely made up either way.
2. **Folder and source name:** `gmdn`, as proposed. Unchanged unless you say otherwise.
3. **Part B's build** should use `--lowercase` (see Deviations). May the task's Part B be read that way? Part B was built with `--lowercase`, so its index is the example's.

## Draft commit message

```
Add GMDN device names worked example (X10 part A)

A mapping, config, example.py and README in docs/examples/gmdn for
gmdnTerms.txt from AccessGUDID's delimited full release: gmdnCode as
the concept ID, gmdnPTName as the preferred term, status and
implantable as categories. A synthetic fixture in the file's format
and tests/python/test_gmdn_example.py run it offline.
```

## Part B: the MIMIC-IV-Note run

Run on 2026-12-22, by the agent on the maintainer's machine, at commit `e785eb019aed07fe722b042182738c746e100dc3`. No changes were uncommitted under the watched paths, and `tools/gmdn/` didn't exist yet when the run started. Results: [tools/gmdn/results/x10-mimic.md](../../tools/gmdn/results/x10-mimic.md) and `.json`. `report.py check` passes. No note text, matched strings or MIMIC identifiers were opened, printed or written outside `target/`.

### What was done

- **Wheel:** `mantis_extractor-0.0.3-cp311-abi3-win_amd64.whl`, SHA-256 `2187c7bc728bf2e5cb105eecd058784ea9df18f54d302cb24b60de81f6b22806`. Installed in `mantis-compare-p6`: Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1. Built with rustc 1.100.1.
- **Index:** `build --mapping docs/examples/gmdn/gmdn.toml --lowercase`, through `measure_command.py`, into `target/gmdn/gmdn.mantis`. It took 6.4 s at 31 MiB peak private, giving 13,720 concepts and 13,719 terms in 8.9 MiB.
- **Inputs:** X1's `target/mimic/inputs.json` was copied to `target/gmdn-mimic/`, instead of running `prepare`. Both CSV files were hashed again first, and match it. This also avoided writing a second set of note samples to disk.
- **Check before the run:** `run.py`'s own `build_pipeline` was run on the GMDN index with a synthetic sentence. It works unchanged: GMDN codes come out as span labels, with their categories. `run.py` itself wasn't changed.
- **The run:** `run.py full --work target/gmdn-mimic --mantis-index target/gmdn/gmdn.mantis --threshold 0.9 --workers 24 --estimate 1200`.
- **The report:** `tools/gmdn/report.py write`, run in the same conda environment, so the pipeline's versions are recorded.

### Times against the estimates

| Step | Estimate | Actual |
|---|---|---|
| Index build | well under a minute | 6.4 s |
| Full run, 24 workers | 8–15 minutes (task: well under M11's 25.6) | **8.5 minutes** (510.8 s), 5,194 notes/s |
| Report | | about 20 s, mostly hashing `gmdnTerms.txt` |

The tokenizer is now most of the worker time: 75% for discharge summaries and 53% for radiology reports. In X1 it was 11%, when UMLS matching dominated. Peak private memory over all 24 workers was 21 GB, mostly the medspaCy pipelines.

### What the run found

- **Coverage:** 50,386 of 2,653,149 notes (1.9%) have at least one match: 5.3% of discharge summaries and 1.4% of radiology reports. There are 83,528 mentions in all, from 208 distinct codes.
- **The minimum:** 92 codes are seen in at least 10 notes. The 116 below it account for only 345 mentions.
- **Top devices:** silk suture (7,480 notes, nearly all radiology), gastrostomy tube (6,695), incentive spirometer (6,656, nearly all discharge), biliary drain (6,432), pleural catheter (3,387), dental amalgam (2,958), gastrojejunostomy tube, VP shunt, jejunostomy tube, gastric band, nephrostomy catheter, intra-aortic balloon pump and aneurysm clip (1,073). After these come mostly real devices: endobronchial valve, mitral annuloplasty ring, inflatable penile prosthesis, epicardial pacing lead, depth electrode, tympanostomy tube, intramedullary nails and so on.
- **Against the exact scan:** the exact scan of the first 1,000 notes per file found 27 names. The full run at 0.9 finds 208 codes. That comparison mixes corpus size with threshold, and no exact run on the full corpus was made (decision 2), so this run can't say how much of the gain comes from approximate matching.

### Possible false positives, judged from preferred terms and counts only

None of these was checked against note text; only the maintainer can do that.
- **Everyday objects that GMDN names exactly:** razor blade, wire cutter, headphones, ice bag, medicine cabinet, hamper, hand rail, eye mask, antiperspirant, hand sanitizer, cotton ball, room humidifier, medicine bottle. These are probably real mentions of the object, often in instructions or social history, rather than devices in the clinical sense. "Antiperspirant" appears mostly in radiology, probably in mammography instructions.
- **Dental amalgam** (2,509 radiology notes) is probably CT streak-artifact wording. It refers to a real material, but rarely to the device of interest.
- **Silk suture** (7,331 radiology notes) is worth a check by the maintainer. It may be a recurring phrase in procedure reports.
- **Arteriovenous shunt** shows `Active,Obsolete`. Its code appears with both statuses across GUDID rows, so the concept has both categories.

### Worth a worked example in the paper?

I think so, as a short one. It shows a public, non-UMLS vocabulary at full corpus scale in 8.5 minutes, and a ranked device list that is mostly real devices. It also shows plainly what the vocabulary misses. A variant-forms script (decision 1) would most likely add:
- the 54% of names with comma qualifiers ("Breast pump, electric" read as "breast pump");
- abbreviations and shorthand (PICC, G-tube, IABP, Foley), which today match nothing;
- longer names reduced to fit the window.

An exact run at 1.0 on the same notes would separate what approximate matching adds. It is about 8 minutes of machine time.

### Deviations in Part B

- **The report takes preferred terms from `gmdnTerms.txt`,** not from the index. The Python API has no lookup by concept ID, and the index stores lowercased terms. Categories come from the run's own records, which come from the index through the spaCy spans.
- **X1's `inputs.json` was reused,** after rechecking the hashes, instead of running `prepare`.
- **The CLI's path given to `measure_command.py` was absolute.** With a relative path written with forward slashes, Windows can't find the program. The tool README says so.
- **`--downloaded 2026-12-09`** is the date of the maintainer's release folder. The download date itself isn't recorded anywhere; the release is dated 2026-12-01.
- **`tools/gmdn/tests` and `tools/mimic/tests` can't run in one pytest call,** because both folders have a module named `report`. Each passes on its own (9 and 46 tests).

### Tests and checks

- `tools/gmdn/tests/test_report.py`, 9 tests on made-up counts: the minimum by notes, ordering with ties broken by code, left-out counts, totals including codes under the minimum, names from the fixture, a `write` round trip that passes the check, the check catching four kinds of problems, and the shard round trip.
- Every AGENTS.md command passes again. pytest gives 152 passed and 1 skipped.

### Draft commit message for Part B

```
Run the GMDN example's index on MIMIC-IV-Note (X10 part B)

tools/gmdn/report.py turns tools/mimic/run.py's counts into aggregate
results: build and run timing, totals, and the GMDN codes matched in at
least 10 notes with their preferred terms. Results in
tools/gmdn/results, with tests on made-up counts.
```

### Addendum: points for the paper (maintainer, 2026-12-22)

The maintainer judged this a good worked example for the paper, given the speed for research iteration. The results now have a **For the paper** section, written by `report.py`, so a rerun keeps it. It makes four points:
- **Speed for research iteration:** from a downloaded file to results on every note in under ten minutes.
- **Reproducible by others:** public inputs, and MIMIC under its agreement.
- **Variant forms were not handled:** comma qualifiers such as "Dental appliance fabrication material, ceramic", abbreviations, and names longer than the window. They are future work.
- **Next, Veterans Affairs data:** the authors plan to repeat this in VA clinical text with other GUDID files, such as the device identifiers, to see how prevalent they are. The MIMIC-IV feasibility scan found no numbers of that length in 2,000 notes.

Regenerating the results changed only that section and the `clean` flag, which had wrongly been `false`. `report.py` had counted itself among the code that decides the matches, and `tools/gmdn/` was still untracked when the first results were written. It now checks only matching code. A new `--commit` option names the run's commit (`e785eb0`) and confirms that nothing in the matching code has changed between it and the working tree. Every count is unchanged.
