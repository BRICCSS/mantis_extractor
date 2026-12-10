# M9a design proposal: source-agnostic index input

**Status:** proposal for the maintainer, written from [tasks/M9a-source-agnostic-input-brief.md](../tasks/M9a-source-agnostic-input-brief.md) on 2026-12-10. It follows R9.4–R9.8 and D14 as decided that day. The maintainer answered all six questions the same day (see [Maintainer's answers](#maintainers-answers-2026-12-10)). The task file follows. Code references are to `d175daa`.

## Summary

- **One input path for every source.** A user writes a **mapping**: a TOML file describing one or more delimited files and which columns hold the concept ID, terms, preferred term and categories, with row filters. The core reads the files with the `csv` crate and builds the same `ConceptStore` as today. Index file, `Vocabulary`, `Extractor` and reload are unchanged.
- **The core parses the mapping,** so Rust, Python, the CLI and the config share one parser and one set of features (R9.5). This adds `csv`, `toml` and `serde` to the core (question 1).
- **Format keys are explicit:** `delimiter`, `header` and `quoting` have no defaults, because a wrong default silently garbles data. For example, quoting on in a tab-separated file eats `"`.
- **RRF becomes a built-in mapping.** `load_rrf`, `load_rrf_files`, `--mrconso`/`--mrsty`, `from_rrf` and config `type = "rrf"` stay, as shorthands built on `Mapping::rrf`. Indexes stay byte-identical: the golden body CRC test pins it, and a build of the real UMLS release confirms it.
- **New entry points:**
  - `build --mapping FILE` and `match --mapping FILE` in the CLI;
  - config `type = "mapping"`;
  - Python `Vocabulary.from_mapping`, `Matcher.from_mapping` and `build_index_from_mapping`.
- **The GeoNames code from M9 is removed.** The GeoNames worked example (R9.8) replaces it: a mapping file, a config, a Python script and a small population-filter script, all run in CI on the synthetic fixture.
- **Categories from different columns can collide.** GeoNames' feature code `MT` (mountain) and country code `MT` (Malta) are both just `MT`. Answer 2 allows a fixed `prefix` per category column (`{ column = 7, prefix = "code:" }`), the one exception to "values as they are".

## 1. Checking the sources (brief, next step)

Checked on 2026-12-10 against the official documentation. None of the files was downloaded: OMOP, LOINC and RxNorm need an account or a licence.

| Source | Result |
|---|---|
| GeoNames | **Confirmed:** "tab-delimited text in utf8 encoding", 19 columns in the order the M9 fixture uses. No header. The readme says nothing about quoting, so quoting must be off. Feature codes are unique across feature classes on the part of the codes page that was read. |
| RxNorm | **Confirmed, with a correction to the brief:** `RXNCONSO.RRF` follows MRCONSO's 18 columns, and the documented sample row ends with a trailing `\|`. RxNorm **does** have a semantic-type file, `RXNSTY.RRF` ("All concepts in RxNorm are assigned at least one semantic type"). So RxNorm is the UMLS mapping with other file names: `Mapping::rrf` covers it. |
| OMOP (Athena) | **Partly confirmed.** The CDM 5.4 table definitions give CONCEPT's columns (`concept_id`, `concept_name`, `domain_id`, `vocabulary_id`, `concept_class_id`, `standard_concept`, `concept_code`, `valid_start_date`, `valid_end_date`, `invalid_reason`). The delimiter, header row and quoting of Athena's download aren't documented on the pages read. Still to check against a real download. |
| LOINC | **Not checked:** loinc.org refuses automated access. The brief's description stays unverified. |
| GUDID | **Partly confirmed:** "pipe delimited format", `.txt` files in a zip. File names, header row and columns aren't on the pages read; the schema page wasn't fetched. |

None of this changes the design: every confirmed layout fits it. Under R9.8, the unconfirmed ones only matter if someone later wants to ship an example mapping for them.

## 2. The mapping file

A mapping is a TOML file the user writes. Paths in it resolve against the mapping file's folder. Unknown keys are errors.

```toml
# Optional free-text label, stored in the index header and shown by `info` (R9.6).
# Never used to filter. Default "".
language = "ENG"

[[file]]                      # one table per file, read in this order
path = "MRCONSO.RRF"

# Format (R9.5). delimiter, header and quoting are required: no defaults.
delimiter = "|"               # exactly one byte; TOML "\t" for tab
header = false                # true: the first row names the columns
quoting = false               # true: "..." quoting, as in CSV
trailing_delimiter = true     # optional: a row may end with one extra delimiter, which is dropped
comment = "#"                 # optional: lines starting with this byte are skipped
columns = 18                  # optional: required column count; default: the header's or the first row's

# Mapping (R9.6). A column is a number counted from 0, or a header name if header = true.
id = 0
terms = [
  { column = 14, preferred_when = { column = 6, equals = "Y" } },
]
categories = []
keep_if = [                   # every condition must hold
  { column = 1, equals = "ENG" },
]
required = [1]                # optional: an empty value here is an error, not a skipped row
existing_concepts_only = false

[[file]]
path = "MRSTY.RRF"
delimiter = "|"
header = false
quoting = false
trailing_delimiter = true
columns = 6
id = 0
categories = [1]
required = [1]
```

### Format keys

| Key | Required | Meaning |
|---|---|---|
| `path` | yes | The file, relative to the mapping file's folder. Plain text, not compressed (R9.7). |
| `delimiter` | yes | One byte. A multi-byte string, such as `"||"` or a non-ASCII character, is a mapping error. |
| `header` | yes | Whether the first row names the columns. Columns given by name require `true`. |
| `quoting` | yes | Whether `"` quotes fields (the `csv` crate's quoting). Off for RRF and GeoNames, whose values may contain a literal `"`. |
| `trailing_delimiter` | no, default `false` | Each row may end with one extra delimiter; an empty last field is dropped. RRF rows end with `\|`, and today's loader accepts rows with or without it, so this keeps that exactly. |
| `comment` | no | One byte. Lines starting with it are skipped (maintainer's answer 5). |
| `columns` | no | Every row must have this many columns, after the trailing delimiter is dropped. Without it, the header's count, or else the first row's, is required. A row with another count is an error. |

The `csv` crate reads with `flexible(true)`, and the column count is checked by the loader, so the check and its error message are the loader's own. A UTF-8 byte-order mark at the start is dropped by the crate (R9.7) and pinned by a test.

### Mapping keys

| Key | Required | Meaning |
|---|---|---|
| `id` | yes | The concept ID column. An empty ID is an error. The value is used as it is. |
| `terms` | no | Term columns, in order. Each entry has `column` and at most one of:<ul><li>`preferred = true`: every term from this column is preferred;</li><li>`preferred_when = { column, equals }`: preferred when that column has that value.</li></ul>Empty values, and values that normalize to nothing, are skipped. |
| `categories` | no | Category columns. Each entry is a column, or `{ column, prefix }` to put a fixed text before every value from that column (answer 2), so categories from different columns can't collide. Empty values are skipped, with no prefix added. |
| `keep_if` | no | Conditions that must all hold for the row to be used. Each has `column` and exactly one of:<ul><li>`equals = "x"`;</li><li>`in = [..]`;</li><li>`not_in = [..]`;</li><li>`empty = true` or `empty = false`.</li></ul>Values are compared exactly, as they are. |
| `required` | no | Columns whose empty value is an error. RRF uses it to keep today's errors for an empty `LAT` or `TUI`. |
| `existing_concepts_only` | no, default `false` | The file adds terms and categories only to concept IDs that earlier files gave at least one term (maintainer's answer 3). |

A file needs at least `terms` or `categories`; a mapping needs at least one file. Both are checked before any data file is opened. Header names are checked when the header row is read, before any data row.

### Behavior kept from the RRF and GeoNames loaders

- **The first preferred flag wins** for each (normalized term, concept), in mapping order: files in order, rows in order, term columns in order. This is the store's existing rule (`store.rs`).
- **A concept with no terms is left out,** with its categories. So a MRSTY-style category file needs no flag.
- **Determinism (R8.6):** the store is ordered, and the index sorts concepts. `existing_concepts_only` only looks IDs up. A test builds the same rows in another order and gets the same bytes.
- **Errors (R12.2):**
  - Data errors name the file and the one-based line of the record's start, never row text.
  - The `csv` crate's own error messages are never shown, only mapped to line numbers. Some of them describe the field.
  - Mapping errors name the mapping file and the key, or a header column name. Those come from the user's mapping and the file's header, not from document text.

## 3. Rust API (core)

```rust
pub struct Mapping { /* validated; paths resolved */ }

impl Mapping {
    /// Parse and check a mapping file. Paths resolve against its folder.
    pub fn from_file(path: &Path) -> Result<Mapping, MappingError>;
    /// The same from text, with paths resolved against `folder`.
    pub fn from_toml(text: &str, folder: &Path) -> Result<Mapping, MappingError>;
    /// The built-in UMLS RRF mapping: MRCONSO and MRSTY (or RXNCONSO and RXNSTY),
    /// keeping rows whose LAT equals `language`, with `language` as the label.
    pub fn rrf(conso: &Path, sty: &Path, language: &str) -> Mapping;
    /// The data files, in order, so callers can list their inputs.
    pub fn paths(&self) -> impl Iterator<Item = &Path>;
    pub fn language(&self) -> &str;
}

/// Read every file of the mapping and build the store.
pub fn load_mapping(mapping: &Mapping, lowercase: bool, normalize_unicode: bool)
    -> Result<ConceptStore, LoadError>;
/// The same, reading the files from `readers` (one per file, in order) instead of paths.
pub fn load_mapping_from(mapping: &Mapping, readers: Vec<Box<dyn BufRead + '_>>,
                         lowercase: bool, normalize_unicode: bool)
    -> Result<ConceptStore, LoadError>;
```

- **Errors:**
  - `MappingError`: the mapping file, then a kind: I/O, TOML syntax, unknown or missing key, bad delimiter, a name column without a header, and so on.
  - `LoadError`:
    - `Io(path, kind)`;
    - `Row(path, line)`: wrong column count, not UTF-8, an empty ID or required value, or a quoting error;
    - `Column(path, name)`: a header name that isn't in the file.
- **Columns count from 0** (answer 3).
- **`BuildOptions`** keeps its three fields; `language` is now the label. The index format doesn't change (D4).
- **`ConceptStoreBuilder`** gains `has_concept(&str) -> bool`, for `existing_concepts_only`.
- **RRF shorthands are unchanged in signature and messages:**
  - `load_rrf(conso, sty, options)` becomes `load_mapping_from(&Mapping::rrf(.., &options.language), ..)`.
  - `load_rrf_files` becomes `load_mapping`.
  - Errors are mapped back to `RrfError { table, line }` and `RrfFileError`, so the dozen tests and callers that use them don't change.
- **New dependencies of the core** (question 1):
  - `csv` 1.4: accepted in D14;
  - `toml` and `serde` with `derive`: needed to parse the mapping in the core. `toml` is already in the workspace through the CLI, and `serde_core` already comes in with `csv`. Both are pure Rust.

## 4. CLI and config

```console
speed-metal-oxide build --mapping geonames.toml --output geonames.smo --source-name geonames
speed-metal-oxide match --mapping geonames.toml --threshold 1.0 --input docs/
speed-metal-oxide build --mrconso MRCONSO.RRF --mrsty MRSTY.RRF --output umls.smo   # shorthand
```

- **`build`:** the input is exactly one of `--mapping` or `--mrconso` with `--mrsty`.
  - `--language` belongs to the RRF shorthand and conflicts with `--mapping`; the mapping carries its own label.
  - `--lowercase`, `--normalize-unicode` and `--source-name` work with both.
  - There is no default source name.
- **`match`:** `--mapping` joins `--mrconso`/`--mrsty` and `--index` as a vocabulary input, with the same conflicts.
- **Config:**

  ```toml
  [[source]]
  name = "geonames"            # required, as for type = "rrf"
  type = "mapping"
  mapping = "geonames.toml"    # relative to the config file
  lowercase = false            # also normalize_unicode, and every matching key
  threshold = 1.0
  ```

  - `mrconso`, `mrsty`, `language`, `path` and `validate` are errors with `type = "mapping"`, and `mapping` is an error with the other types.
  - Sources with the same mapping file (canonical path) and the same normalization share one vocabulary.
  - The mapping file and all its data files count as inputs, so `--output` can't replace them.
- `type = "rrf"` stays as the shorthand.

## 5. Python

```python
from speed_metal_oxide import Matcher, Vocabulary, build_index_from_mapping

geo = Vocabulary.from_mapping("geonames.toml")                  # in memory
build_index_from_mapping("geonames.toml", "geonames.smo", source_name="geonames")
matcher = Matcher.from_mapping("geonames.toml", lowercase=False)
```

- **Signatures:**
  - `from_mapping(mapping, *, lowercase=False, normalize_unicode=False)` on both `Vocabulary` and `Matcher`;
  - `build_index_from_mapping(mapping, output, *, lowercase=False, normalize_unicode=False, source_name=None)`. It checks `source_name` and parses the mapping before reading any data file.
- **Behavior as for the RRF functions:** the GIL is released, and errors map to `OSError` for files and `ValueError` for mappings and rows.
- **Not added:** a dict form of the mapping. One format everywhere (maintainer's answer 4).
- **`Matcher.from_mapping`** keeps the one-interface rule: `Matcher.from_rrf` exists, so the general path should too (question 4).
- **Stubs:** in `_core.pyi`, with stubtest passing.

## 6. RRF as a built-in mapping, byte for byte

`Mapping::rrf(conso, sty, language)` is the TOML in §2 with `language` in the filter and the label. Proof that nothing changes:
- `GOLDEN_BODY_CRC` in `crates/core/tests/index_file.rs` must not change. It covers the synthetic fixture with default options.
- A transition test, written while both loaders exist and then deleted with `rrf.rs`'s old body, builds every RRF test vocabulary both ways and compares stores and index bytes. The vocabularies are the fixture with all three build settings, the inline rows in `matcher.rs`, `rrf.rs` and the extractor tests, and the generated vocabularies in `index_file.rs`.
- **On the maintainer's machine:** M10a's UMLS 2026AB build is the "before" result. Build with M9a using M10a's settings: every English row, every semantic type, lowercase on, Unicode normalization off. Then compare the data files' bytes and the build times. Accepted if the bytes are identical and the build is no more than 10% slower. Changed 2026-12-10 to reuse M10a's build: the task file has the details.

Behavior that changes for malformed or unusual RRF, all in the deviations list:
- An empty `STR` was indexed as an empty term. Now it is skipped, as are terms that normalize to nothing. The real UMLS has no empty `STR`, so its bytes don't change.
- Error messages for row problems stay "invalid or unreadable MRCONSO row at line N", but the line is now the line of the record's start from the `csv` crate. With quoting off and no embedded newlines, that is the same number.

## 7. Removing the GeoNames code

| Remove | Replace with |
|---|---|
| `crates/core/src/geonames.rs` and its exports in `lib.rs` | nothing; the mapping covers it |
| `crates/core/tests/geonames.rs` | mapping tests on the same fixture: file and line errors, row order, round trip through an index file. The GeoNames cases move to the example's tests (§8) |
| `build --geonames`, `--feature-classes`, `--countries`, `--min-population`, `GEONAMES_SOURCE` in `main.rs` | `build --mapping` |
| config `type = "geonames"`, its keys and unit test in `config.rs` | config `type = "mapping"`; the vocabulary-sharing unit test is rewritten for it |
| `crates/cli/tests/geonames.rs` | `crates/cli/tests/mapping.rs` |
| `docs/notes/M9-geonames.md` sections on the API | a note that M9a replaced them, kept as history |

`crates/core/tests/fixtures/synthetic/geonames.txt` stays.

## 8. The GeoNames worked example (R9.8)

`docs/examples/geonames/`:

| File | What it is |
|---|---|
| `README.md` | The walkthrough: download, look at the columns, write the mapping, the population filter as a script, build, match from the CLI, the config and Python. It ends with the CC BY 4.0 attribution. |
| `geonames.toml` | The mapping (below). |
| `extractor.toml` | A match config with one `type = "mapping"` source. |
| `example.py` | Python: `build_index_from_mapping`, `Vocabulary.open`, one `Extractor`, one match. |
| `keep_population.py` | The user's own script, standard library only: drop class `P` rows below a population, and copy other rows byte for byte. It is there to show where a mapping ends (R9.6). |

```toml
# GeoNames main table (cities500.txt, allCountries.txt, ...), unzipped.
# Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0.

[[file]]
path = "cities500.txt"
delimiter = "\t"
header = false
quoting = false             # names can contain a literal "
columns = 19
id = 0                      # geonameid
terms = [
  { column = 1, preferred = true },   # name
  { column = 2 },                     # asciiname
]
categories = [
  6,                                  # feature class: P, A, ...
  { column = 7, prefix = "code:" },   # feature code: code:PPLC, code:ADM1, ...
  8,                                  # country code: FR, US, ...
]
keep_if = [
  { column = 6, in = ["P", "A"] },    # populated places and administrative areas
]
```

- **Why the feature code has a prefix:** codes and country codes share values, such as `MT` (mountain, Malta), `CH` (church, Switzerland) and `ST` (street, São Tomé and Príncipe). Without the prefix, a filter on `MT` couldn't tell them apart. With it, `accepted_categories = ["code:PPLC"]` means capitals and `["MT"]` means Malta. The README explains this; it is the reason `prefix` exists.
- **The README gives the matching settings** the proposal for M9 found for place names: case-sensitive, no folding (M9 proposal §2).
- **CI:**
  - A CLI test and a Python test copy the synthetic fixture into a temporary folder as `cities500.txt`, next to the example's files, and run them: `build --mapping`, `match --config extractor.toml`, `example.py` and `keep_population.py`.
  - Their results must agree with each other.
  - A test checks that every file the README quotes is quoted in full and unchanged, so the walkthrough can't drift from the files CI runs.
- **No GeoNames data is committed** (D5).

## 9. Sketches for the other sources (not shipped)

These show that the design covers the brief's sources. Under R9.8 they ship only after someone checks them against real files.
- **RxNorm:** `Mapping::rrf("RXNCONSO.RRF", "RXNSTY.RRF", "ENG")`, or the CLI shorthand with those paths.
- **OMOP**, assuming Athena's files are tab-delimited with a header, which is unconfirmed:

  ```toml
  [[file]]
  path = "CONCEPT.csv"
  delimiter = "\t"
  header = true
  quoting = false
  id = "concept_id"
  terms = [{ column = "concept_name", preferred = true }]
  categories = ["domain_id", "vocabulary_id", "concept_class_id"]
  keep_if = [{ column = "standard_concept", equals = "S" }, { column = "invalid_reason", empty = true }]

  [[file]]
  path = "CONCEPT_SYNONYM.csv"
  delimiter = "\t"
  header = true
  quoting = false
  id = "concept_id"
  terms = [{ column = "concept_synonym_name" }]
  existing_concepts_only = true
  ```

- **LOINC:**
  - `delimiter = ","`, `header = true`, `quoting = true`;
  - `LONG_COMMON_NAME` preferred, plus `SHORTNAME` and `DisplayName`;
  - `STATUS` equals `ACTIVE`;
  - `RELATEDNAMES2` needs the user's own split (R9.6).

## 10. Work and order

One milestone, five steps, each leaving every AGENTS.md check passing:

| Step | What | Size |
|---|---|---|
| 1 | Core: `csv`, `toml` and `serde`; `Mapping`, `load_mapping`, `load_mapping_from`, the errors and `has_concept`; RRF shorthands rebuilt on it, with the transition test and the golden CRC; the BOM test | Large: the bulk of the work, about the size of M9's steps 1–3 plus the RRF rework |
| 2 | Remove the GeoNames code (§7) and port its tests | Small |
| 3 | CLI `build --mapping`, `match --mapping`, config `type = "mapping"` and tests | Medium: like M9's steps 5–6 |
| 4 | Python `from_mapping` (both), `build_index_from_mapping`, stubs, tests | Medium: like M9's planned step 4 |
| 5 | The GeoNames example and its CI tests; the README and docs pointers | Medium |

Then, on the maintainer's machine:
- the UMLS byte-for-byte and build-time comparison (§6);
- M9 resumes: its benchmark builds GeoNames indexes through `geonames.toml`, and its `tools/` scripts write mappings for the other GeoNames files.

## Open questions for the maintainer

1. **Core dependencies:** may the core also depend on `toml` and `serde` (derive), to parse the mapping once for every interface? The alternative is to parse in the CLI and the Python bindings separately, with two copies of the same rules.
2. **Category collisions:** values from different category columns can be equal (`MT` the feature code and `MT` the country). Options:
   - accept it and document it, as the GeoNames example does by leaving codes out;
   - allow a fixed `prefix` per category column (`{ column = 8, prefix = "country:" }`). That is a constant joined to the value, so it's a small exception to "values as they are".
3. **Column numbers count from 0,** as in Python and Rust, and as in the M9 task. RRF documentation and `cut`/`awk` count from 1. Is 0 right?
4. **`Matcher.from_mapping`:** add it, for symmetry with `Matcher.from_rrf` and the one-interface rule? M9 had excluded `Matcher.from_geonames`.
5. **RRF changes for unusual input** (§6): empty `STR` skipped instead of indexed. Acceptable?
6. **Required format keys:** `delimiter`, `header` and `quoting` have no defaults. Right, or should `quoting` default to `true` like the `csv` crate?

## Maintainer's answers (2026-12-10)

1. **Dependencies:** `toml` and `serde` (derive) may be added to the core, next to `csv`. The mapping is parsed once, in the core, for every interface.
2. **Category prefix:** allowed. A category entry may be `{ column, prefix }`, a fixed text put before each non-empty value, so categories from different columns can't collide. It is the one exception to "values as they are" (R9.6). The GeoNames example uses it for the feature code.
3. **Columns count from 0,** as is most common in programming.
4. **`Matcher.from_mapping`:** added. The maintainer accepted the recommendation without needing more detail. `Matcher` is the single-vocabulary class that mirrors QuickUMLS's API, and `Matcher.from_rrf` already exists, so the general path gets the same entry point.
5. **Empty RRF terms are skipped** instead of indexed, as are terms that normalize to nothing. This is a deviation for unusual input only; the real UMLS's bytes don't change.
6. **`quoting` stays required,** like `delimiter` and `header`. A default of on would silently garble tab- and pipe-delimited files whose values contain a literal `"`, such as RRF and GeoNames.
