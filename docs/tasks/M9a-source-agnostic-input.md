# M9a: source-agnostic index input

**Status:** Ready to assign.
**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R2.2, R8.4, R8.6, R9 (all of it, especially R9.4–R9.8), R11, R12
- [decisions.md](../decisions.md): D4, D5, D7, D14
- [notes/M9a-design-proposal.md](../notes/M9a-design-proposal.md): the design and the maintainer's answers. **This task file overrides it where they differ.**
- [tasks/M9a-source-agnostic-input-brief.md](M9a-source-agnostic-input-brief.md): why this exists, and the sources it must handle
- [notes/M9-geonames.md](../notes/M9-geonames.md): the GeoNames code this milestone removes, and the tests worth porting
- Code:
  - the core's `rrf.rs`, `store.rs`, `normalize.rs`, `geonames.rs` and `lib.rs`;
  - `crates/core/tests/index_file.rs` (`GOLDEN_BODY_CRC`) and `crates/core/tests/geonames.rs`;
  - `crates/cli/src/main.rs` and `config.rs`, and `crates/cli/tests/`;
  - `crates/python/src/lib.rs`, `python/mantis_extractor/_core.pyi` and `__init__.py`.

## Goal

Every vocabulary is read through one path: a **mapping**, a TOML file the user writes. It describes one or more delimited text files, and which columns hold the concept ID, terms, preferred term and categories, with row filters (R9.4–R9.6).

- UMLS RRF becomes a built-in mapping, with today's shorthands and byte-identical indexes.
- M9's GeoNames-specific code is removed.
- A GeoNames worked example shows users how to write a mapping (R9.8).
- The loader ends in a `ConceptStore`, so the index file, `Vocabulary`, `Extractor` and reload work unchanged.

## Decisions already made

From R9.4–R9.8, D14 and the maintainer's answers to the proposal (2026-12-10):

1. **No source gets its own input code.** RRF's `load_rrf`, `load_rrf_files`, `from_rrf`, `--mrconso`/`--mrsty`/`--language` and config `type = "rrf"` stay only as shorthands for `Mapping::rrf`.
2. **Formats:** UTF-8 delimited text read by the `csv` crate. `delimiter` (one byte), `header` and `quoting` are **required in every mapping, with no defaults**. Optional: `trailing_delimiter`, `comment` (one byte), `columns`.
3. **Mappings use values as they are:** `id`, `terms` (with `preferred` or `preferred_when`), `categories`, `keep_if` (`equals`, `in`, `not_in`, `empty`), `required` and `existing_concepts_only`. The **one exception** is a fixed `prefix` on a category column.
   - No splitting, joining, computed, numeric or conditional values.
4. **Columns** are numbers counted **from 0**, or header names when `header = true`.
5. **A mapping is a TOML file the user writes.** There is no dict or inline form. Paths in it resolve against its own folder, and unknown keys are errors. The **core** parses it, so every interface shares one parser.
6. **`language`** is an optional free-text label in the mapping, stored in the index header (`BuildOptions::language`) and shown by `info`. It is never used to filter, and defaults to `""`.
7. **Filtering across files:** `existing_concepts_only = true` makes a file add only to concept IDs that earlier files in the mapping gave at least one term.
8. **RRF indexes stay byte-identical.** The one accepted change: an empty `STR`, or one that normalizes to nothing, is skipped instead of indexed.
9. **Entry points:**
   - Rust: `Mapping`, `load_mapping`, `load_mapping_from`;
   - CLI: `build --mapping`, `match --mapping`;
   - config: `type = "mapping"`;
   - Python: `Vocabulary.from_mapping`, `Matcher.from_mapping`, `build_index_from_mapping`.
10. **No default source name** for mappings. The user names the source (`--source-name`, config `name`, `source_name=`), as for RRF today.
11. **Example mappings:** only GeoNames ships (R9.8). Nothing for RxNorm, OMOP, LOINC or GUDID.

## Steps

Each step leaves all nine AGENTS.md commands passing. Do them in order.

### Step 1: the core

1. **Dependencies** in `crates/core/Cargo.toml`:
   - `csv = "1.4"`;
   - `toml`, with the version and features the CLI uses (`default-features = false`, `["parse", "serde", "std"]`);
   - `serde = { version = "1", features = ["derive"] }`.
2. **New `crates/core/src/mapping.rs`**, exported from `lib.rs`, with the API in proposal §3:
   - `Mapping::from_file`, `Mapping::from_toml(text, folder)` and `Mapping::rrf(conso, sty, language)`;
   - `Mapping::paths()` and `Mapping::language()`;
   - `load_mapping(&Mapping, lowercase, normalize_unicode)` and `load_mapping_from(&Mapping, readers, lowercase, normalize_unicode)`;
   - the error types `MappingError` and `LoadError`.

   Document every public item.
3. **Parsing and checks,** all before any data file is opened:
   - unknown or missing keys;
   - a `delimiter` or `comment` that isn't exactly one byte;
   - a column given by name in a file with `header = false`;
   - a term entry with both `preferred` and `preferred_when`;
   - a `keep_if` condition without exactly one of `equals`, `in`, `not_in` and `empty`;
   - a file with neither `terms` nor `categories`;
   - a mapping with no `[[file]]`.

   Errors name the mapping file and the key.
4. **Reading:** a `csv::ReaderBuilder` per file, with `delimiter`, `has_headers`, `quoting`, `comment` and `flexible(true)`.
   - The loader checks the column count itself (proposal §2): `columns`, else the header's count, else the first row's. `trailing_delimiter` drops one empty last field.
   - Header names are resolved when the header is read; a name that isn't in the header is `LoadError::Column`.
   - Reuse one `StringRecord` per file.
5. **Rows:**
   - An empty `id` is an error, and so is an empty `required` column.
   - Rows failing any `keep_if` condition are skipped.
   - With `existing_concepts_only`, a row whose ID has no term yet is skipped. Add `ConceptStoreBuilder::has_concept(&str) -> bool` for this; make no other change to the builder.
   - Terms: empty values, and values whose `BuildOptions::index_term` is empty, are skipped. Add them in column order, so the first preferred flag wins (`store.rs`).
   - Categories: empty values are skipped. `prefix` is put before each non-empty value.
6. **Errors (R12.2):**
   - A data error gives the file and the one-based line where the record starts (`csv::Position::line`), never row text.
   - Never show the `csv` crate's error message, only the line from it. Invalid UTF-8, an unclosed quote and a wrong column count are all `LoadError::Row`.
7. **RRF on the mapping:**
   - `Mapping::rrf` is the RRF mapping in proposal §2, with the given language in the `LAT` filter and as the label.
   - Rebuild `load_rrf` and `load_rrf_files` on it, keeping their signatures, `RrfError`, `RrfFileError` and their messages, so their callers and tests don't change.
   - Before deleting the old loader's body, add a temporary test that builds every RRF vocabulary in the tests both ways and compares stores and index bytes, then remove the test with the old body:
     - the synthetic fixture with all three build settings;
     - the inline rows in `matcher.rs`, `rrf.rs` and the extractor tests;
     - the generated vocabularies in `index_file.rs`.

     Report its results in the notes.
   - `GOLDEN_BODY_CRC` must not change.

### Step 2: remove the GeoNames code

8. Delete `crates/core/src/geonames.rs`, its exports, and `crates/core/tests/geonames.rs`.
   - Port the tests that still apply to mapping tests in step 1's test file: file and line errors without row text, byte-identical builds with rows in any order, an index file matching the in-memory path. Use the same fixture through a mapping.
9. Delete from the CLI:
   - `build --geonames`, `--feature-classes`, `--countries`, `--min-population` and `GEONAMES_SOURCE` in `main.rs`;
   - config `type = "geonames"`, its keys and its unit test in `config.rs`;
   - `crates/cli/tests/geonames.rs`.
10. Keep `crates/core/tests/fixtures/synthetic/geonames.txt`.

### Step 3: CLI and config

11. **`build`:** the input is exactly one of `--mapping FILE` or `--mrconso` with `--mrsty`.
    - `--language` conflicts with `--mapping`.
    - `--lowercase`, `--normalize-unicode` and `--source-name` work with both.
    - `source_name` is checked before the mapping is read, as today.
12. **`match`:** `--mapping FILE` joins `--mrconso`/`--mrsty`, `--index` and `--config` as a vocabulary input, with the same conflicts as `--mrconso`.
    - The mapping file and every data file in it are inputs, so `--output` can't replace them.
13. **Config `type = "mapping"`:**
    - Keys: `mapping` (required, relative to the config file), `lowercase`, `normalize_unicode`, and every matching key. `name` is required.
    - `mrconso`, `mrsty`, `language`, `path` and `validate` are errors with this type, and `mapping` is an error with `rrf` and `index`.
    - Sources with the same canonical mapping path and the same normalization share one vocabulary (unit test with `Arc::ptr_eq`).
    - Update the module comment's example in `config.rs` and `main.rs`'s help text.

### Step 4: Python

14. Add, each releasing the GIL, with errors as the RRF functions raise them (`OSError` for files, `ValueError` for mappings, rows and names):
    - `Vocabulary.from_mapping(mapping, *, lowercase=False, normalize_unicode=False)`;
    - `Matcher.from_mapping(mapping, *, lowercase=False, normalize_unicode=False)`;
    - `build_index_from_mapping(mapping, output, *, lowercase=False, normalize_unicode=False, source_name=None)`. It checks `source_name` and parses the mapping before reading any data file.

    Export `build_index_from_mapping` from `mantis_extractor/__init__.py`. Write stubs and docstrings in `_core.pyi`; stubtest must pass. Run `uv sync` after the Rust changes.

### Step 5: the GeoNames worked example and docs

15. **`docs/examples/geonames/`** with the files in proposal §8:
    - **`README.md`:** download, columns, the mapping, the population filter, build, and match from the CLI, the config and Python. It explains:
      - why quoting is off (names may contain a literal `"`);
      - why the feature code has a prefix (`MT` the mountain against `MT` Malta);
      - that the population filter is the user's script, because a mapping can't express it (R9.6).

      It ends with: "Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0."
    - **`geonames.toml`:** exactly the mapping in proposal §8, with `path = "cities500.txt"`.
    - **`extractor.toml`:** a match config with one `type = "mapping"` source named `geonames`.
    - **`example.py`:** `build_index_from_mapping`, `Vocabulary.open`, an `Extractor` with that source, one match.
    - **`keep_population.py`:** standard library only. It takes input, output and a minimum; drops class `P` rows whose population is below the minimum or empty; and copies every other line byte for byte.
16. **CI tests:**
    - A CLI test and a Python test copy the synthetic fixture into a temporary folder as `cities500.txt`, next to copies of the example's files, and run them: `build --mapping`, `match --config extractor.toml`, `example.py` and `keep_population.py` on the fixture.
    - The CLI's `match --index` output, the config's output and Python's matches must agree.
    - A test checks that every example file the README quotes appears in it in full and unchanged.
17. **Docs:**
    - Update the architecture diagram in `README.md` and `docs/architecture.md`: one mapping input path, with RRF as a built-in mapping, and no planned GeoNames or SKOS loader.
    - Point the README's usage section to the example.
    - Mark the API sections of `docs/notes/M9-geonames.md` as replaced by M9a.

## Tests

Every behavior gets a test. For each one, say in a comment which section of the proposal, requirement or decision the expected result comes from.

- **Mapping parsing:**
  - every check in step 3, each with its error naming the mapping file and key;
  - paths resolved against the mapping's folder;
  - a delimiter given as TOML `"\t"`.
- **Formats:**
  - tab, comma and pipe delimiters;
  - quoting on: a quoted comma, and an escaped `""`;
  - quoting off: a literal `"` kept in a term;
  - header with columns by name, and without, by number;
  - `trailing_delimiter` with and without the extra field;
  - `comment` lines skipped;
  - a wrong column count;
  - a UTF-8 BOM at the start, with and without a header (R9.7);
  - invalid UTF-8;
  - CRLF line ends.
- **Mapping behavior:**
  - `preferred` and `preferred_when`, and the first preferred flag winning;
  - empty terms and terms that normalize to nothing skipped;
  - categories with and without `prefix`, and empty values skipped;
  - each `keep_if` form, alone and combined;
  - `required`;
  - `existing_concepts_only` across two files;
  - a concept with only categories left out;
  - several files feeding one concept.
- **Errors (R12.2):** for each data error, the message names the file and line and contains no word from the row. Reuse the recognizable-words approach from M4 and M9.
- **Determinism (R8.6):** two builds of the same mapping give byte-identical files, and so do the same rows in another order.
- **Round trip:** an in-memory vocabulary and a built index give identical matches over an option grid (as in `crates/core/tests/index_file.rs`).
- **RRF:**
  - the temporary both-ways test (step 7);
  - `GOLDEN_BODY_CRC` unchanged;
  - every existing RRF test passing unchanged, except where an empty `STR` is now skipped. List any such test in the notes.
- **CLI and config:**
  - `build --mapping` then `match --index` equals `match --mapping` and config `type = "mapping"`, apart from the config's source keys;
  - the conflicts in steps 11–12;
  - bad config keys for each type;
  - vocabulary sharing;
  - output protection for mapping and data files.
- **Python:**
  - `from_mapping` (both classes) against `build_index_from_mapping` plus `Vocabulary.open`;
  - error types;
  - `source_name` checked before reading.
- **The example** (step 16).

## Measurements

On the maintainer's machine, reusing M10a's UMLS build as the "before" result, so the old loader isn't built again. Reported in the notes.

- **Settings, the same as M10a's** (M10a decision 5):
  - UMLS 2026AB from `MANTIS_EXTRACTOR_UMLS_DIR`;
  - every English row (`LAT = ENG`), with no SAB, TTY or SUPPRESS filter, and every semantic type;
  - lowercase on, Unicode normalization off;
  - the same entry point (CLI `build` or Python `build_index`) and release build that M10a used.

  Read these from M10a's notes and results. If they're missing or unclear, stop and write the question.
- **Before:** M10a's recorded build time and peak memory, its index data file, and the commit it was built from. Don't rebuild them.
- **After:** build three times with M9a through the RRF shorthand. Report the median time and peak memory, measured as M10a measures them.
- **Bytes:** compare M9a's data file with M10a's. If the version string in the header differs, compare the bodies instead: the bytes after the header, and the stored body CRC.
- **Accepted** if the bytes (or bodies) are identical and M9a's median build time is no more than 10% above M10a's.
  - M10a built once, so a single slow run is noise until confirmed. If M9a is more than 10% slower, check out M10a's commit, build three times there, and compare medians before concluding.
- Give the agent's own build-time comparison on the synthetic and generated vocabularies too.
- If M10a hasn't recorded its UMLS build when M9a reaches this point, list the measurement in the notes as waiting for it.

## Allowed dependencies

- **Core:** `csv` 1.4, `toml` (as the CLI uses it) and `serde` with `derive`. Nothing else new.
- **CLI and bindings:** nothing new.
- **Example scripts:** the Python standard library only.

## Out of scope

- Any source-specific code, flag, config type or Python function (R9.4).
- Example mappings for anything but GeoNames (R9.8).
- Transformations other than the category `prefix`: splitting lists in a field, joining columns, numeric or conditional filters, computed values (R9.6).
- A dict or inline mapping form, and overriding a mapping's paths from the command line.
- Formats R9.7 excludes:
  - encodings other than UTF-8;
  - multi-byte delimiters;
  - compressed files;
  - SKOS, OBO, JSON, XML, spreadsheets.
- Changes to the index format (D4), to matching or retrieval (D13), or to `ConceptStoreBuilder` beyond `has_concept`.
- M9's benchmark tools (`tools/geonames/`, M9 steps 7–12). M9 resumes after M9a.
- Changes to CI workflows, `pyproject.toml`, the workspace `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- Committing any GeoNames, UMLS or other real vocabulary data (D5).
- Any git commit, push or branch.

## Done when

- All nine commands in AGENTS.md pass from the repo root (run `uv sync` after Rust changes).
- No GeoNames-specific code remains in `crates/` or `python/`.
- `GOLDEN_BODY_CRC` is unchanged.
- The step 7 comparison found no difference.
- The GeoNames example runs in CI from the CLI, the config and Python, with matching results.
- The UMLS measurement is written up, or listed in the notes as waiting for the maintainer's machine.

## Notes file

Write `docs/notes/M9a-source-agnostic-input.md` with these sections:
- **Summary**
- **Public API:** the mapping format, Rust, CLI, config and Python, with a short example of each
- **RRF:** the both-ways comparison and its results, and any test changed by the empty-`STR` rule
- **Tests:** what was compared, how many cases
- **Measurements**
- **Deviations:** check `git diff` against this file and the proposal
- **Dependencies**
- **Questions**
- **Suggested next steps:** including what M9's benchmark needs from the mapping when it resumes

Then stop. Don't resume M9 or start M10.
