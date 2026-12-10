# M9 notes: GeoNames loader (in progress)

**Status:** partial. At the maintainer's request this pass covers only the core, steps 1–3 of [tasks/M9-geonames.md](../tasks/M9-geonames.md). Python (step 4), the CLI and config (steps 5–6), the tools (steps 7–12) and the measurements are not started. The sections below cover only what is done; the full notes come when the task is finished.

## Summary

- New `crates/core/src/geonames.rs`, exported from `lib.rs`: `load_geonames`, `load_geonames_files`, `GeoNamesOptions` and `check_feature_class`, plus their error types.
- Each kept row becomes one concept with ID `geonameid`. `name` is added first as preferred, then `asciiname` as not preferred, unless it equals `name`. The `alternatenames` column is never read. Categories are the class (`P`), the class and code (`P.PPLC`) and the country (`FR`); each is left out when its field is empty.
- Filters: `feature_classes` (class or class and code, checked before reading), `countries` (exact; rows with an empty country are dropped when the filter is set) and `min_population` (class P only; empty population dropped).
- A name whose normalized form is empty is skipped. A place with no name left is omitted, with its categories.
- An empty `BuildOptions::language` works: the index header stores a zero-length string, and a round-trip test checks it. So the step 3 question doesn't arise.
- New synthetic fixture `crates/core/tests/fixtures/synthetic/geonames.txt`: 14 rows, IDs `9000001`–`9000014`, made-up names. It covers shared names, accents, multiword names, empty class, empty country and empty population. The CLI and Python tests can reuse it.

## Public API (Rust)

```rust
use speed_metal_oxide::{BuildOptions, GeoNamesOptions, Vocabulary, build_index, load_geonames_files};

let filter = GeoNamesOptions {
    feature_classes: Some(["P".into(), "A.ADM1".into()].into()),
    countries: None,
    min_population: 1000,
};
let options = BuildOptions { language: String::new(), ..Default::default() };
let store = load_geonames_files(Path::new("cities500.txt"), options, &filter)?;
build_index(&store, Path::new("geonames.smo"), Some("geonames"))?;
```

Errors:
- `GeoNamesRowError { line }`: "invalid or unreadable GeoNames row at line N", the same shape as `RrfError`.
- `InvalidFeatureClass { entry }`: a bad filter entry.
- `GeoNamesError`: `Row` or `FeatureClass`, from `load_geonames`.
- `GeoNamesFileError`: `Io(path, kind)`, `Row(path, GeoNamesRowError)` or `FeatureClass`, from `load_geonames_files`.

Python, CLI and config: not done yet.

## Tests

- **Unit tests in `geonames.rs` (11):**
  - terms and preferred flags;
  - `asciiname` equal to `name`, or empty;
  - `name` keeping its preferred flag when folding makes `asciiname` equal to it;
  - names that fold to nothing;
  - empty class and country;
  - each filter alone and combined, including `min_population` leaving A, H and classless rows alone and dropping a P row with an empty population;
  - valid and invalid filter entries, with the check made before reading;
  - CRLF lines;
  - ten malformed rows: 20 and 18 columns, non-numeric and empty IDs, populations `-1`, `+1`, `1.5` and one that overflows `u64`, invalid UTF-8, and a blank line. Each one gives only "line 2".
- **`crates/core/tests/geonames.rs` (5, plus 1 ignored):**
  - in-memory against opened index: 2 build settings × 2 filter sets × 7 option sets, 924 (text, options) cases and 840 groups, all identical;
  - geonameid and categories in match entries;
  - byte-identical files from repeated builds, reversed rows and rotated rows (R8.6);
  - file errors name the file and line and contain no word from the row;
  - file and reader loads agree;
  - `real_cities15000_loads` (`#[ignore]`, needs `SMO_GEONAMES_DIR`): not run yet, because no GeoNames data is downloaded.
- All nine AGENTS.md commands pass. The existing tests are unchanged.

## Measurements

Not done yet. They need the tools (steps 7–12).

## Deviations

- **Two extra public error types,** `GeoNamesRowError` and `InvalidFeatureClass`. The task names only `GeoNamesError` and `GeoNamesFileError`. Splitting them keeps a filter error from carrying a file path and line it doesn't have, and gives the public check function a return type.
- **The `InvalidFeatureClass` message quotes the rejected entry.** It comes from the caller's options, not from the GeoNames file or the text being matched, so R12.2 doesn't apply.
- **`min_population = 0` turns the filter off.** So with the default, P rows with an empty population are kept. The task says an empty population is dropped, which applies only when a minimum is set.
- **Population is checked on every row,** filtered or not. A malformed value is an error even with no `min_population`, as step 2 says.

## Dependencies

None added.

## Questions

None so far.

## Suggested next steps

Step 4 (Python), then steps 5–6 (CLI and config), then the tools and measurements, as the task file orders them. The alternate-names follow-up will be covered in the final notes.
