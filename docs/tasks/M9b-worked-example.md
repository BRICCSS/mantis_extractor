# M9b: worked-example updates from the M9 benchmark

**Status:** Ready to assign (written 2026-12-11).
**Assigned to:** whichever agent the maintainer chooses (local mode). Needs no UMLS and no GeoNames download: everything runs on the synthetic fixture.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R9.8 (the worked example), R12
- [decisions.md](../decisions.md): D5, D14
- [docs/examples/geonames/README.md](../examples/geonames/README.md) and the files beside it: what this task changes
- [notes/M9-geonames.md](../notes/M9-geonames.md): the measurements this task quotes, the raw-pass decision, and the "For the worked example" list under Suggested next steps, which this task carries out
- [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md): the full numbers
- The tests that run the example: [crates/cli/tests/example.rs](../../crates/cli/tests/example.rs) and [tests/python/test_example.py](../../tests/python/test_example.py)

## Goal

Apply what the M9 benchmark found to the GeoNames worked example before the first release (M10), so that users who follow it know what the full table costs, use a sensible threshold for place names, know how to keep match groups small, and know what a match does and doesn't mean. No library code, and no change to the mapping format or to `geonames.toml`.

## Decisions already made

Maintainer, 2026-12-11:

1. **Threshold 1.0 in the example.** `extractor.toml`, `example.py` and the README's commands use 1.0 instead of 0.8. The README explains when 0.8 is worth its cost. Exact matching still finds names written without accents, through `asciiname`.
2. **`accepted_categories` is shown in the README only.** `extractor.toml` stays minimal. The README shows the CLI flag and the config key as short snippets, not as a new file.
3. **Cost figures are quoted in the README,** with the machine named and a link to the M9 notes for the full results.
4. **Matches are described as raw** (the M9 decision): no disambiguation. The README says so plainly and leaves filtering to the user.

## Steps

All in `docs/examples/geonames/`, plus the two example tests.

1. **Row count.** Step 1 of the README says `cities500.txt` has "about 200,000 rows". The M9 download (2026-12-11) had 237,769. Say "about 240,000".
2. **What building costs.** Add a short paragraph and table, in step 1 or step 5 (where it reads best), with the M9 figures for `build --mapping` with this mapping (release build, i7-13620H laptop, 32 GB RAM):

   | File | `keep_if` | Places kept | Build | Peak memory | Index file |
   |---|---|---:|---:|---:|---:|
   | `cities500.txt` | the example's (P and A) | about 240,000 | about 1.5 s | about 0.2 GiB | about 27 MiB |
   | `allCountries.txt` | the example's (P and A) | 5.8 million | 54 s | 3.9 GiB | 495 MiB |
   | `allCountries.txt` | none | 13.5 million | 3.3 minutes | 9.1 GiB | 1.3 GiB |

   Check the first row before quoting it. M9 built cities500 with no `keep_if`, but almost every row is class P or A, so the numbers should be about the same. Quote the M9 figure and say it was measured without the filter, or measure it with the filter in the same way (`tools/geonames/bench.py` or `measure_command.py`) and say so in the notes. Point to [docs/notes/M9-geonames.md](../notes/M9-geonames.md) for the full results. Keep it to the build: matching speed belongs in the notes, not the walkthrough.
3. **Threshold 1.0.**
   - `extractor.toml`: `threshold = 1.0`.
   - `example.py`: `Source(places, threshold=1.0)`.
   - README step 5: `match ... --threshold 1.0`. Steps 6 and 7 quote the files, so they follow.
   - In the "Settings for place names" paragraph of step 5, add the reason. Exact matching suits place names, and `asciiname` covers names written without accents. Threshold 0.8 also finds misspelled names, but on the full table it is 2.2–2.4 times slower. It also matches ordinary words with place names that look like them (in M9's clinical text, "spinal" matched the place "Espinal").
4. **Keeping groups small.** After the threshold paragraph, or as a short subsection of step 6, explain:
   - A common name matches every place that has it, so a group can hold thousands of entries. With allCountries, "San Jose" matched 3,173 places in one group.
   - `accepted_categories` keeps only places with the given categories. Show it twice: the CLI flag (`--accepted-categories code:PPLC` keeps capitals) and the config key (`accepted_categories = ["code:PPLC"]`, or a country such as `["FR"]`).
   - Mention a smaller file (`cities15000.txt`) or `keep_if` as the other ways to keep only some places.
5. **What a match means.** Add a short section before "Your own files":
   - A match means that the text contains a GeoNames name. Speed Metal Oxide doesn't decide whether the words refer to a place, or which of the places with that name is meant.
   - Many GeoNames names are also common words, personal names or parts of eponyms. In clinical text, "The", "Most" and "Data" match places. So do "Lund" (the Lund and Browder burn chart) and "Kawasaki" (mostly Kawasaki disease).
   - Filtering and disambiguation are up to the user: `accepted_categories`, a smaller file, a list of names to drop, or a later step in their own pipeline.

   Keep it short and plain; it's guidance, not a list of every case.
6. **Tests.**
   - `crates/cli/tests/example.rs`: the `match --index` command uses `--threshold 1.0`, as the README does. `EXPECTED` should not change, because the test sentence contains only exact names. If it does change, stop and write why in the notes.
   - Add a test that runs the README's `--accepted-categories code:PPLC` command on the same sentence and gets only `geonames:9000001`, the fixture's one `PPLC` row. If the README shows the config key with a different value, test that too: write a config with that key into the test folder.
   - `tests/python/test_example.py`: `EXPECTED` should not change for the same reason. `test_readme_quotes_every_file_in_full` must still pass, so update the README's quoted copies of `extractor.toml` and `example.py` with the files.

## Tests

The two example tests above, as changed in step 6. For each new test, say in a comment which step of this task the expected result comes from. The nine AGENTS.md commands must pass.

## Allowed dependencies

None new.

## Out of scope

- Any change to `crates/core`, `crates/python`, `python/`, or `crates/cli/src`. Only `crates/cli/tests/example.rs` may change.
- Changes to `geonames.toml` and `keep_population.py`.
- New files in the example, including a second config file.
- The mapping format, the CLI's flags, and matching or retrieval behavior.
- `tools/geonames/`, its results and the M9 notes.
- Matching-speed tables in the example README.
- Alternate names, flashgeotext and the CI benchmark (M9 follow-ups).
- Committing any GeoNames data.
- Changes to CI, `pyproject.toml`, the workspace `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `docs/plan.md` or `AGENTS.md`.
- Any git commit, push or branch.

## Done when

- Steps 1–6 are done.
- Every command in the README still runs as written on the synthetic fixture, and the README quotes every example file in full (checked by the tests).
- The nine AGENTS.md commands pass.

## Notes file

Write `docs/notes/M9b-worked-example.md` with these sections:
- **Summary:** what changed in the example, file by file.
- **Tests:** what changed and what was added.
- **Deviations:** check `git diff` against this file.
- **Questions**

Then stop.
