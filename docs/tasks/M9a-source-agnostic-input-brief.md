# M9a: source-agnostic index input (draft brief)

**Status:** Draft. Captures the maintainer's concern of 2026-12-10. Not ready to assign: the plan is still to be written. The principle is recorded as R9.4 in [requirements.md](../requirements.md) and D14 in [decisions.md](../decisions.md); the design is open.
**Blocks:** M10 (release). GeoNames-specific code must not ship.

## The principle

Raised by the maintainer on 2026-12-10, after M9 steps 1–3 and 5–6 were merged:

- **UMLS RRF is the only source with its own code** (R9.1). No other input source gets custom Rust code, custom Python code, custom CLI flags or a custom config type.
- **Why:** code per source doesn't generalize. Each new vocabulary (GeoNames, SKOS/AGROVOC, LCSH, RxNorm, OBO, TSV; D7) would add a loader, flags, bindings and tests. The project can't be useful at scale that way.
- **Users keep control where they need it:** which fields are terms, which term is preferred, what the concept ID and categories are, and which rows are kept.

## What has to change before release

The GeoNames-specific code merged in M9:

| Where | What |
|---|---|
| `crates/core/src/geonames.rs`, exports in `lib.rs` | `load_geonames`, `load_geonames_files`, `GeoNamesOptions`, `check_feature_class` and four error types |
| `crates/core/tests/geonames.rs` | loader tests |
| `crates/cli/src/main.rs` | `build --geonames`, `--feature-classes`, `--countries`, `--min-population`, the `geonames` default source name |
| `crates/cli/src/config.rs` | `type = "geonames"` and its keys, its unit test, the module comment's example |
| `crates/cli/tests/geonames.rs` | CLI and config tests |

- Not yet built, and now not to be built in this form: M9 step 4 (`Vocabulary.from_geonames`, `build_geonames_index`).
- Keep `crates/core/tests/fixtures/synthetic/geonames.txt`. It is made-up data, useful as a test of whatever general path replaces the loader.
- The M9 tools (steps 7–12: `fetch.py`, `synthtext.py`, `bench.py`) are benchmark scripts outside the library. Whether they count as "code for a source" is question 1.

## Documents that would change (maintainer's call)

- **requirements.md:**
  - R9.2 says GeoNames is supported as a vocabulary. It could become "GeoNames can be indexed through the general input path, with no GeoNames-specific code."
  - The principle above needs a requirement of its own.
  - R11's GeoNames target may change to match.
- **decisions.md:** D7 lists the extra vocabularies; this needs a new decision (D14?) for the input design.
- **plan.md:** done 2026-12-10. M9 is paused, and M9a has a row listing directions A–C. Update both once M9a is decided.
- **tasks/M9-geonames.md:** steps 1–6 are superseded.

## What any design has to cover (from M9's experience)

GeoNames is a good test case, because its loader needed each of these:

1. **Concept ID** from one field, with a check (`geonameid` must be digits).
2. **Several term fields per row,** one preferred (`name`), others not (`asciiname`), and skipping duplicates and empty values.
3. **Categories from several fields,** including a derived one (class and code joined as `P.PPLC`), and leaving out empty fields.
4. **Row filters:** set membership (`P`, `P.PPLC`), exact match (country) and conditional numeric ones (population, class P only).
5. **Normalization options** (`lowercase`, `normalize_unicode`), as for RRF.
6. **Errors** that give file and line, never row text (R12.2). **Determinism** (R8.6).
7. **The same entry points** as RRF: Rust, Python, CLI `build`, and the config.

## Directions to weigh (not decided, not a plan)

- **A. One neutral input format.** For example, TSV or JSONL with `concept_id`, `term`, `preferred` and `categories`. Users convert their source to it with their own scripts, or with documented examples kept outside the library. Filters (items 1–4) become the user's job. The smallest library surface.
- **B. A mapping in the config.** Users describe columns and filters in TOML: which column is the ID, which are terms, how categories are built, and which rows to keep. More control, but it risks becoming a small query language.
- **C. A row-level API.** `ConceptStoreBuilder`, already neutral in the core, exposed to Python (and perhaps the CLI via A). Users load any source in a few lines of their own Python. Not available from the CLI alone.

These can combine, for example A for the CLI and config, and C for Python.

## Open questions for the maintainer

1. Does "no custom code" also cover the M9 benchmark scripts in `tools/geonames/`, or only the library, bindings and CLI?
2. Is UMLS RRF permanent as the one special case, or should it also go through the general path eventually (with RRF as a documented conversion)?
3. Should filtering be in scope at all, or always done by the user before building (direction A)?
4. Is converting GeoNames for the benchmark in a user-side script acceptable, given that the benchmark then measures the general path?
5. If the general path isn't ready before release, is GeoNames cut from the first release (R11 already allows this), with `geonames.rs` removed anyway?
6. Should anything from the merged M9 code be kept, such as the fixture or the tests rewritten against the general path?

## Next step

The maintainer answers the questions above and says which direction to explore. Then an agent writes a design proposal (`docs/notes/M9a-design-proposal.md`), as for M5, M6 and M9.
