# M9 notes: GeoNames loader (in progress)

**Status:** partial. Done, in the order the maintainer asked for: the core (steps 1–3 of [tasks/M9-geonames.md](../tasks/M9-geonames.md)), then the CLI and config (steps 5–6). Python (step 4), the tools (steps 7–12) and the measurements are not started. The sections below cover only what is done; the full notes come when the task is finished.

**Replaced by M9a.** M9a removed the GeoNames loader and everything built on it: `geonames.rs`, `build --geonames` and its filter flags, and config `type = "geonames"`. GeoNames is now read through a mapping file like every other source; see [docs/examples/geonames/](../examples/geonames/README.md) and [M9a-source-agnostic-input.md](M9a-source-agnostic-input.md). The sections below that describe the API, the CLI and the config are kept as history only. The synthetic fixture stays.

## Summary

- New `crates/core/src/geonames.rs`, exported from `lib.rs`: `load_geonames`, `load_geonames_files`, `GeoNamesOptions` and `check_feature_class`, plus their error types.
- Each kept row becomes one concept with ID `geonameid`. `name` is added first as preferred, then `asciiname` as not preferred, unless it equals `name`. The `alternatenames` column is never read. Categories are the class (`P`), the class and code (`P.PPLC`) and the country (`FR`); each is left out when its field is empty.
- Filters: `feature_classes` (class or class and code, checked before reading), `countries` (exact; rows with an empty country are dropped when the filter is set) and `min_population` (class P only; empty population dropped).
- A name whose normalized form is empty is skipped. A place with no name left is omitted, with its categories.
- An empty `BuildOptions::language` works: the index header stores a zero-length string, and a round-trip test checks it. So the step 3 question doesn't arise.
- `build --geonames PATH` builds an index from a GeoNames main table. The filters are `--feature-classes`, `--countries` and `--min-population`; the source name defaults to `geonames`, and the header records an empty language.
- Config `type = "geonames"` loads the file at each run. `name` defaults to `geonames`, and sources with the same file and settings share one vocabulary.
- New synthetic fixture `crates/core/tests/fixtures/synthetic/geonames.txt`: 14 rows, IDs `9000001`–`9000014`, made-up names. It covers shared names, accents, multiword names, empty class, empty country and empty population. The CLI and Python tests can reuse it.

## Public API

*Replaced by M9a: this API no longer exists. Kept as history.*

### Rust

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

### CLI

```console
speed-metal-oxide build --geonames cities500.txt --feature-classes P,A.ADM1     --countries FR,US --min-population 1000 --output geonames.smo
speed-metal-oxide match --index geonames.smo --threshold 1.0 --input docs/
```

- The input is either `--mrconso` with `--mrsty`, or `--geonames`. Using both, or neither, is refused by the argument parser.
- `--language` conflicts with `--geonames`.
- `--feature-classes`, `--countries` and `--min-population` require `--geonames` and conflict with `--mrconso` and `--mrsty`.
- Feature-class entries are checked by the parser, before any file is read.
- `--lowercase`, `--normalize-unicode` and `--source-name` work as for RRF; `--source-name` defaults to `geonames`.
- `info` on a GeoNames index shows `"language":""`.

### Config

```toml
[[source]]
type = "geonames"                  # name defaults to "geonames"
path = "cities500.txt"             # relative to the config file
feature_classes = ["P", "A.ADM1"]
countries = ["FR", "US"]
min_population = 1000
lowercase = false                  # also normalize_unicode
threshold = 1.0                    # and every other per-source matching key
accepted_categories = ["P.PPLC"]
```

- `mrconso`, `mrsty`, `language` and `validate` are errors with `type = "geonames"`.
- `feature_classes`, `countries` and `min_population` are errors with `rrf` and `index`.
- A bad `feature_classes` entry is reported before the file is read.
- The module comment's example in `config.rs` now has a GeoNames source.

### Python

Not done yet (step 4).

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
- **CLI unit test in `config.rs` (1):** two GeoNames sources with the same file and settings share one `Vocabulary` (`Arc::ptr_eq`), even with their countries listed in another order. A source with another `min_population` gets its own.
- **`crates/cli/tests/geonames.rs` (6):**
  - `build --geonames` then `match --index` gives the same lines as config `type = "geonames"`, without the config's `source` and `qualified_id` keys. Checked in 4 cases: defaults; threshold 0.8 with `--no-best-match`; lowercase and Unicode folding; and all three filters with `accepted_categories`. Each case checks `source_name` `geonames` and an empty language.
  - match lines carry the geonameid, `geonames:<id>` and the categories, including a row with no class;
  - `--source-name` and config `name` override the default;
  - flag conflicts and requirements: 4 conflicts with `--geonames`; each GeoNames flag with RRF flags and with no input; a bad feature class refused before a missing file is read; a negative population;
  - a bad row is reported by file and line, without its text;
  - 15 bad configs, each naming the file, the source and the key: the RRF keys and `validate` with `geonames`, the GeoNames keys with `rrf` and `index`, a missing `path`, a bad feature class (checked before reading), a missing file, a negative population, and a duplicate default name.
- The existing RRF build and config tests pass unchanged.
- The comparison with Python `Vocabulary.from_geonames` waits for step 4.
- All nine AGENTS.md commands pass.

## Measurements

Not done yet. They need the tools (steps 7–12).

## Deviations

- **Two extra public error types,** `GeoNamesRowError` and `InvalidFeatureClass`. The task names only `GeoNamesError` and `GeoNamesFileError`. Splitting them keeps a filter error from carrying a file path and line it doesn't have, and gives the public check function a return type.
- **The `InvalidFeatureClass` message quotes the rejected entry.** It comes from the caller's options, not from the GeoNames file or the text being matched, so R12.2 doesn't apply.
- **`min_population = 0` turns the filter off.** So with the default, P rows with an empty population are kept. The task says an empty population is dropped, which applies only when a minimum is set.
- **The GeoNames build flags also conflict with `--mrconso` and `--mrsty`.** The task only says they require `--geonames`. But clap doesn't enforce `requires` when the required flag conflicts with one already given, so `build --mrconso ... --mrsty ... --feature-classes P` would have quietly ignored the filter. The conflict makes the parser refuse it.
- **Population is checked on every row,** filtered or not. A malformed value is an error even with no `min_population`, as step 2 says.

## Dependencies

None added.

## Questions

None so far.

## Suggested next steps

Step 4 (Python), with the remaining comparison against `Vocabulary.from_geonames` in its tests; then the tools (steps 7–12) and the measurements. The alternate-names follow-up will be covered in the final notes.
