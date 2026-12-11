# M9: GeoNames speed benchmark (smallest version)

**Status:** Done (2026-12-11); notes in [notes/M9-geonames.md](../notes/M9-geonames.md). Revised 2026-12-10 after M9a. The first version of this task also built a GeoNames loader, Python functions, CLI flags and a config type (its steps 1–6). M9a removed all of that: GeoNames is now read through a mapping like every other source. What remains is the benchmark, and it adds no library code.
**Assigned to:** whichever agent the maintainer chooses (local mode). It needs no UMLS, so it can run on any machine with the Rust toolchain, uv and network access for the fetch step.
**Runs alongside:** M7, which may run at the same time on the UMLS machine. See [Boundaries with M7](#boundaries-with-m7).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R5.4, R7.2, R7.3, R8.6, R9.8, R12
- [decisions.md](../decisions.md): D5, D7 (GeoNames ships in the first release and can't be cut), D13, D14
- [docs/examples/geonames/](../examples/geonames/README.md): the worked example. Its `geonames.toml` is the mapping this benchmark builds from.
- [notes/M9a-source-agnostic-input.md](../notes/M9a-source-agnostic-input.md): `build --mapping`, `Vocabulary.open`, `Extractor`
- [notes/M9-design-proposal.md](../notes/M9-design-proposal.md): the evidence, the first-look numbers (§7) and the maintainer's answers. Where it describes a GeoNames loader, M9a replaced it; this task file overrides it where they differ.
- [notes/M9-geonames.md](../notes/M9-geonames.md): the first, partial M9 notes, kept as history
- `tools/medmentions/` (the pattern for a fetch tool) and [tools/retrieval-eval/README.md](../../tools/retrieval-eval/README.md) (how measurements are reported, and `measure_command.py` for peak memory)
- The GeoNames `readme.txt` (column layout), fetched by step 2

## Goal

Measure building and matching GeoNames place names at several sizes (R5.4, R7.2, R7.3). Every index is built through a mapping with `build --mapping`, as a user following the worked example would, so the benchmark also checks that the example's mapping scales to the full table.

This is the **smallest version** from proposal §10: GeoNames' main tables (`cities15000.txt`, `cities500.txt`, `allCountries.txt`), with no alternate-names file.

## Decisions already made

From the maintainer's answers (2026-12-09, recorded in the proposal) and M9a (D14):

1. **Scope:** the main table only. The alternate-names file, flashgeotext (R5.5), the CI benchmark (R5.6) and metadata are follow-ups.
2. **No GeoNames code.** No loader, flags, config type or Python function for GeoNames (D14). Indexes are built with `build --mapping` from mapping files that differ from the example's `geonames.toml` only where step 1 says.
3. **Terms and categories** are the example mapping's: `name` (preferred) and `asciiname`; the feature class, the feature code with the prefix `code:`, and the country code. The `alternatenames` column is never used.
4. **Normalization:** lowercase and Unicode normalization off, as the example recommends for place names.
5. **No exclude option in the core.** The benchmark keeps its own exclude list (step 5).
6. **Test fixtures are synthetic.** No GeoNames data is committed (D5's practice). The existing fixture `crates/core/tests/fixtures/synthetic/geonames.txt` (IDs `9000001`–`9000014`) can be reused by the tool tests.
7. **Benchmark text:** three texts.
   - **GeoVirus:** real news text with many place names, downloaded by `fetch.py` from a pinned commit and checked against a pinned SHA-256 (step 2). It is never committed: the repository that publishes it is GPL-3.0, and this project is MIT.
   - **MedMentions:** real clinical text, which should match few places. Fetched with `tools/medmentions/fetch.py`; no UMLS needed.
   - **Synthetic text,** generated locally from a GeoNames file (step 3).

   No Wikipedia, and no other web text.

## Steps

All in `tools/geonames/`, Python standard library only. Only `fetch.py` touches the network (R12.1).

1. **Mappings** in `tools/geonames/mappings/`, one per benchmark vocabulary, each a copy of `docs/examples/geonames/geonames.toml` with only these changes:
   - `path` points into `../data/` (paths in a mapping are relative to the mapping file);
   - `cities15000.toml`, `cities500.toml` and `allCountries.toml` have no `keep_if`, so every row is kept;
   - `allCountries-PA.toml` keeps the example's `keep_if` (classes `P` and `A`).

   A test (see Tests) checks that each mapping equals the example's apart from those keys, so the two can't drift apart.
2. **`fetch.py`:**
   - Add `tools/geonames/.gitignore` with `data/`, as in `tools/medmentions`.
   - Downloads `cities15000.zip`, `cities500.zip`, `readme.txt` and `featureCodes_en.txt` from `https://download.geonames.org/export/dump/`, and `allCountries.zip` with `--all`.
   - Unpacks with `zipfile` into `tools/geonames/data/`.
   - GeoNames changes daily, so there are no pinned hashes. Instead it writes `data/manifest.json` with the download date, and the size and SHA-256 of each file. `--verify-only` checks the files against the manifest without the network.
   - **GeoVirus,** always downloaded, unlike `allCountries`:
     - URL: `https://raw.githubusercontent.com/milangritta/Pragmatic-Guide-to-Geoparsing-Evaluation/6947d464da1904e5ce68e90ea906997eb02ea73f/data/Corpora/GeoVirus.xml`, saved as `data/GeoVirus.xml`.
     - Pinned in the script: size 1,066,418 bytes, SHA-256 `2f8a928b9af4a44232493b37c5324bcb14a06873a4d97315cf3b2c7653ea06b1`.
     - Check the size and hash before saving the file under its final name; on a mismatch, delete the download and exit with an error. Never parse an unchecked file. `--verify-only` checks it against the pinned values.
     - Checked on 2026-12-09: 229 `<article>` elements; their `<text>` holds 385,316 characters, about 63,000 words.
3. **`synthtext.py`:** generates place-dense text offline, with no network access and no other input than a GeoNames main file.
   - **Inputs:** the GeoNames file, `--seed` (default 1), `--docs` (default 1,000) and `--words` per document (default 200). Writes one `.txt` per document into `data/synthetic/<file stem>-<seed>/`.
   - **Names:** the distinct `name` and `asciiname` values of the file, in file order.
   - **Filler:** a fixed list of about 200 common English words, written in the script itself. Copy no text from any outside source.
   - **Text:** sentences of 8–20 words, the first word capitalized, ending in a period. About one word in five starts a place name instead of a filler word: 70% exact, 30% with one character changed, inserted or deleted (so threshold 0.8 has something to find). This mirrors `tools/retrieval-eval`'s synthetic text.
   - **Determinism:** the same file, seed and sizes give byte-identical output on every Python version. Python only guarantees `Random.random()` across versions, so draw every choice from it (`int(rng.random() * n)`), never from `choice`, `randint` or `shuffle`.
   - Writes `data/synthetic/<...>/manifest.json` with the inputs, the GeoNames file's SHA-256 and the SHA-256 of each document. Commit nothing it generates.
4. **`bench.py`** (runs in the project's uv environment):
   - **Release builds:** the CLI from `cargo build --release -p speed-metal-oxide-cli`, and a Python extension built in release mode. Record how each was built and the commit.
   - **Builds:** builds each vocabulary from step 1 with `build --mapping <file> --source-name geonames`, reporting wall time, peak memory (with `measure_command.py`), file size, and term and concept counts.
   - **Count check:** for each build, count independently in Python the rows the mapping keeps (19 fields, `keep_if` passed, at least one nonempty term). Report it next to the concept count and explain any difference.
   - **Matching:** opens each index (trusted) and matches with a one-source `Extractor`. Texts: GeoVirus (each `<article>`'s `<text>` as one document, read with `xml.etree.ElementTree` after the hash check; ignore the annotations), the synthetic text from step 3 (generated from `cities500.txt` with the default settings, for every index, so all indexes see the same text), and the first 1,000 MedMentions documents (title and abstract, as `tools/medmentions/pubtator.py` builds them).
   - **Settings:** one thread, warm cache after one untimed pass, Jaccard, thresholds 1.0 and 0.8, other options default.
   - **Reports:** open time, documents/s, MB/s, p50 and p99 per document, groups, entries, the largest group, and match counts with and without the exclude list.
   - **Time limits:** every timing loop has a time limit and prints progress (M10a's lesson).
   - **Output:** aggregate numbers only, written to `tools/geonames/results/*.md`. No GeoNames, GeoVirus, MedMentions or generated text in results or logs. Record the machine (CPU, RAM, OS), the seed and the generated text's manifest hash with each result.
5. **`exclude.txt`:**
   - One name per line, compared exactly with a match's `term`.
   - Start with capitalized English function words that are also GeoNames names (the proposal found "The", "This", "Our", "Here", "All", "For", "Among", "Thus", "Both", "During").
   - Add other common words that top the MedMentions match counts (for example "Hospital", "Health", "Data").
   - Keep it under 200 entries. In the README, say how each group of entries was chosen, so the maintainer can review the list.
6. **README:** usage of all three scripts and the mappings, and the attribution: "Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0." State that the synthetic text contains GeoNames names, so it carries the same attribution, and is generated locally and never committed. Credit GeoVirus: its authors and the paper, as the source repository's README cites them; the repository and pinned commit; its GPL-3.0 licence; and that its article texts come from Wikinews. Say it is downloaded, never committed, and used only as text. Point to the worked example for how the mapping was written.

## Tests

`tools/geonames/tests/`, run with `uv run pytest tools/geonames`, offline and on synthetic data only. For each test, say in a comment which step or proposal section the expected result comes from.

- **Mappings:** each file in `mappings/` parses with `tomllib` and equals the example's `geonames.toml` apart from `path` and, where step 1 says, `keep_if`.
- **`fetch.py`:** manifest writing and checking; the pinned-hash check (a file with a wrong size or hash is rejected and deleted).
- **`synthtext.py`** on the synthetic GeoNames fixture: the same seed gives identical bytes, another seed gives different text, and the share of place names is near one in five.
- **`bench.py`:** the exclude filter on hand-built results, and the count check on the synthetic fixture, with and without `keep_if`, against counts worked out by hand in the test. The comparison with the CLI's concept counts happens in the real runs (step 4), not in the tests.

No Rust or library tests change. The nine AGENTS.md commands must still pass.

## Measurements

Reported in the notes and in `tools/geonames/results/`, naming the machine they ran on:
- **R7.2 builds:** `cities15000`, `cities500` and `allCountries` with no `keep_if`, and `allCountries` with classes `P` and `A`.
- **R5.4 and R7.3 matching:** the same indexes on all three texts, as in step 4.
- **Comparisons:** with the proposal's first-look numbers (§7) and with M8's synthetic numbers. Explain large differences. If this machine isn't the one M8 and the proposal used, compare ratios rather than absolute times, and say so.

## Allowed dependencies

None new. Tools: the Python standard library only.

## Boundaries with M7

M7 may run at the same time on another machine. To keep the two branches from colliding:
- M9 creates `tools/geonames/` and writes only there, plus its notes file.
- M9 runs `tools/medmentions/fetch.py` for the MedMentions text but doesn't change anything in `tools/medmentions/`, `tools/compare/` or `tools/retrieval-eval/`. If a change seems needed there, write the question.
- M9 doesn't touch `tools/accuracy/` or `.github/workflows/`. M7 doesn't touch `tools/geonames/` or `docs/examples/`.
- Neither edits `docs/plan.md`; the maintainer updates it after merging.

## Out of scope

- Any change to `crates/`, `python/`, `tests/python/` or `docs/examples/`. If the example's mapping turns out wrong for the full table, write it in the notes; don't fix it here.
- Any GeoNames-specific code, flag, config type or Python function (D14).
- The alternate-names file (`alternateNamesV2`), the `alternatenames` column, language filters and historic or colloquial names.
- An exclude option in the core.
- flashgeotext (R5.5), the CI benchmark (R5.6) and any GeoNames data snapshot or release asset.
- A metadata field (coordinates, population) or any index format change.
- Matching or retrieval changes (D13).
- The admin hierarchy and admin names (`admin1Codes`, `admin2Codes`).
- spaCy (M6), SKOS, and QuickUMLS on GeoNames (backlog).
- Wikipedia, and any web text other than GeoVirus.
- Using GeoVirus's annotations (offsets, coordinates, Wikipedia links) to score accuracy. That is a possible follow-up.
- The other corpora in the GeoVirus repository.
- Committing any GeoNames, GeoVirus or generated text.
- Changes to CI, `pyproject.toml`, the workspace `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `docs/plan.md` or `AGENTS.md`.
- Any git commit, push or branch.

## Done when

- `uv run pytest tools/geonames` passes, and the nine AGENTS.md commands still pass.
- Every vocabulary in Measurements is built with `build --mapping`, and its concept count agrees with the count check or the difference is explained.
- The measurements are written up.

## Notes file

Update `docs/notes/M9-geonames.md`:
- Change the status line to done (or say which step stopped and why).
- Move the existing Summary, Public API, Tests and Deviations sections under one heading, **History: the removed loader (replaced by M9a)**, unchanged.
- Add these sections above it:
  - **Summary**
  - **Setup:** machine, commit, how the CLI and extension were built, GeoNames download date
  - **Tools:** what each script does, with one usage line each
  - **Tests:** what was checked, how many cases
  - **Measurements**
  - **Deviations:** check `git diff` against this file
  - **Dependencies**
  - **Questions**
  - **Suggested next steps:** including what the alternate-names follow-up needs, and anything the benchmark found wrong or missing in the worked example

Then stop. Don't start the follow-ups or M10.
