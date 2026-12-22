# X7 notes: several sources in one pass, a worked example

**This was a reduced first pass** (the maintainer's decision, 2026-12-21, in the task's [Reduced scope](../tasks/X7-several-sources-example.md#reduced-scope-for-the-first-pass)): option A (GeoNames `cities500.txt` plus a small committed local term list), and Part A sections 1 and 2 only, the example and its test.
- **Dropped:** section 3 (`tools/several-sources/`, `bench.py`, its tests and README), all of Part B (the measurement), the copy of `geonames.toml` and the test that kept two mappings in step.
- **Cited instead:** M5's timing, 4–5% saved with four synthetic sources ([M5's notes](M5-several-sources.md)), in the README's section on one pass against several, with the note that it comes from synthetic sources.

**Status:** done for this pass (2026-12-21), for the maintainer's review. No timed runs; the example was written after the night's timed runs ended (21:10), so it didn't disturb them.

## Summary

- **New example in [docs/examples/several-sources/](../examples/several-sources/README.md):** `README.md`, `local_terms.csv` (12 made-up event and facility names, IDs `C9000001`–`C9000012`), `local_terms.toml`, `extractor.toml` and `example.py`.
- **`extractor.toml` has two `[[source]]` entries:** `local` (the local list, threshold 0.8) first, then `geonames` (`../geonames/geonames.toml`, the GeoNames example's mapping, unchanged, threshold 1.0). There is no `geonames.toml` in the new folder.
- **New test, [tests/python/test_several_sources_example.py](../../tests/python/test_several_sources_example.py),** 5 tests, offline, on the GeoNames fixture copied in as `cities500.txt` and the committed local list. All pass.
- **The README's output comes from real `cities500.txt`,** pasted unchanged from the run below.
- **No library, CLI or Python package code changed,** and nothing under `tools/`.

## The example

- **The sentence** is synthetic: "The Lyon River Lights Festival opens tonight at the Copper Lane Training Center in Lyon." On real GeoNames it shows each point the README makes:
  - an exact local match ("Lyon River Lights Festival") with a real place name inside it ("Lyon");
  - a misspelled local match ("Copper Lane Training Center" for the list's "Centre", similarity 0.85, at threshold 0.8);
  - a place name on its own ("Lyon" at the end);
  - an ordinary word that is a place name: "Center" matches six places in the United States, which the README links to the GeoNames example's "What a match means".
- **With `cross_source = "source_order"`,** the "Lyon" and "Center" inside the local terms are dropped and the last "Lyon" stays.
- **The local list's mapping** differs from GeoNames' in the ways the task asks for: comma-delimited, a header row, named columns, quoting on (one term, `"Riverside Hall, East Wing"`, holds a comma), an optional synonym column (empty values are skipped), and `required = ["term"]`.
- **Telling the sources apart:** `source`, `qualified_id`, group numbers across sources and per-source categories and `accepted_categories`, each in the README.

## The README's sections against the task's list

The task lists ten README parts. The README has eight numbered sections plus the attribution, because two parts fold into others:
- "What the example does and the files" is the introduction before section 1.
- "Build the indexes and match from the command line" is section 4. Because `extractor.toml` points at the GeoNames mapping (the Reduced scope), its sources are `type = "mapping"`, built in memory on each run, so `match --config` needs no build step. Section 4 then shows `build --mapping` for each source as the way to build index files once, and says how to change the config to `type = "index"`. `example.py` builds both index files.
- The reduced scope's "README section 9" (one pass or several) is section 8.

## Where the reader puts `cities500.txt`

`geonames.toml` reads `cities500.txt` from its own folder, so with the mapping not copied, the reader unzips `cities500.txt` into `docs/examples/geonames/`, as the GeoNames example already asks. A reader who has followed that example has the file already. Both example folders must sit side by side, as in the repository.

## GeoNames download record

The README's output comes from the setup session's download (`python tools/geonames/fetch.py --all`), as recorded in `tools/geonames/data/manifest.json`:

| File | Downloaded (UTC) | Bytes | SHA-256 |
|---|---|---:|---|
| `cities500.zip` | 2026-12-22 | 13,960,786 | `455541efa7c0eeb829a28f44a4068288f1e4aa67786aaf1091ca798a1f4efd10` |
| `cities500.txt` | 2026-12-22 | 41,898,511 | `36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16` |

The real run used copies of both example folders under `target/x7/real/` (with `cities500.txt` copied in), so no data file went into `docs/`. The CLI and extension are the ones built at `dd71e2f` by the setup session (commit `9ca1bb1` differs only in task files).

## The test

`tests/python/test_several_sources_example.py`. Each test copies both example folders side by side into a temporary folder, with the fixture `crates/core/tests/fixtures/synthetic/geonames.txt` as `cities500.txt`:

| Test | What it checks |
|---|---|
| `test_example_py_prints_the_expected_matches` | `example.py` on a fixture sentence prints the expected lines from both sources, with `source` and `qualified_id`, and writes both index files. |
| `test_config_through_the_cli_equals_example_py` | `match --config extractor.toml` gives `example.py`'s lines, and the same `qualified_id`, offsets and text as a Python `Extractor` with the same sources; group numbers run across sources. |
| `test_source_order_keeps_the_local_term_and_drops_the_place_inside_it` | With `cross_source = "source_order"`, the local term "Amber Haven Book Fair" is kept, the fixture place "Amber Haven" inside it is dropped, and "Port Cinderwick" stays. |
| `test_readme_commands_and_outputs` | Every `console` command in the README runs in the example's folder (`match --config`, both `build --mapping`, `python example.py`). The README's outputs (both JSON blocks and the Python output) have local-list lines equal to the fixture run's for the same sentence, and every other line has the shape `geonames:<digits>`. The README's `cross_source` snippet is applied to the config for the second JSON block. |
| `test_readme_quotes_every_file_in_full` | Every file of the folder appears in full in a code block. |

The README's only `python` block is `example.py` itself, which runs as a script; there is no other Python code to execute. The CLI tests use `target/debug` or `MANTIS_EXTRACTOR_CLI`, and skip with a message if neither exists, as `test_extractor.py` does. Comments name M5's notes (output order, `source`, `qualified_id`, cross-source modes) for the expected results.

## Deviations

1. **Reduced scope:** as above.
2. **README section count** (above): eight numbered sections instead of ten, covering all ten parts.
3. **`check_no_umls.py` on the README** (not required: nothing in it comes from UMLS) flagged the ordinary phrase "most of the time" as an English UMLS string. I reworded it; it now passes.
4. **The NLTK stopword restoration** after setup (198 back to NLTK's 179-word list from nltk_data commit `3a8fde4`, `target/setup/setup.md`) doesn't affect this example, which sets no stopwords.
5. **Shared night facts,** for completeness: the night's reference probes were 1.654 and 1.653 ms per abstract (X6's notes), and the first probe ran after X6's QuickUMLS install, because it needs QuickUMLS's stopwords file. Neither affects X7, which has no timed runs.

## Estimates and actual time

No estimate for this pass (the task's 2–3 hours covered Part A with the measurement script). Writing the example, running it on real and synthetic data, and the test took about 10 minutes of the session, from 21:12 to 21:22.

## Checks run

- `tests/python/test_several_sources_example.py`: 5 passed. ruff and pyright are clean on the new files.
- Every command in [AGENTS.md](../../AGENTS.md) passes: `cargo test` 147 passed and 7 ignored, `pytest` 144 passed and 1 skipped.

## Questions

1. **`cities500.txt` in the repository's folder.** A reader following either example unzips a 41 MB file into `docs/examples/geonames/`, which `.gitignore` doesn't cover, and `example.py` writes `.mantis` files beside it. A line in `.gitignore` would keep them out of `git status`. Out of scope here; for the maintainer.

## Draft commit message

```
Add a worked example matching two sources in one pass (X7, first pass)

docs/examples/several-sources matches GeoNames places and a small local list of made-up
event and facility names with one extractor, from a config file and from Python. It
shows how source and qualified_id tell the sources apart, what cross_source =
"source_order" does with a place name inside a local term, and what one pass shares.
A new test runs the example, its config and the README's commands on synthetic data.
```
