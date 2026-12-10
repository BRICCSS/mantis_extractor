# M9: GeoNames loader and speed benchmark (smallest version)

**Status:** Paused 2026-12-10 after steps 1–3 and 5–6. Superseded by [M9a](M9a-source-agnostic-input-brief.md): don't build step 4 in its GeoNames-specific form, and don't start steps 7–12 until M9a is decided.
**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R3.1, R5.4, R7.2, R7.3, R8.4, R8.6, R9.2, R10, R11, R12
- [decisions.md](../decisions.md): D1, D4, D5, D7, D9, D13
- [notes/M9-design-proposal.md](../notes/M9-design-proposal.md): the evidence and the maintainer's answers. This task file overrides it where they differ.
- [notes/M4-index-format.md](../notes/M4-index-format.md) and [notes/M5-several-sources.md](../notes/M5-several-sources.md): `build_index`, `Vocabulary`, source names and the CLI's TOML config
- The core's `rrf.rs` (the pattern for the loader and its errors), `store.rs` and `normalize.rs`; `crates/cli/src/main.rs` and `config.rs`; `crates/python/src/lib.rs`, `_core.pyi` and `__init__.py`
- `tools/medmentions/` (the pattern for a fetch tool) and `tools/retrieval-eval/README.md` (how measurements are reported)
- The GeoNames `readme.txt` (column layout), fetched by step 8

## Goal

Load GeoNames' main table as a vocabulary, from Rust, Python, the CLI and the TOML config, and measure its speed (R5.4). It is the first non-RRF vocabulary (R9.2). The loader ends in a `ConceptStore`, so the index file, `Vocabulary`, `Extractor` and reload work unchanged.

This is the **smallest version** from proposal §10: one GeoNames file (`cities15000.txt`, `cities500.txt` or `allCountries.txt`), with no alternate-names file.

## Decisions already made

Maintainer answers (2026-12-09), recorded in the proposal:

1. **Scope:** the main table only. The alternate-names file, flashgeotext (R5.5), the CI benchmark (R5.6) and metadata are follow-ups.
2. **Concept ID:** `geonameid`, as written in the file. It must be a nonempty run of ASCII digits; anything else is an error.
3. **Terms:** `name` (preferred) and `asciiname` (not preferred). Add `name` first, because the store keeps the first preferred flag for each (term, concept). Never use the `alternatenames` column.
4. **Categories, in GeoNames' own notation:** the feature class (`P`), the class and code joined by a dot (`P.PPLC`), and the bare country code (`FR`). If a field is empty, leave its category out: a row with no class gets only its country, and a row with no country gets no country category.
5. **Normalization defaults:** `lowercase = false`, `normalize_unicode = false`. Both can be turned on, as for RRF.
6. **Filters, all applied by the loader:**
   - `feature_classes`: entries are classes (`P`) or class and code (`P.PPLC`). A row is kept if either its class or its class and code is listed. An entry that is neither one uppercase ASCII letter nor a letter, a dot and a nonempty code of uppercase ASCII letters and digits is an error, raised before the file is read.
   - `countries`: ISO codes compared exactly with the country column. Rows with an empty country are dropped when this filter is set.
   - `min_population`: applies to class P only. A P row whose population is below it, or empty, is dropped. Other classes are not affected.
7. **Default source name `geonames`** for `build --geonames`, `build_geonames_index` and config `type = "geonames"`. A `Vocabulary.from_geonames` in memory has no stored name, like `from_rrf`.
8. **CLI shape:** `build --geonames PATH`, not a new subcommand.
9. **No exclude option in the loader or the core.** The benchmark keeps its own exclude list (step 10).
10. **Test fixtures are synthetic**, with numeric IDs `9000001`–`9999999` and made-up names. No GeoNames data is committed (D5's practice).
11. **Benchmark text:** three texts.
    - **GeoVirus:** real news text with many place names, downloaded by `fetch.py` from a pinned commit and checked against a pinned SHA-256 (step 8). It is never committed: the repository that publishes it is GPL-3.0, and this project is MIT.
    - **MedMentions:** real clinical text.
    - **Synthetic text,** generated locally from the GeoNames file (step 9).

    No Wikipedia, and no other web text.

## Steps

**Core**
1. New `crates/core/src/geonames.rs`, exported from `lib.rs`:
   ```rust
   pub struct GeoNamesOptions {
       pub feature_classes: Option<BTreeSet<String>>,
       pub countries: Option<BTreeSet<String>>,
       pub min_population: u64,
   }
   pub fn load_geonames(main: impl BufRead, options: BuildOptions, filter: &GeoNamesOptions)
       -> Result<ConceptStore, GeoNamesError>;
   pub fn load_geonames_files(main: &Path, options: BuildOptions, filter: &GeoNamesOptions)
       -> Result<ConceptStore, GeoNamesFileError>;
   ```
   `GeoNamesOptions` implements `Default` (no filters). A check function for `feature_classes` entries is public, so the CLI and Python can call it before reading.
2. **Rows:**
   - Split on tabs. Exactly 19 columns; a trailing `\r` is removed first.
   - Columns used, counting from 0: 0 `geonameid`, 1 `name`, 2 `asciiname`, 6 class, 7 code, 8 country, 14 population.
   - A wrong column count, a non-numeric `geonameid`, a population that isn't a nonnegative integer, or bytes that aren't UTF-8 are errors.
   - Errors give the file and the one-based line only, never row text (R12.2). Use the same shape as `RrfError` and `RrfFileError`.
3. **Terms:**
   - Skip a name whose normalized form (`BuildOptions::index_term`) is empty. A place with no remaining term is omitted.
   - Skip an `asciiname` equal to `name`; the store would merge it anyway.
   - `BuildOptions::language` is not used by this loader. Python and the CLI pass `""`. If the index header can't store an empty language, stop and ask in the notes.

**Python**
4. Add these, each releasing the GIL and raising errors as the RRF functions do (`OSError` for files, `ValueError` for bad rows, bad filter entries and bad names):
   - `Vocabulary.from_geonames(path, *, feature_classes=None, countries=None, min_population=0, lowercase=False, normalize_unicode=False)`;
   - `build_geonames_index(path, output, *, feature_classes=None, countries=None, min_population=0, lowercase=False, normalize_unicode=False, source_name="geonames")`. It checks `source_name` and the filter entries before reading the file, as `build_index` does.

   Export `build_geonames_index` from `speed_metal_oxide/__init__.py`. Write the stubs and docstrings in `_core.pyi`; stubtest must pass.

**CLI**
5. `build`:
   - Exactly one input: `--mrconso` with `--mrsty`, or `--geonames PATH`.
   - New flags `--feature-classes P,A`, `--countries FR,US` and `--min-population N` require `--geonames`.
   - `--language` conflicts with `--geonames`.
   - With `--geonames`, `--source-name` defaults to `geonames`.
   - The RRF build's behavior and output are unchanged; the existing tests must pass as they are.
6. Config `type = "geonames"` in `config.rs`:
   - Keys: `path` (required), `feature_classes`, `countries`, `min_population`, `lowercase`, `normalize_unicode`, plus every per-source matching key.
   - `name` defaults to `geonames`.
   - RRF and index keys are errors with this type, and RRF and index sources reject the GeoNames keys.
   - Relative paths resolve against the config file's folder.
   - Sources that name the same file with the same settings share one loaded vocabulary, as RRF sources do.
   - Update the module comment's example.

**Tools** (`tools/geonames/`, Python standard library only; only `fetch.py` touches the network, R12.1)
7. Add `tools/geonames/.gitignore` with `data/`, as in `tools/medmentions`.
8. **`fetch.py`:**
   - Downloads `cities15000.zip`, `cities500.zip`, `readme.txt` and `featureCodes_en.txt` from `https://download.geonames.org/export/dump/`, and `allCountries.zip` with `--all`.
   - Unpacks with `zipfile` into `tools/geonames/data/`.
   - GeoNames changes daily, so there are no pinned hashes. Instead it writes `data/manifest.json` with the download date, and the size and SHA-256 of each file. `--verify-only` checks the files against the manifest without the network.
   - **GeoVirus,** always downloaded, unlike `allCountries`:
     - URL: `https://raw.githubusercontent.com/milangritta/Pragmatic-Guide-to-Geoparsing-Evaluation/6947d464da1904e5ce68e90ea906997eb02ea73f/data/Corpora/GeoVirus.xml`, saved as `data/GeoVirus.xml`.
     - Pinned in the script: size 1,066,418 bytes, SHA-256 `2f8a928b9af4a44232493b37c5324bcb14a06873a4d97315cf3b2c7653ea06b1`.
     - Check the size and hash before saving the file under its final name; on a mismatch, delete the download and exit with an error. Never parse an unchecked file. `--verify-only` checks it against the pinned values.
     - Checked on 2026-12-09: 229 `<article>` elements; their `<text>` holds 385,316 characters, about 63,000 words.
9. **`synthtext.py`:** generates place-dense text offline, with no network access and no other input than a GeoNames main file.
   - **Inputs:** the GeoNames file, `--seed` (default 1), `--docs` (default 1,000) and `--words` per document (default 200). Writes one `.txt` per document into `data/synthetic/<file stem>-<seed>/`.
   - **Names:** the distinct `name` and `asciiname` values of the file, in file order.
   - **Filler:** a fixed list of about 200 common English words, written in the script itself. Copy no text from any outside source.
   - **Text:** sentences of 8–20 words, the first word capitalized, ending in a period. About one word in five starts a place name instead of a filler word: 70% exact, 30% with one character changed, inserted or deleted (so threshold 0.8 has something to find). This mirrors `tools/retrieval-eval`'s synthetic text.
   - **Determinism:** the same file, seed and sizes give byte-identical output on every Python version. Python only guarantees `Random.random()` across versions, so draw every choice from it (`int(rng.random() * n)`), never from `choice`, `randint` or `shuffle`.
   - Writes `data/synthetic/<...>/manifest.json` with the inputs, the GeoNames file's SHA-256 and the SHA-256 of each document. Commit nothing it generates.
10. **`bench.py`** (runs in the project's uv environment):
    - **Builds:** builds each benchmark vocabulary through the CLI (`build --geonames`, release build), reporting wall time, peak memory (as `tools/retrieval-eval` measures it), file size, and term and concept counts.
    - **Matching:** opens each index (trusted) and matches with a one-source `Extractor`. Texts: GeoVirus (each `<article>`'s `<text>` as one document, read with `xml.etree.ElementTree` after the hash check; ignore the annotations), the synthetic text from step 9 (generated from `cities500.txt` with the default settings, for every index, so all indexes see the same text), and the first 1,000 MedMentions documents (title and abstract, as `tools/retrieval-eval` builds them).
    - **Settings:** one thread, warm cache after one untimed pass, Jaccard, thresholds 1.0 and 0.8, other options default.
    - **Reports:** open time, documents/s, MB/s, p50 and p99 per document, groups, entries, the largest group, and match counts with and without the exclude list.
    - **Output:** aggregate numbers only, written to `tools/geonames/results/*.md`. No GeoNames, GeoVirus, MedMentions or generated text in results or logs. Record the seed and the generated text's manifest hash with each result.
11. **`exclude.txt`:**
    - One name per line, compared exactly with a match's `term`.
    - Start with capitalized English function words that are also GeoNames names (the proposal found "The", "This", "Our", "Here", "All", "For", "Among", "Thus", "Both", "During").
    - Add other common words that top the MedMentions match counts (for example "Hospital", "Health", "Data").
    - Keep it under 200 entries. In the README, say how each group of entries was chosen, so the maintainer can review the list.
12. **README:** usage of all three scripts, and the attribution: "Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0." State that the synthetic text contains GeoNames names, so it carries the same attribution, and is generated locally and never committed. Credit GeoVirus: its authors and the paper, as the source repository's README cites them; the repository and pinned commit; its GPL-3.0 licence; and that its article texts come from Wikinews. Say it is downloaded, never committed, and used only as text.

## Tests

Every behavior gets a test. For each one, say in a comment which section of the proposal or reference the expected result comes from.

- **Loader** (`geonames.rs` unit tests and `crates/core/tests/`), on synthetic rows:
  - terms, the preferred flag only on `name`, `asciiname` equal to `name`, and empty `asciiname`;
  - a name that normalizes to nothing with `normalize_unicode` on;
  - each category, rows with no class or no country;
  - each filter alone and combined, including `min_population` leaving class A alone and dropping a P row with empty population;
  - invalid filter entries;
  - a 20-column row, a non-numeric ID, a bad population, invalid UTF-8 and a CRLF line. Errors give the file and line and contain no word from the fixture (reuse M4's recognizable-words approach).
- **Determinism (R8.6):** two builds give byte-identical files, and so do the same rows in another order.
- **Round trip:** the same fixture in memory and from a built index gives identical matches.
- **Python** (`tests/python/test_geonames.py`): `from_geonames` against `build_geonames_index` plus `Vocabulary.open`; categories in results; the default source name; error types; filters.
- **CLI:**
  - `build --geonames` then `match --index` equals config `type = "geonames"`, and equals Python `Vocabulary.from_geonames` on the same fixture;
  - the flag conflicts and requirements;
  - bad config keys for each type;
  - RRF builds unchanged.
- **Real data** (`#[ignore]`): with `SMO_GEONAMES_DIR` set, `cities15000.txt` loads without error, and its concept count equals the number of rows with a usable name.
- **Tools,** tested offline: `fetch.py`'s manifest writing and checking, and the pinned-hash check (a file with a wrong size or hash is rejected and deleted); `synthtext.py` on a synthetic GeoNames fixture (the same seed gives identical bytes, another seed gives different text, the share of place names is near one in five); `bench.py`'s exclude filter on hand-built results.

## Measurements

On the maintainer's machine, reported in the notes and in `tools/geonames/results/`:
- **R7.2 builds:** `cities15000`, `cities500` and `allCountries`, each with no filters. Also `allCountries` with `feature_classes = ["P", "A"]`.
- **R5.4 and R7.3 matching:** the same indexes on both texts, as in step 10. Compare with the proposal's first-look numbers (§7) and with M8's synthetic numbers, and explain large differences.

## Allowed dependencies

None new in the core, the bindings or the CLI. Tools: the Python standard library only.

## Out of scope

- The alternate-names file (`alternateNamesV2`), the `alternatenames` column, language filters and historic or colloquial names.
- An exclude option in the loader or the core.
- flashgeotext (R5.5), the CI benchmark (R5.6) and any GeoNames data snapshot or release asset.
- A metadata field (coordinates, population) or any index format change.
- `Matcher.from_geonames`, `match --geonames` and changes to `tools/retrieval-eval`.
- Matching or retrieval changes (D13), and changes to `ConceptStoreBuilder`.
- Reading zip files in the library.
- The admin hierarchy and admin names (`admin1Codes`, `admin2Codes`).
- spaCy (M6), SKOS, and QuickUMLS on GeoNames (backlog).
- Wikipedia, and any web text other than GeoVirus.
- Using GeoVirus's annotations (offsets, coordinates, Wikipedia links) to score accuracy. That is a possible follow-up.
- The other corpora in the GeoVirus repository.
- Committing any GeoNames, GeoVirus or generated text.
- Changes to CI, `pyproject.toml`, the workspace `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- Any git commit, push or branch.

## Done when

- All nine commands in AGENTS.md pass from the repo root (run `uv sync` after Rust changes).
- An index built with `build --geonames` from `cities500.txt` and opened from Python gives the same matches as config `type = "geonames"` and as `Vocabulary.from_geonames`.
- The measurements above are written up.

## Notes file

Write `docs/notes/M9-geonames.md` with these sections:
- **Summary**
- **Public API:** Rust, Python, CLI and config, with a short example of each
- **Tests:** what was compared, how many cases
- **Measurements**
- **Deviations:** check `git diff` against this file
- **Dependencies**
- **Questions**
- **Suggested next steps:** including what the alternate-names follow-up needs

Then stop. Don't start the follow-ups or M10.
