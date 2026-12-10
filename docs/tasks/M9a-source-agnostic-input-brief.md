# M9a: source-agnostic index input (draft brief)

**Status:** Done. Design proposal: [notes/M9a-design-proposal.md](../notes/M9a-design-proposal.md), all questions answered. Task file: [M9a-source-agnostic-input.md](M9a-source-agnostic-input.md). The principle, the formats, the mapping rule and the brief's questions were all decided on 2026-12-10: R9.4–R9.8 in [requirements.md](../requirements.md) and D14 in [decisions.md](../decisions.md).
**Blocks:** M10 (release). GeoNames-specific code must not ship.

## What is decided (2026-12-10)

- **No source has its own input code** (R9.4). No source gets its own Rust or Python code, CLI flags or config type. UMLS RRF becomes a built-in mapping with shorthands (answer 1). Code per source doesn't generalize to the vocabularies in D7, so the project couldn't be useful at scale that way.
- **Formats** (R9.5): any UTF-8 delimited text file that the Rust `csv` crate reads with the options the project exposes:
  - a one-byte delimiter;
  - quoting on or off;
  - a header row or none, with columns named or numbered;
  - an optional comment character.
- **Mappings use column values as they are** (R9.6): ID, terms, preferred term, categories, and row filters (equals, in a list, not in a list, empty, not empty). Several files may feed the same concept IDs.
  - No transformations: no joining, no splitting (including lists inside one field), no computed, conditional or numeric conditions.
  - Anything else is the user's script, run before building.
- **Out** (R9.7): other encodings, multi-byte delimiters, compressed files, and formats that aren't delimited text (SKOS, OBO, JSON, XML, spreadsheets).
- **Byte-order mark:** a UTF-8 BOM at the start of a file is ignored, with or without a header row.
  - Checked in the crate source on 2026-12-10: `csv-core`'s `strip_utf8_bom` drops it on the parser's first read.
  - Not yet confirmed against the 1.4.0 release. A test must pin it when the dependency is added.
- **One interface:** Rust, Python, the CLI and the config share the parser and the mappings. So exposing `ConceptStoreBuilder` to Python (direction C) is set aside, and a neutral TSV format (direction A) is just one mapping.
- **The `csv` crate** is accepted as a core dependency: 1.4.0, pure Rust, MIT or Unlicense.
- **GeoNames is the worked example** (R9.8): documentation that shows users how to set up a source and its column mapping, from the downloaded file to a built index and a match. Details are in the next section.
- **GeoNames ships in the first release:** both the worked example and M9's speed benchmark (R11). Neither may be cut.

## Sources the design must handle

Named by the maintainer on 2026-12-10, plus GeoNames from M9. Checked against official documentation on 2026-12-10 ([proposal §1](../notes/M9a-design-proposal.md#1-checking-the-sources-brief-next-step)): GeoNames and RxNorm confirmed; OMOP partly; GUDID partly; LOINC not reachable. Unconfirmed details must be checked against real files before any example mapping for that source ships (R9.8).

| Source | Layout | ID | Terms | Categories | Likely filters |
|---|---|---|---|---|---|
| UMLS (RRF) | `\|`, no header, trailing `\|`, quoting off; MRCONSO + MRSTY | CUI (column 0) | `STR`, preferred where `ISPREF = Y` | MRSTY `TUI` | `LAT`; perhaps `SAB`, `SUPPRESS` |
| RxNorm (RRF) | `RXNCONSO.RRF` + `RXNSTY.RRF`: the same layouts as MRCONSO and MRSTY (corrected 2026-12-10; RxNorm does have semantic types) | `RXCUI` | `STR` | `RXNSTY` `TUI` | `SAB = RXNORM`, `SUPPRESS`, `TTY` |
| OMOP vocabularies (Athena) | `CONCEPT.csv` + `CONCEPT_SYNONYM.csv`. Athena's ".csv" files are believed to be **tab**-delimited | `concept_id` | `concept_name` (preferred); synonyms from the second file | `domain_id`, `vocabulary_id`, `concept_class_id` | `standard_concept = S`, empty `invalid_reason`, `vocabulary_id` |
| LOINC | `Loinc.csv`: comma-separated, quoted fields that can contain commas | `LOINC_NUM` | `LONG_COMMON_NAME` (preferred), `SHORTNAME`, `DisplayName`. `RELATEDNAMES2` is a `;`-separated list, so splitting it is the user's script (R9.6) | `CLASS`, `CLASSTYPE` | `STATUS = ACTIVE` |
| GUDID | `\|`-delimited `.txt`, several files | device identifier | name and description fields | from a GMDN file | to be worked out |
| GeoNames (M9 test case) | tab, no header, quoting off, 19 columns | `geonameid` (column 0) | `name` (preferred), `asciiname` | class, code and country as separate columns. `P.PPLC` would be a join, so not supported | class and country with "in a list". The population filter is numeric, so it's the user's script |

What this shows:
- **Quoting must be switchable.** LOINC needs it on; RRF and GeoNames need it off, because their values can contain a literal `"`.
- **Columns must be addressable by name** (OMOP, LOINC) **and by position** (RRF, GeoNames).
- **Two files per vocabulary is common** (MRCONSO + MRSTY, RXNCONSO + RXNSTY, CONCEPT + CONCEPT_SYNONYM). Since the store merges by concept ID, each file only adds terms or categories; no real join is needed. The exception is filtering across files, decided as a per-file flag (answer 3).
- **A preferred flag comes in two forms:** a dedicated column (`concept_name`, `LONG_COMMON_NAME`, `name`) or a flag value in another column (`ISPREF = Y`).
- **RRF fits the mapping completely,** so the RRF loader becomes a built-in mapping (answer 1).

## The GeoNames worked example (R9.8)

Delivered with the mapping, as part of M9a:
- **Format options:** tab-delimited, no header, quoting off. The page should explain why quoting is off: GeoNames names can contain a literal `"`.
- **The mapping:**
  - `geonameid` (column 0) is the concept ID;
  - `name` (column 1) is the preferred term, and `asciiname` (column 2) another term;
  - feature class (6), feature code (7) and country (8) are categories;
  - "in a list" filters on class and country.
- **The boundary, shown on purpose:**
  - GeoNames' population filter is numeric and applies to class P only, so it's not a mapping feature.
  - `P.PPLC` as one category would be a join.
  - The example shows a short user script for the population filter, run before building. This is how users learn where the line is (R9.6).
- **Interfaces:** the same mapping from the CLI (`build`), the match config and Python. The example shows they share one format.
- **Data:**
  - The code runs in CI on `crates/core/tests/fixtures/synthetic/geonames.txt`.
  - The text tells users to download `cities500` or another file themselves.
  - No GeoNames data is committed (D5).
  - It includes the attribution: "Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0."
- **Where it lives:** with the user documentation, for example `docs/examples/geonames.md` plus the mapping file it uses (the mapping is a user-written TOML file, answer 4).

M9's benchmark, when it resumes, builds its GeoNames indexes with this same mapping.

## What has to change before release

The GeoNames-specific code merged in M9 is removed (R9.4):

| Where | What |
|---|---|
| `crates/core/src/geonames.rs`, exports in `lib.rs` | `load_geonames`, `load_geonames_files`, `GeoNamesOptions`, `check_feature_class` and four error types |
| `crates/core/tests/geonames.rs` | loader tests |
| `crates/cli/src/main.rs` | `build --geonames`, `--feature-classes`, `--countries`, `--min-population`, the `geonames` default source name |
| `crates/cli/src/config.rs` | `type = "geonames"` and its keys, its unit test, the module comment's example |
| `crates/cli/tests/geonames.rs` | CLI and config tests |

- M9 step 4 (`Vocabulary.from_geonames`, `build_geonames_index`) is not to be built.
- Keep `crates/core/tests/fixtures/synthetic/geonames.txt`. It is made-up data, and a good test of the general path: tab-delimited, no header, quoting off.
- Some M9 tests carry over as mapping tests: errors that give file and line only, deterministic builds in any row order, and an index file matching the in-memory path.

## What the design must keep

From the RRF and GeoNames loaders:
- **Errors** give the file and one-based line, never row text (R12.2).
- **Results are deterministic** (R8.6): same rows in any order, same index bytes.
- **Names that normalize to nothing are skipped,** and a concept with no terms is left out.
- **Normalization options** (`lowercase`, `normalize_unicode`) are recorded in the index (R8.4).
- **Every interface works:** Rust, Python, CLI `build`, and the match config. An in-memory vocabulary and a built index give identical matches.

## Answers (maintainer, 2026-12-10)

Recorded in D14 and R9.4–R9.8.

1. **RRF becomes a built-in mapping:** one code path. `--mrconso`/`--mrsty` and `from_rrf` stay as shorthands, and RRF indexes stay byte-identical (the golden body CRC test). RxNorm is the same mapping with `RXNCONSO.RRF` and `RXNSTY.RRF`.
2. **No example mappings besides GeoNames in the first release.** Others come only after being checked against real files.
3. **Filtering across files: a per-file flag.** A file may add only to concept IDs that earlier files created (OMOP synonyms of standard concepts).
4. **The mapping is a TOML file the user writes,** the same for CLI `build`, the match config and Python. Paths in it resolve against its folder. The maintainer's worry, that extra files suggest which sources are supported, is met by answer 2.
5. **The comment character is exposed:** optional, off by default.
6. **Language is an optional free-text label** in the mapping, stored in the header and shown by `info`, never used to filter. The RRF mapping sets `ENG`.
7. **Benchmark scripts in `tools/` may name GeoNames,** but build indexes only through the example mapping.

## Next step

An agent:
- checks the source table against real files where they can be downloaded;
- writes the design proposal (`docs/notes/M9a-design-proposal.md`) covering, as for M5, M6 and M9:
  - the mapping's TOML keys;
  - the Rust and Python API;
  - the CLI `build --mapping` and the match-config source form;
  - RRF as a built-in mapping, with a byte-identical test;
  - the GeoNames worked example;
  - the removal of the GeoNames code;
  - an estimate of the work.

The maintainer then decides from the proposal, and the task file follows.
