# M9b notes: worked-example updates from the M9 benchmark

**Status:** done (2026-12-11). Task: [tasks/M9b-worked-example.md](../tasks/M9b-worked-example.md).

## Summary

All changes are in [docs/examples/geonames/](../examples/geonames/README.md) and the two example tests. No library code changed, and neither did `geonames.toml` or `keep_population.py`.

- **`README.md`**
  - Step 1: `cities500.txt` has "about 240,000 rows" (was 200,000), and a pointer to the build costs in step 5.
  - Step 5: the `match --index` command uses `--threshold 1.0`. A new **What building costs** paragraph gives the build table for `cities500.txt` with the example's `keep_if`, `allCountries.txt` with it, and `allCountries.txt` with none. It names the machine (i7-13620H, 32 GB RAM, release build) and links to the M9 notes. The **Settings for place names** paragraph now recommends threshold 1.0 and says when 0.8 is worth its cost: it is 2.2–2.4 times slower on `allCountries.txt`, and it matches ordinary words such as "spinal" with "Espinal".
  - Step 6: the quoted `extractor.toml` uses 1.0. A new **Keeping groups small** paragraph cites "San Jose" (3,173 places in one group). It shows `--accepted-categories code:PPLC` as a command and `accepted_categories = ["code:PPLC"]` as a config snippet, with `["FR"]` in the snippet's comment. It names `cities15000.txt` and `keep_if` as the other ways to keep only some places.
  - Step 7: the quoted `example.py` uses `threshold=1.0`.
  - New section **What a match means**, before "Your own files". A match means only that the text contains a GeoNames name, and no disambiguation is done. It gives the examples "The", "Most", "Data", "Lund" and "Kawasaki", and lists the ways to filter.
- **`extractor.toml`**: `threshold = 1.0`.
- **`example.py`**: `Source(places, threshold=1.0)`.

### The cities500 build row

M9 built cities500 with no `keep_if`. I measured it again with the example's own mapping, `keep_if` included. I copied `geonames.toml` to a scratch folder with `path` pointing at `tools/geonames/data/cities500.txt` (the M9 download of 2026-12-11), and wrapped the release CLI's `build --mapping ... --source-name geonames` in `tools/retrieval-eval/measure_command.py`. Three runs on the i7-13620H gave the same result every time:

| Seconds | Peak working set | Peak private | Data file | Concepts | Terms |
|---:|---:|---:|---:|---:|---:|
| 1.4 | 194 MiB | 208 MiB | 27.3 MiB | 237,769 | 244,559 |

These match M9's unfiltered figures (1.4 s, 195/209 MiB, 27.3 MiB). The concept count equals the row count, so every row of `cities500.txt` is class P or A and `keep_if` drops nothing. The README quotes 1.4 s, 0.2 GiB and 27 MiB, and says that `keep_if` keeps every row of this file. The two `allCountries.txt` rows are M9's figures, quoted as the task gives them. Peak memory there is peak private (committed) memory: 3.9 and 9.1 GiB.

## Tests

- **`crates/cli/tests/example.rs`**
  - `the_readme_commands_agree`: the `match --index` command now uses `--threshold 1.0`, as the README does. `EXPECTED` didn't change, because the sentence contains only exact names. Its comment cites step 3.
  - New `accepted_categories_keeps_only_the_given_places` (step 4). It runs the README's `--accepted-categories code:PPLC` command and gets only concept `9000001`. It then writes `extractor.toml` with `accepted_categories` added into the test folder, once for each value the README names (`["code:PPLC"]` and `["FR"]`). Each run of `match --config` gives only `geonames:9000001`.
- **`tests/python/test_example.py`**: no change was needed. `EXPECTED` is the same at threshold 1.0, and `test_readme_quotes_every_file_in_full` passes with the updated quotes.

The nine AGENTS.md commands pass: 106 Python tests passed, with 1 skipped.

## Deviations

- **cities500 build time:** the README says 1.4 s instead of the task table's "about 1.5 s", because the measurement with the filter gave 1.4 s. It also gives 0.2 GiB and 27 MiB without "about", like the other rows.
- **`["FR"]`** appears in the comment of the config snippet, so the new test checks that value too, as step 6 asks.
- Nothing else. `git diff` touches only `docs/examples/geonames/README.md`, `extractor.toml`, `example.py`, `crates/cli/tests/example.rs` and this notes file.

## Questions

None.
