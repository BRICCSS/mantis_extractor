# M9a notes: source-agnostic input

**Status:** done. Task: [tasks/M9a-source-agnostic-input.md](../tasks/M9a-source-agnostic-input.md). Design: [M9a-design-proposal.md](M9a-design-proposal.md).

## Summary

- **One input path (R9.4–R9.7, D14).** A mapping file (TOML, written by the user) describes UTF-8 delimited text files read by the `csv` crate: `delimiter`, `header` and `quoting` (required), and the optional `trailing_delimiter`, `comment` and `columns`. Per file, it gives the ID column, term columns with `preferred` or `preferred_when`, categories with an optional fixed `prefix`, `keep_if` tests (`equals`, `in`, `not_in`, `empty`), `required` columns and `existing_concepts_only`. Values are used as they are.
- **RRF is a built-in mapping** (`Mapping::rrf`). `load_rrf` and `load_rrf_files` keep their signatures and errors, and build byte-identical indexes (see [RRF](#rrf)). RxNorm's `RXNCONSO.RRF` and `RXNSTY.RRF` use the same mapping.
- **GeoNames code removed** (step 2): `geonames.rs`, its exports and tests, `build --geonames` and its filter flags, config `type = "geonames"` and the CLI GeoNames tests. The fixture `crates/core/tests/fixtures/synthetic/geonames.txt` stays and now feeds the mapping tests and the example.
- **CLI:** `build --mapping FILE` and `match --mapping FILE`; config `type = "mapping"`.
- **Python:** `Vocabulary.from_mapping`, `Matcher.from_mapping` and `build_index_from_mapping`.
- **Worked example** (R9.8): [docs/examples/geonames/](../examples/geonames/README.md), run in CI by a CLI test and a Python test.
- **Docs:** the architecture diagram in `README.md` and `docs/architecture.md` now shows one mapping input path; the README has a short "Using your own vocabulary" section that points to the example; the API sections of [M9-geonames.md](M9-geonames.md) are marked as replaced.

## Public API

### Rust (`mantis-extractor`)

```rust
use mantis_extractor::{Mapping, Matcher, build_index, load_mapping};

let mapping = Mapping::from_file(Path::new("geonames.toml"))?; // MappingError
let store = load_mapping(&mapping, /* lowercase */ false, /* normalize_unicode */ false)?; // LoadError
build_index(&store, Path::new("geonames.mantis"), Some("geonames"))?;
```

- `Mapping::from_file(path)` and `Mapping::from_toml(text, path)`: parse and check a mapping. Paths in it resolve against the mapping's folder. Every check happens here, before any data file is opened; errors name the mapping file and key (`MappingError::Io`, `MappingError::Invalid`).
- `Mapping::rrf(conso, sty, language)`: the built-in RRF mapping. `Mapping::paths()` and `Mapping::language()` read a mapping back.
- `load_mapping(&mapping, lowercase, normalize_unicode)` opens every file first, then reads them in order. `load_mapping_from(&mapping, readers, ...)` takes one `Read` per file instead; paths still name the files in errors.
- `LoadError`: `Io(path, kind)`, `Row(path, line)` ("invalid or unreadable row at line N"), `Column(path, name)` for a named column missing from a header, and `Readers { expected, found }`. No variant holds row text (R12.2).
- `ConceptStoreBuilder::has_concept(id)`, used by `existing_concepts_only`.
- Removed: `load_geonames`, `load_geonames_files`, `GeoNamesOptions`, `check_feature_class` and the GeoNames error types.

### CLI

```
mantis-extractor build --mapping geonames.toml --output geonames.mantis --source-name geonames
mantis-extractor match --mapping geonames.toml --input texts
```

- `build`: exactly one of `--mapping` or `--mrconso` with `--mrsty`. `--language` conflicts with `--mapping`; `--lowercase`, `--normalize-unicode` and `--source-name` work with both. The source name is checked by the argument parser, before the mapping is read.
- `match`: `--mapping` is a fourth vocabulary input, with the conflicts `--mrconso` has. The mapping file and every data file in it count as inputs, so `--output` can't replace them.

### Config

```toml
[[source]]
name = "geonames"          # required for this type
type = "mapping"
mapping = "geonames.toml"  # relative to the config file
lowercase = false          # also normalize_unicode and every matching key
```

- `mrconso`, `mrsty`, `language`, `path` and `validate` are errors with `type = "mapping"`; `mapping` is an error with `rrf` and `index`.
- Sources with the same canonical mapping path and the same `lowercase` and `normalize_unicode` share one loaded vocabulary. Messages show the path as the config gives it, not the canonical one.

### Python

```python
from mantis_extractor import Matcher, Vocabulary, build_index_from_mapping

vocabulary = Vocabulary.from_mapping("geonames.toml")
matcher = Matcher.from_mapping("geonames.toml", lowercase=False, normalize_unicode=False)
build_index_from_mapping("geonames.toml", "geonames.mantis", source_name="geonames")
```

All three release the GIL. A file that can't be read raises `OSError`; a bad mapping, row or source name raises `ValueError`. `build_index_from_mapping` checks `source_name`, then parses the mapping, before reading any data file. Stubs and docstrings are in `_core.pyi`; stubtest passes.

## RRF

The RRF loader is now the built-in RRF mapping read by the same code as every other mapping: 18 columns with a trailing `|`, quoting off; MRCONSO's ID column 0, term column 14, preferred when column 6 is `Y`, kept when column 1 equals the language, column 1 required; MRSTY's categories from column 1, column 1 required.

### Temporary both-ways test (task step 7)

`crates/core/src/rrf_transition_tests.rs` held a copy of the pre-M9a loader (`read_rows` and `load_tables` from commit 576015c) and compared it with the new path. It was deleted after this result was recorded.

- **Inputs:**
  - the synthetic `MRCONSO.RRF` and `MRSTY.RRF` fixture;
  - two sets of inline rows from the `rrf.rs` and `matcher.rs` tests;
  - four generated RRF inputs (seed 9; 10, 200, 2,000 and 20,000 rows) with quotes, tabs, commas, padding, ISPREF `Y` and `N`, repeated concepts and categories, and rows with and without the trailing bar.
- **Build settings:** six, `ENG` and `FRA` × three normalization settings (none, lowercase, lowercase with Unicode folding).
- **Compared:** every (term, concept, preferred, categories) link, and the index file bytes from `build_index`.
- **Malformed inputs:** seven (a short row, a long row, an empty CUI, an empty LAT, an empty MRSTY TUI, a short MRSTY row, an empty MRSTY CUI). Each must fail the same way, at the same table and line.
- **Result:** 49 (input, build) cases, 19,770 terms compared, all identical.

`GOLDEN_BODY_CRC` in `crates/core/tests/index_file.rs` is unchanged, and every existing RRF test passes unchanged. No existing test needed changing for the empty-`STR` rule (an empty term is now skipped rather than added).

## Tests

### Follow-up on `feature/m9a_round2`

Two additional core regression tests failed on the merged implementation and passed after the reader fixes.

- With quoting enabled, an unclosed field at EOF now raises `LoadError::Row` at the starting line of the record, including in a header or a multiline field. The test also covers valid escaped quotes and a closed final field without a final newline (task step 6).
- A short first read could leave the UTF-8 BOM in an ID or header name. The reader now supplies the complete initial BOM and, when available, the first data byte to the CSV parser. Tests split the input after each of the three BOM bytes, with and without a header (R9.7).

The GeoNames walkthrough shows how to combine a country filter with the class filter. The CLI and Python instructions use the same Paris sentence with the downloaded vocabulary. The Python example also accepts a sentence as an argument so the tests can use the synthetic fixture (R9.8).

All nine repository checks passed on Windows, including the unchanged golden body CRC, 123 Rust tests and 106 Python tests. Seven Rust tests were ignored and one Python test was skipped. The full UMLS measurements below are from the original implementation.

### Original implementation

- **`crates/core/src/mapping_tests.rs`** (unit, 15 tests): every mapping check with its file and key; paths resolved against the mapping's folder; `"\t"` as a delimiter; tab, comma and pipe; quoting on (quoted comma, escaped `""`) and off (literal `"` kept); header with named columns and without; `trailing_delimiter` with and without the extra field; comments, blank lines, CRLF and a UTF-8 BOM with and without a header; line numbers after comment and blank lines, CRLF line ends and a quoted line break; invalid UTF-8; wrong column counts; `preferred`, `preferred_when` and the first flag winning; empty and fold-to-nothing terms skipped; categories with and without a prefix, empty values skipped; each `keep_if` form alone and combined; `required`; `existing_concepts_only` across files; a concept with only categories left out; several files feeding one concept; the language label; the RRF mapping's paths.
- **`crates/core/src/rrf.rs`:** one new test, rows with and without the trailing bar and empty required fields.
- **`crates/core/tests/mapping.rs`** (6 tests, replacing `tests/geonames.rs`): the example's mapping on the fixture through files in a temporary folder; file and line errors with no word from the row; a missing data file as `LoadError::Io`; `Mapping::from_file` path resolution; byte-identical builds in any row order (R8.6); in-memory against opened index over an option grid (693 cases, 620 groups).
- **`crates/cli/src/config.rs`:** the vocabulary-sharing unit test, rewritten for `type = "mapping"` (`Arc::ptr_eq`, including a `sub/../` spelling of the same path).
- **`crates/cli/tests/mapping.rs`** (6 tests, replacing `tests/geonames.rs`): `build --mapping` then `match --index` equals `match --mapping` and config `type = "mapping"` over four setting cases; IDs and categories; flag conflicts for `build` and `match`; the source name checked before the mapping is read; row and mapping errors by file and line or key with no row text; `--output` refusing the mapping and its data file; bad config keys for each type, `name` and `mapping` required, duplicate names.
- **`crates/cli/tests/example.rs`:** the example's `build`, `match --index` and `match --config extractor.toml` as the README runs them, on the fixture copied in as `cities500.txt`. They agree, and give the expected three matches.
- **`tests/python/test_mapping.py`** (4 tests): `from_mapping` on both classes against `build_index_from_mapping` plus `open`, under three normalization settings; IDs and categories; `OSError` and `ValueError`, with no row text; `source_name` checked before reading.
- **`tests/python/test_example.py`** (3 tests): `example.py` prints the same three matches the CLI test expects; `keep_population.py` drops exactly the three small class `P` rows of the fixture and copies the rest byte for byte; the README quotes every example file in full and unchanged.

All commands in AGENTS.md pass.

## Measurements

All builds used release CLIs on the maintainer's machine: the pre-M9a CLI built from commit 576015c (exported with `git archive` into a scratch folder), and the M9a CLI from this branch. The two ran alternately, with M10a's settings (`build --lowercase --source-name umls`, every English row). Wall time and peak private memory were read with [measure_command.py](../../tools/retrieval-eval/measure_command.py).

### UMLS 2026AB (accepted)

`MRCONSO.RRF` (2,373,345,692 bytes) and `MRSTY.RRF` from `D:\temp_umls\2026AB\META`, three builds each:

| | Median | Runs | Peak private memory |
|---|---|---|---|
| Pre-M9a | 121.6 s | 105.0, 121.6, 137.7 s | 9,733 MiB |
| M9a | 128.9 s | 119.5, 132.5, 128.9 s | 9,727 MiB |

- **Byte-identical:** all six data files have the same SHA-256 (`3e81b04f…1817ca`) and size, 2,085,026,844 bytes (1,988 MiB, as in M10a), with 8,463,997 terms and 3,549,700 concepts.
- **Time:** M9a's median is 6.0% slower, within the 10% limit. Runs vary by up to 30% on this machine, so the difference is close to the noise. Both medians are above M10a's single 100 s build.
- **Memory:** the same.

### Generated vocabulary (the agent's own comparison)

A generated `MRCONSO.RRF` of 3,000,000 rows (272 MiB, made-up CUIs, 80% English, quotes, commas and other punctuation in `STR`) and its `MRSTY.RRF`. Seven alternating builds each:

| | Pre-M9a median | M9a median | Data files |
|---|---|---|---|
| First version of the reader | 19.8 s | 21.0 s (+6%) | identical |
| After reusing record buffers and a 64 KiB read buffer | 21.3 s | 20.0 s (−6%) | identical |

The UMLS runs above used the second version. On the synthetic fixture the builds take milliseconds; their bytes are covered by the transition test and `GOLDEN_BODY_CRC`.

## Deviations

1. **Line numbers don't come from `csv::Position::line`** (task step 4 names it). The `csv` crate stamps a record's position before it skips comment and blank lines, so after those it reports too early a line. The reader instead takes the line where reading stopped, less the line breaks inside the record's fields and the one that ended it. A small wrapper around the input keeps the last two chunks read, to tell whether a record ended with a line break. Tests cover comments, blank lines, CRLF, a missing final newline and a quoted line break. Lines are counted by `\n`; a lone `\r` ends a record but doesn't count as a line.
2. **RRF edge cases now follow the `csv` crate:** a blank line is skipped (before M9a it was an invalid row), and a lone `\r` ends a record (before, it stayed inside the line). Neither occurs in UMLS files; the transition test's inputs had neither.
3. **`LoadError::Readers`:** an extra variant for `load_mapping_from` given the wrong number of readers.
4. **`Mapping::from_toml(text, path)`** takes the mapping's own path rather than a folder, so errors can name the file.
5. **Readers are `Read`, not `BufRead`:** the `csv` crate buffers its input itself (64 KiB here).
6. **README usage section:** the README had none, so a short "Using your own vocabulary" section was added to point to the example.
7. **Threshold in the example:** `extractor.toml` and `example.py` use `threshold = 0.8`, and the README's `match --index` passes `--threshold 0.8`; the proposal didn't give a value.
8. **Design proposal reformatted:** `ruff format --check` failed on `main` because of one Python block in `M9a-design-proposal.md` (spacing before a comment). `ruff format` fixed that one line; the maintainer committed the fix as e5a40ae.
9. **Example Python files aren't type-checked by pyright:** `pyproject.toml` limits pyright to `python` and `tests/python`, and the task doesn't allow changing it. Ruff checks them, and the tests run them.

## Dependencies

Core, as the task allows: `csv` 1.4.0 (with `csv-core` 0.1.13 and `ryu` 1.0.23, new in `Cargo.lock`), `serde` 1 with `derive`, and `toml` 1.2.3 with `default-features = false` and `parse`, `serde`, `std` (already in the lockfile through the CLI). Nothing new in the CLI, the bindings or the example scripts.

## Questions

None. (`docs/plan.md` was updated for M9 and M9a at the maintainer's request.)

## Suggested next steps

- Resume M9 as the plan says, now as the GeoNames example plus its benchmark, with no GeoNames code.
- Under R9.8, write and check mappings for the brief's other sources (OMOP, LOINC, GUDID) against real files before shipping any of them.
