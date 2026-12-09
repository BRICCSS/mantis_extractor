# M9 design brief: GeoNames vocabulary and speed benchmark

**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R3.1, R5.4, R5.5, R5.6, R7.2, R9, R10, R11 (GeoNames is a first-release target that may be cut), R12
- [decisions.md](../decisions.md): D1 (several sources), D4 (index file), D5 (licensing, for comparison), D7 (GeoNames and flashgeotext), D9 (categories; "add a metadata field when a vocabulary needs it, for example GeoNames coordinates"), D12, D13
- [notes/M4-index-format.md](../notes/M4-index-format.md): `build_index`, the stored source name, `Vocabulary::open`
- [notes/M5-several-sources.md](../notes/M5-several-sources.md): `Vocabulary`, `Source`, `Extractor`, and the CLI's TOML config with `type = "rrf"` and `type = "index"`
- [notes/M8-retrieval-and-performance.md](../notes/M8-retrieval-and-performance.md): build time and memory at 1M and 10M synthetic terms, and how `tools/retrieval-eval` measures speed
- The core's `store.rs` (`ConceptStoreBuilder`: `add_term(term, concept_id, preferred)`, `add_category(concept_id, category)`), `rrf.rs` (the one loader today) and `normalize.rs` (`BuildOptions`)
- `tools/medmentions/` as the pattern for a separate download step
- The GeoNames documentation of its dump files (`readme.txt` in the GeoNames export folder) and flashgeotext's documentation, as primary sources

## What this is

A **written design proposal only**. No code, no task file for M9 itself. The maintainer chooses from the proposal, and then an M9 task file is written. The proposal compares options and recommends one where the evidence allows, but every decision stays with the maintainer. This follows the M5 and M6 briefs.

M9 may be cut from the first release (R11, D7). The proposal should therefore also say what the smallest useful version is, and what it would cost to defer the rest.

## Decided background

- **R3.1, R9.2, D7:** GeoNames (tab-separated text, CC BY 4.0) is the first non-clinical, non-RRF vocabulary. It also serves as a speed benchmark (R5.4). flashgeotext (exact Aho-Corasick matching over GeoNames names) is a lower-priority comparison (R5.5).
- **Loaders end in a `ConceptStore`** (M5 notes). A new vocabulary needs a loader, not a new `Vocabulary` type. Everything after the store (index file, `Matcher`, `Extractor`, reload) already works for any vocabulary.
- **D9:** each concept has a list of category strings filled by its loader. There is no vocabulary-specific metadata field yet; D9 says to add one when a vocabulary needs it, and names GeoNames coordinates as the example.
- **D13:** CPMerge is the only retriever. Matching behavior does not change in M9.
- **R12.1:** no network access from library or CLI code. Downloading GeoNames is a separate step, like `tools/medmentions/fetch.py`.
- **Scale:** M8 built a 10M-term synthetic index in under 2.5 minutes with 9.6 GB peak memory. Full GeoNames with alternate names is larger than that.

## Questions the proposal must answer

1. **Which GeoNames files and fields.** The main table (`allCountries.txt`) against the prebuilt subsets (for example `cities500`, `cities1000`, `cities15000`), and the separate alternate-names file. Which columns become terms (`name`, `asciiname`, `alternatenames`, or the alternate-names file with its language codes and flags), and which become the concept ID (`geonameid`), the preferred flag and categories. Give real counts of rows and distinct names for each option, and say what full GeoNames would mean for build time, memory and index size, using M8's numbers.
2. **Mapping to the concept store.**
   - Preferred term: `name`, or an alternate name flagged preferred, and per language or not.
   - Categories: feature class (`P`, `A`, ...), feature code (`PPL`, `ADM1`, ...), country code, or a combination, and how they are written so `accepted_categories` filters work well (for example `P` against `P.PPL`).
   - Which alternate names to keep or drop: historic, colloquial, short names, link and postal entries, language codes.
   - Normalization defaults (lowercase, Unicode folding) for place names with diacritics and several scripts.
3. **Filters at build time.** What a user can restrict: countries, feature classes or codes, minimum population, languages. Which belong in the loader and which are left to `accepted_categories` at match time.
4. **Metadata such as coordinates (D9).** Whether M9 needs a metadata field (coordinates, population, country, admin codes), or whether categories are enough for the first release. If a field is needed: where it is stored, how it reaches results, and what it costs in the index format. Any index format change is a large decision (D4); say so plainly if one is needed and offer an option without it.
5. **Interfaces.** Sketch the Rust loader function, the Python constructor (for example `Vocabulary.from_geonames(...)`), the CLI (`build` from GeoNames files, and `type = "geonames"` in the TOML config), and the default source name. Keep names consistent with `load_rrf_files` and `Vocabulary.from_rrf`.
6. **Getting the data.** A fetch tool like `tools/medmentions`: which files, how they are checked (size, checksum), where they are stored, and attribution (CC BY 4.0). Whether a small extract may be committed as a test fixture under CC BY, or whether tests use synthetic GeoNames-format files only, as with UMLS (D5). Recommend one.
7. **The speed benchmark (R5.4).** What text to match: place names are rare in MedMentions, so suggest a text source that has many places and a license that allows use. Vocabulary sizes, thresholds and measures; what "fast" means without QuickUMLS (R5.1 can't apply directly). Whether the benchmark extends `tools/retrieval-eval` or is a new tool. How it can run in GitHub Actions later (R5.6): runner time, download size, caching.
8. **flashgeotext comparison (R5.5).** flashgeotext matches exactly, so the fair comparison is threshold 1.0. Say what else differs (tokenization, case handling, overlaps, which names it loads) and how to compare speed and output on the same names and text. Note its license and how it would be installed (a tool environment, not a project dependency).
9. **Several sources.** GeoNames next to UMLS in one `Extractor` (D1): suggested per-source settings, and how overlaps between place names and clinical terms should be resolved by default (for example "Paris" or a disease named after a place).

## Constraints

- No code changes, and no changes to `pyproject.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- No GeoNames data committed while writing the proposal. Counts and examples in the proposal come from the agent's local download and are aggregate only.
- Results stay deterministic (R8.6). No input text in errors or logs (R12.2). No network access from library or CLI code (R12.1).
- Keep it short: a document the maintainer can read in about 15 minutes, with examples (a few GeoNames rows and the terms, concept IDs and categories they become; a Python snippet; a TOML config block) rather than long prose.

## Deliverable

`docs/notes/M9-design-proposal.md` with:
- **Summary**: the recommended shape in a few lines, and the smallest version worth shipping in the first release;
- one section per question above, with options and a recommendation;
- **Open questions for the maintainer**: numbered, each answerable with a short reply;
- **What M9's task file should contain**: steps, tests, measurements, allowed dependencies and out-of-scope items.

Then stop.
