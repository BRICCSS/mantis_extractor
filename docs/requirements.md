# Requirements

Requirements for **Mantis Extractor**. Items marked **Agreed** were confirmed by the maintainer in December 2026. Items still being decided are under **Open** at the end or in [decisions.md](decisions.md). Ideas parked for later are under **Backlog**.

These are the source of truth for every contributor, human or agent. Agents must not change this file unless the maintainer asks them to.

---

## R0. Project basics

- **R0.1** Name: **Mantis Extractor**, after the mantis shrimp, which extracts its prey with a lightning-fast, powerful punch. Avoid acronyms for it. *(Agreed 2026-12-21)*
- **R0.2** Repo: a private repo under the BRICCSS GitHub organization, `BRICCSS/mantis_extractor`. *(Agreed; revised 2026-12-21)*
- **R0.3** License: MIT. *(Agreed)*
- **R0.4** The README openly says the project is written with help from coding agents. *(Agreed)*
- **R0.5** Maintainer TODOs: register the name on PyPI and crates.io; start a docs site. A migration guide for medspaCy's QuickUMLS component in spaCy pipelines is drafted by an agent in M6.5, then reviewed by the maintainer and revised together until it's ready. *(Agreed)*
- **R0.6** The first commit is a short README crediting QuickUMLS, SimString, and the maintainer's experience at the University of Utah and the U.S. Department of Veterans Affairs. *(Agreed)*

## R1. Installation and packaging

- **R1.1** `pip install` works with no C/C++ toolchain, SWIG, libiconv or conda workarounds. *(Agreed)*
- **R1.2** Pre-compiled wheels are a release requirement for Linux x86_64, Linux aarch64, macOS arm64 and Windows x64. No other platforms for now. The sdist is a fallback that needs a Rust toolchain, not a normal install path. *(Agreed)*
- **R1.3** Build abi3 wheels, so each OS and chip needs one wheel rather than one per Python version. *(Agreed)*
- **R1.4** One package to build and publish, with no chain of forks for native dependencies. *(Agreed)*
- **R1.5** Prefer pure-Rust dependencies. Where a crate pulls in C or C++ by default (for example `onig` or `esaxx` in the `tokenizers` crate), turn those features off if a pure-Rust option exists. *(Agreed; see D2)*
- **R1.6** The Python package ships type stubs (`.pyi`) and a `py.typed` marker for the compiled extension, and CI checks the stubs against the real module. *(Agreed; see D10)*
- **R1.7** Releases follow supply-chain good practice: PyPI trusted publishing, build attestations, dependency auditing for Rust and Python, and possibly a software bill of materials. *(Agreed; see D11)*
- **R1.8** Lowest supported Python version: 3.11 (abi3 wheels target 3.11 and up). *(Agreed)*

## R2. Architecture

- **R2.1** Rust core with a thin Python layer, built with maturin + PyO3. *(Agreed)*
- **R2.2** The core crate has no Python bindings. A separate bindings crate wraps it, so the core can be used from Rust and from other languages later. *(Agreed)*
- **R2.3** The fuzzy string index and the concept/metadata store are one system, not two. *(Agreed)*
- **R2.4** Several processes can open the same index at the same time (no LevelDB-style file locking). *(Agreed)*
- **R2.5** Unicode is handled the same way on every platform and in every part of the system. *(Agreed)*
- **R2.6** Index files work across platforms: an index built on one OS can be used on another. *(Agreed)*
- **R2.7** The GIL is released during matching so spaCy/medspaCy pipelines and other Python callers can run in parallel. *(Agreed)*
- **R2.8** Repo layout: one Cargo workspace with separate crates for the core, the Python bindings and the CLI, plus a Python package folder. *(Agreed)*
- **R2.9** Indexes are rebuilt from scratch when the vocabulary changes. No incremental add or remove. *(Agreed)*
- **R2.10** Each index records an index format version, a whole number separate from the library's version, and the library version that built it, as information. A library opens the formats in its readable range, and only those. The format version goes up when a change would make an existing index fail to open or give different results. *(Agreed 2026-12-22; see D4 and [M13](tasks/M13-index-version.md))*
- **R2.11** A rebuild writes a new index file and then swaps it in, rather than overwriting the old file. The swap uses Rust's rename, which on NTFS can replace an index that another process has open (D4). Processes that already have it open keep using the old version until they reload. If the swap fails because the file is in use or can't be replaced, the build reports a clear error that names the file and the likely cause, not a raw OS error. *(Agreed; see D4)*
- **R2.12** No server mode. *(Agreed)*
- **R2.13** Before the first release, the README must contain or link to an architecture diagram of the Rust implementation that ships. A reader must be able to trace both how vocabulary records become a searchable index and how input text or supplied tokens become match groups. Show where the CLI and PyO3 bindings enter the core, which components handle normalization, span generation, candidate retrieval, scoring and overlap resolution, and what data passes between them. Use Rust module or type names so readers can find each component in the source. *(Agreed 2026-12-11)*

## R3. Scope and API

- **R3.1** Works with any vocabulary. A concept store entry is (term string, concept ID, optional metadata such as a semantic type). UMLS (MRCONSO/MRSTY) is one loader among others. *(Agreed)*
- **R3.2** The core matcher does not depend on spaCy. spaCy/medspaCy support is a layer on top. *(Agreed)*
- **R3.3** Several vocabularies at once: one extractor holding several sources. Each source has its own matching settings, its own index on disk and namespaced concept IDs. *(Agreed; see D1)*
- **R3.4** Compatibility with medspaCy's QuickUMLS component where practical, so existing pipelines can switch with few changes. The similarity score stays (`ent._.similarity`). How semantic types map to a field that works for any vocabulary is open. *(Agreed; see D9)*
- **R3.5** Language: the first release supports English only. The design must not rule out other languages, which may work untested. *(Agreed)*
- **R3.6** The main product is the Python and spaCy integration, using whatever tokenization the user's spaCy pipeline provides. The Rust CLI and built-in tokenizer are a proof of concept and a diagnostic tool, and decisions that only affect them are lower priority. *(Agreed)*

## R4. Command-line interface

- **R4.1** A CLI runs extraction given a concept store and a directory of unstructured text files, without spaCy or any other NLP framework. *(Agreed)*
- **R4.2** The CLI is the second way into the core besides spaCy, so the matcher stays usable outside spaCy. *(Agreed)*
- **R4.3** The CLI is written in Rust, as its own crate. This may change. *(Agreed for now)*

## R5. Performance and benchmarks

- **R5.1** Faster than QuickUMLS on the same vocabulary and text. *(Agreed; targets open)*
- **R5.2** Benchmark Faerie-style extraction against window enumeration + CPMerge before choosing a final matching algorithm. *(Agreed)*
- **R5.3** The first release ships benchmarks against QuickUMLS on MedMentions, covering both speed and accuracy. *(Agreed; see D6)*
- **R5.4** A GeoNames speed benchmark, even though QuickUMLS can't be compared directly. *(Agreed; see D7)*
- **R5.5** flashgeotext as a comparison in the GeoNames benchmark. Lower priority than R5.4. *(Agreed, lower priority)*
- **R5.6** Benchmarks run automatically in GitHub Actions. Within each run, every tool being compared runs on the same runner. *(Agreed; deferred until after the first release, 2026-12-11. Until then the benchmarks run locally. See D15)*

## R6. Development workflow and CI/CD

- **R6.1** CI runs on every push and pull request: unit tests, pyright type checking, and ruff formatting and linting. *(Agreed)*
- **R6.2** CI/CD builds and publishes the release wheels in R1.2 (for example with `maturin-action`). *(Agreed; not set up yet)*
- **R6.3** CI also checks the Rust code: `cargo test`, clippy and rustfmt. *(Agreed)*
- **R6.4** Specs and plans are written before code. Interface definitions and golden tests come before matching code where possible. *(Agreed)*
- **R6.5** The repo works with several coding agents: Claude, OpenAI Codex and GitHub Copilot. Agent instructions live in one shared file, [AGENTS.md](../AGENTS.md), with short agent-specific files pointing to it. *(Agreed)*
- **R6.6** **Git rule for agents** *(Agreed)*:
  - No coding agent ever commits or pushes. The maintainer reviews and makes every commit and push.
  - No commit or push may show agent authorship: no agent author or committer, and no `Co-Authored-By` or "Generated with" lines.
  - Agents may read git state, stage files and stash changes when needed.
  - Agents don't create branches or pull requests.
  - Agents are used only in local mode (editor or terminal on the maintainer's machine), not cloud modes that commit and push on their own.
  - Enforced by instructions only.
- **R6.7** Requirements and decisions live in this `docs/` folder so every agent can read them. *(Agreed)*

## R7. Long-running tests

Separate from the unit tests; run on a schedule or by hand rather than on every push. *(Agreed that these are needed; details open)*

- **R7.1** Parallel execution: many threads and processes matching against the same index at once, checking correctness and throughput.
- **R7.2** Building large knowledge bases (full UMLS, full GeoNames): time, peak memory and index size.
- **R7.3** Using large knowledge bases: load time, memory use and matching speed over a realistic text corpus.

## R8. Matching behavior

- **R8.1** Tokenization: when spaCy is in use, its tokens and offsets are used. Without spaCy, a built-in Rust tokenizer that reports offsets is used. *(Agreed; built-in tokenizer chosen in D2)*
- **R8.2** Part-of-speech and stopword heuristics are optional. When spaCy is in use, spaCy's part-of-speech tags and stopwords can feed them. *(Agreed; no stopword list ships with the project: stopwords come from spaCy or the user, decided 2026-12-09)*
- **R8.3** Offsets point into the original text. *(Agreed; unit open, see D2)*
- **R8.4** Text normalization (lowercasing, Unicode normalization, accent folding) is applied the same way at index time and query time, and the settings are stored in the index. *(Agreed)*
- **R8.5** Feature parity with QuickUMLS and SimString's normalization options, without libiconv. *(Agreed)*
- **R8.6** Results are deterministic: ties are broken the same way every time, on every platform and at every thread count. *(Agreed)*
- **R8.7** Features and similarity measures beyond QuickUMLS's: open. *(See D3)*
- **R8.8** Parity with QuickUMLS's matching options: `threshold`, `similarity_name` (Jaccard, cosine, dice, overlap), `window`, `overlapping_criteria` (score or length), `min_match_length`, `accepted_semtypes`, `keep_uppercase`, and `best_match` and `ignore_syntax` per match call. Index-build options also stay: lowercase, Unicode normalization, language. The database backend choice is dropped. *(Agreed)*
- **R8.9** Results should be **close to QuickUMLS's, and measured**, not identical. Golden tests compare against QuickUMLS output on shared test data, report how much the two overlap, and every difference should be explained. See [reference/quickumls-behavior.md](reference/quickumls-behavior.md). *(Agreed)*

## R9. Vocabulary input

- **R9.1** The first release reads UMLS RRF files (MRCONSO and MRSTY), as QuickUMLS does. *(Agreed)*
- **R9.2** GeoNames (tab-separated text) is supported as the first non-clinical, non-RRF vocabulary, through the delimited-text input path (R9.5, R9.6), with no GeoNames-specific code. What a mapping can't express, such as GeoNames' population filter, is done by the user beforehand. *(Agreed; revised 2026-12-10, see D14)*
- **R9.3** SKOS, shown with AGROVOC, is planned for later work and may move up in priority. SKOS is not delimited text, so users convert it to a delimited file with their own script (R9.7). *(Agreed as later work; revised 2026-12-10)*
- **R9.4** Index building is source-agnostic. No input source gets its own Rust or Python code, CLI arguments or config type; UMLS RRF (R9.1) keeps only its shorthands (below). Users control, where they need to, which values are terms, which term is preferred, the concept ID, the categories and which rows are kept. Code written for one source before this was agreed (M9's GeoNames loader, its CLI flags and its config type) is removed before the first release. UMLS RRF itself is read through a built-in mapping, so there is one input code path; `--mrconso`/`--mrsty` and `from_rrf` stay as shorthands for it, and indexes built from RRF stay byte-identical to today's. Formats and mappings are defined in R9.5–R9.7; the remaining details are in D14. *(Agreed 2026-12-10)*
- **R9.5** **Formats.** Any UTF-8 delimited text file that the Rust `csv` crate reads with the options this project exposes:
  - the delimiter, which is any single byte, such as `,`, tab or `|`;
  - quoting on or off (off for RRF, whose terms can contain a literal `"`);
  - a header row or none, with columns named or numbered;
  - a comment character: lines starting with it are skipped (optional, off by default).

  The delimiter, the header setting and quoting have no defaults: every mapping states them, because a wrong default silently garbles data. These options are the contract; the `csv` crate is how they are implemented. Rust, Python, the CLI and the config all use the same parser with the same options, so every user gets the same formats and the same features. *(Agreed 2026-12-10)*
- **R9.6** **Mappings use column values as they are.** A mapping says, for each file:
  - which column holds the concept ID;
  - which columns hold terms, and which term is preferred: a preferred column, or a column with a value that marks the preferred term (as RRF's `ISPREF = Y`);
  - which columns hold categories;
  - which rows are kept, with a fixed list of filters on a column's value: equals, in a list, not in a list, empty, not empty;
  - whether the file may only add to concept IDs that earlier files in the mapping created (for example, OMOP synonyms only for the standard concepts kept from `CONCEPT.csv`). This compares no values;
  - optionally, a free-text language label, stored in the index header and shown by `info`, never used to filter.

  Several files may add terms or categories to the same concept IDs. Columns are numbered from 0, or named from the header row. A mapping is a TOML file that the user writes. The same file is used by CLI `build`, the match config and Python, and paths in it resolve against its own folder. No transformations: no joining or splitting values (including lists inside one field), no computed, conditional or numeric conditions. The one exception: a category column may have a fixed text prefix, put before each of its values, so that categories from different columns can't collide (for example GeoNames' feature code `MT`, a mountain, and country code `MT`, Malta). Anything else is the user's own script, run before building. *(Agreed 2026-12-10)*
- **R9.7** **Not supported; users convert first:**
  - encodings other than UTF-8, such as Latin-1 or Windows-1252;
  - delimiters longer than one byte, such as `||`;
  - compressed files (zip, gzip);
  - anything that isn't delimited text: RDF and SKOS, OBO, JSON, XML, spreadsheets.

  A UTF-8 byte-order mark at the very start of a file is ignored: the `csv` crate strips it, with or without a header row. This was checked in the crate's source on 2026-12-10 and must be pinned by a test when the dependency is added. *(Agreed 2026-12-10)*
- **R9.8** **A worked example shows users how to set up a source and its column mapping, using GeoNames.** It walks from the downloaded file to a built index and a match:
  - the format options: tab-delimited, no header, quoting off;
  - the mapping: `geonameid` as the concept ID; `name` as the preferred term and `asciiname` as another term; feature class, feature code and country as categories; class and country filters;
  - what the mapping can't do and is left to the user's own script, such as GeoNames' population filter (R9.6).

  The example covers the CLI, the config and Python, with the same mapping in each, since they share one format (R9.5). Its code runs in CI on the synthetic GeoNames fixture. No GeoNames data is committed (D5), and the example gives GeoNames' CC BY 4.0 attribution. The first release ships no other example mappings. One for another source (such as RxNorm, OMOP or LOINC) is added only after it has been checked against that source's real files, so nothing untested suggests a source is supported. *(Agreed 2026-12-10)*

## R10. Test and evaluation data

- **R10.1** Unit tests and CI use small vocabularies that can be committed: synthetic RRF files, and the small UMLS sample that NLM publishes for training (M12). *(Agreed; sample confirmed 2026-12-20, see D5)*
- **R10.2** Speed and accuracy are evaluated on MedMentions (CC0), fetched by a separate download step rather than a package dependency or git submodule. *(Agreed; see D6)*
- **R10.3** Benchmarks use MedMentions' original 2017AA annotations with the newest UMLS release that works. Gold CUIs are mapped forward with the UMLS change-history files, and the number of changed or set-aside mentions is reported. *(Agreed; see D6)*

## R11. First release

The first release includes *(Agreed)*:
- Building an index from UMLS RRF files.
- Matching text, from Python and from the Rust CLI.
- Several sources in one extractor.
- The spaCy/medspaCy component.
- Speed and accuracy benchmarks against QuickUMLS on MedMentions.
- The GeoNames worked example of a source and its column mapping (R9.8).
- The Rust architecture diagram covering index building and matching (R2.13).
- The GeoNames speed benchmark, through the source-agnostic input path (R9.4). No longer a cuttable target (maintainer, 2026-12-10). flashgeotext as a comparison stays a lower-priority follow-up.
- **Not included:** any source-specific input code other than UMLS RRF (R9.4).

Not included: a server mode.

## R12. Privacy

For clinical text and locked-down machines *(Agreed)*:
- **R12.1** The library and CLI never make network calls. Downloads happen only in explicit benchmark fetch steps.
- **R12.2** Logs, error messages and panics never contain input text unless the user turns that on.

---

## Open

- Free-threaded Python (D8).
- Features beyond QuickUMLS's (D3).
- Concrete speed and memory targets for R5.1.
- CLI details: subcommands, input forms (directory, stdin, JSONL with document IDs), output layout and formats (JSONL, brat standoff, BioC), filters.
- Where the long-running tests in R7 run, how often, and where the large test vocabularies come from.
- **Decided 2026-12-22 for M13:** which library versions can open an index built by another version (R2.10): see D4 and [notes/M13-design-proposal.md](notes/M13-design-proposal.md).
- Where the repo eventually lives publicly, and who has merge and release rights.
- Delimited-text input (R9.4–R9.8): the mapping's exact TOML keys and the API names, left to the M9a design proposal.
- **Deferred:** what to include when building from UMLS (languages, source vocabularies, suppressed terms, term types, choice of preferred name).
- **Decided 2026-12-09 for M6:** Python and spaCy interface details (batch calls, result types, `doc.ents` vs. span groups, supported spaCy versions, `nlp.pipe` behavior): see [notes/M6-design-proposal.md](notes/M6-design-proposal.md).
- Benchmark details: repeated runs, cold vs. warm cache, tools, where results are published.

## Backlog

- **Lowest:** run QuickUMLS on GeoNames converted to the MRCONSO/MRSTY layout, for a fuzzy-to-fuzzy GeoNames comparison.
