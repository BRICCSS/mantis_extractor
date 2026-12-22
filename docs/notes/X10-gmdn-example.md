# X10 notes: GMDN device names example

Part A only, done on 2026-12-22. Part B (the MIMIC-IV-Note run) waits until Part A is reviewed and committed.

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
3. **Part B's build** should use `--lowercase` (see Deviations). May the task's Part B be read that way?

## Draft commit message

```
Add GMDN device names worked example (X10 part A)

A mapping, config, example.py and README in docs/examples/gmdn for
gmdnTerms.txt from AccessGUDID's delimited full release: gmdnCode as
the concept ID, gmdnPTName as the preferred term, status and
implantable as categories. A synthetic fixture in the file's format
and tests/python/test_gmdn_example.py run it offline.
```
