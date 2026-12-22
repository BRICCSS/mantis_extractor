# X7: Several sources in one pass, a worked example and a measurement

**Status:** Reduced to a first pass on 2026-12-21: the example and its test only, with no measurement (see [Reduced scope](#reduced-scope-for-the-first-pass)). Not part of the release plan.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's i9-12900K machine). Two parts: A writes the example, its test and a measurement script, and stops for review; B runs the measurement only after the maintainer has committed A.
**Notes:** write [notes/X7-several-sources-example.md](../notes/X7-several-sources-example.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R9.4–R9.8, R12
- [decisions.md](../decisions.md): D1 (one extractor, several sources), D5, D7, D14
- [notes/M5-several-sources.md](../notes/M5-several-sources.md): the `Extractor`, `Source`, the config's `[[source]]` entries, `source` and `qualified_id`, cross-source modes, and M5's own timing (4–5% saved with four synthetic sources)
- [examples/geonames/](../examples/geonames/README.md), its test [tests/python/test_example.py](../../tests/python/test_example.py) and the CLI test [crates/cli/tests/example.rs](../../crates/cli/tests/example.rs)
- [tests/python/test_migration_guide.py](../../tests/python/test_migration_guide.py): how a guide's code blocks are run as a test
- [tools/geonames/README.md](../../tools/geonames/README.md): `fetch.py`, `synthtext.py`, `bench.py` and its use of [measure_command.py](../../tools/retrieval-eval/measure_command.py)

## Reduced scope for the first pass

Decided by the maintainer on 2026-12-21. Where this section and the rest of the file differ, this section applies.

- **Option A:** GeoNames `cities500.txt` plus a small committed local term list.
- **The example and its test only:** Part A sections 1 and 2.
  - **Dropped:** section 3 (`tools/several-sources/`, `bench.py`, its tests and README) and all of Part B.
  - **README section 9** explains what one pass shares and what it doesn't. It cites M5's 4–5% figure and says it comes from four synthetic sources.
- **No copy of `geonames.toml`.** `extractor.toml` points at `../geonames/geonames.toml`. The folder has no `geonames.toml`, and the test that keeps two mappings in step is dropped.
- **No timed runs,** so the example doesn't need committing before anything else runs. The maintainer reviews it the next morning with the night's results. It is written after the night's timed runs, so it doesn't disturb them.
- **Real output for the README:** from the `cities500.txt` downloaded by the setup session; its download date and SHA-256 go in the notes.

**Answers to the questions:**
1. Option A.
2. S1 and S2, without S3. The whole measurement was then dropped for this pass; if it returns, it covers S1 and S2.
3. Point at the GeoNames example's mapping; don't copy it.
4. Not needed for this pass, since there is no measurement.
5. A new `tools/several-sources/` folder, if the measurement returns.

**Done when, for this pass:** the example is in `docs/examples/several-sources/`, its README quotes every file of the folder in full, and it runs on real `cities500.txt` and on the fixture. `tests/python/test_several_sources_example.py` passes. Every command in AGENTS.md passes. The notes give the GeoNames download record and a draft commit message.

## Goal

A worked example for the paper, next to the GeoNames one: matching text against several vocabularies in one pass, with an `Extractor` that has several sources (a config with several `[[source]]` entries). It shows how the output tells the sources apart. A small measurement goes with it: one pass with all sources against separate passes, one per source, on the same documents.

Every reader must be able to run the example without a UMLS license. It uses synthetic input text, and any made-up vocabulary uses synthetic IDs (`C9000001` to `C9999999`). No clinical text.

## The vocabularies: options

The maintainer picks one (question 1).

**Option A, recommended: GeoNames plus a small local term list.**
- **GeoNames** `cities500.txt`, through the GeoNames example's own mapping, unchanged apart from its path. Public, CC BY 4.0, already documented and tested.
- **A local term list** written for this example and committed: a CSV file of 10 to 20 made-up terms, such as the event and facility names an organization keeps for itself ("Harbour Lantern Festival", "Northgate Research Annex"). IDs `C9000001` onward. One row per concept, with a header row, a preferred term, an optional synonym and a category (for example `event` or `facility`).
- **Why:** it is the common case the example should teach. Most users who need several sources add a list of their own to a public vocabulary. It also shows a second mapping in a different shape from GeoNames' (comma-delimited, header row, named columns, quoting on), and different settings per source (GeoNames at 1.0, the local list at 0.8 for misspellings).
- A few local terms contain a real place name (for example "Lyon Harbour Festival"), so the example can show an overlap between sources and what `cross_source = "source_order"` does with it.

**Option B: two public vocabularies.** GeoNames and a second public file that the mapping reads as it is, for example the HGNC gene list (CC0, tab-separated with a header) or the Disease Ontology (CC0, OBO, so it needs a conversion script first).
- R9.8 says an example mapping for another source is added only after it has been checked against that source's real files. So this option means downloading that source and checking the mapping against it. The download goes in an explicit fetch step, never in the example's library or CLI calls (R12.1).
- Gene or disease names fit the paper's domain, but they pull the example's text toward biomedical text, which the example must keep synthetic and non-clinical.

**Option C: two GeoNames tables.** For example `cities500.txt` and the country table `countryInfo.txt` as separate sources. One provider, one licence, nothing new to check. But two tables from one provider teach less about combining vocabularies, and the country table needs its comment lines handled.

**A UMLS version (optional, not required):** UMLS (the maintainer's index) plus the same local list. Described in the notes only, with commands and settings, and no output that names UMLS terms. It can't be part of the example, which must run without a license.

The rest of this file assumes option A. Under B or C the steps stay the same with the files changed.

## Part A: the example, its test and the measurement script

No library, CLI or Python package code changes. If the example needs any, stop and write the question in the notes.

### 1. The example, in `docs/examples/several-sources/`

| File | What it is |
|---|---|
| `README.md` | The walkthrough. |
| `local_terms.csv` | The local term list: synthetic terms, synthetic IDs. |
| `local_terms.toml` | Its mapping. |
| `geonames.toml` | A copy of [the GeoNames example's mapping](../examples/geonames/geonames.toml); see question 3. |
| `extractor.toml` | A `match --config` file with two `[[source]]` entries. |
| `example.py` | The same in Python, short, like the GeoNames `example.py`. |

The README, in the GeoNames example's style:

1. **What the example does** and the files in the folder.
2. **Download** `cities500.zip` and unzip it into the folder, as in GeoNames step 1. Link to the GeoNames example for the columns and the mapping rather than repeating them.
3. **The local list and its mapping,** quoted in full: comma-delimited, header row, named columns, quoting on. Say what differs from GeoNames' mapping and why.
4. **One config, two sources,** quoted in full: a `name` per source, each with its own threshold and options; `stopwords` and `cross_source` are extractor settings, shared by both (D1).
5. **Build the indexes and match from the command line:** `build --mapping` for each source, then `match --config`. Show the JSONL for one sentence, with a line from each source.
6. **Python:** `example.py`, quoted in full, printing for each match its `source`, `qualified_id`, text and categories.
7. **Telling the sources apart:** `source` names where a match comes from; `qualified_id` (`source:concept_id`) stays unique even if two sources use the same concept ID; group numbers run across sources; each source's categories are its own, and `accepted_categories` is set per source.
8. **When sources overlap:** by default each source resolves its own overlaps, so a local term and a place name inside it are both reported. Show the same sentence with `cross_source = "source_order"`, local list first, and name the other modes (`score`, `length`).
9. **One pass or several:** what one pass shares (tokenizing and span generation once, one call) and what it doesn't (each source still retrieves on its own spans), with a link to the measurement in Part B. Before Part B has run, write the M5 figures and say they are synthetic.
10. Attribution: "Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0."

The example sentence is written for the example and is synthetic: a short travel or events sentence with a real city name and local terms, no people, no clinical content. As in the GeoNames example, `example.py` takes another sentence as an argument.

To get the README's output for real data, download `cities500.txt` with `python tools/geonames/fetch.py` (the explicit fetch step, the only network use) and run the example on it. Record the download date and SHA-256 in the notes.

### 2. The test, `tests/python/test_several_sources_example.py`

Like [test_example.py](../../tests/python/test_example.py) and [test_migration_guide.py](../../tests/python/test_migration_guide.py). Offline, on synthetic data only: the GeoNames fixture `crates/core/tests/fixtures/synthetic/geonames.txt`, copied in as `cities500.txt`, and the committed local list.

- **`example.py` runs** with a sentence that names fixture places and local terms, and prints the expected lines, with matches from both sources and their `source` and `qualified_id`. Expected values in the test, as in `test_example.py`.
- **The config runs through the CLI:** `match --config extractor.toml` gives the same matches as `example.py` (same `qualified_id`, offsets and text). Use the CLI that `cargo test` builds (`target/debug`) or `MANTIS_EXTRACTOR_CLI`, and skip with a message if it is missing, as `test_extractor.py`'s CLI test does.
- **The README's code runs:** every `python` block in the README is run as `test_migration_guide.py` runs the guide's blocks, and the `console` command blocks are run in the folder where they can be (`build --mapping`, `match --config`). The README's output for real GeoNames can't be checked in CI. Mark that output in the README as coming from `cities500.txt`, and in the test, check only its local-list lines and that its GeoNames lines have the shape `geonames:<digits>`.
- **The README quotes every file in full,** as `test_readme_quotes_every_file_in_full` does.
- **`cross_source = "source_order"`** keeps the local term and drops the place name inside it, on the fixture.
- **The two mappings stay in step:** the example's `geonames.toml` equals the GeoNames example's apart from the keys question 3 allows, as `tools/geonames/tests/test_mappings.py` checks its copies.

Comments name the section each expected result comes from: M5's notes for `source`, `qualified_id`, output order and cross-source modes, reference §§6–7 for which entry leads a group.

### 3. The measurement script, `tools/several-sources/bench.py`

Standard library and `mantis_extractor` only, run with `uv run`. Nothing is downloaded. A `README.md` beside it gives the commands. Tests in `tools/several-sources/tests/`, on the fixtures, for the parts that don't need real data: the document generation is deterministic, both configurations find the same groups, and the result file holds aggregate numbers only.

**The sources** (question 2):
- **S1:** the example's two sources: `cities500.txt` and the local list.
- **S2:** `allCountries.txt` filtered to classes P and A (`tools/geonames/mappings/allCountries-PA.toml`, 5.8 million places) and the local list. A larger public vocabulary, to see whether the result holds when one source is large.
- **S3 (optional, question 2):** UMLS 2026AB English (`target/m10a/mantis/umls-2026AB.mantis`), `allCountries-PA` and the local list, on the maintainer's machine only.

Every index is built with `build --mapping` (or for UMLS, as M10a does) with default settings, so with the prefix filter, through `measure_command.py`, and opened trusted.

**The documents:** `synthtext.py`'s output from `cities500.txt` with its defaults (1,000 documents of 200 words, seed 1), checked against its manifest. Before matching, `bench.py` inserts a local-list term into about one sentence in ten, a third of them with one character changed, choosing with `random.Random.random()` from a fixed seed, as `synthtext.py` does, so the documents are identical on every run and every Python version. It records the SHA-256 of the result. The same documents go to every configuration.

**The settings:** Jaccard 0.9 for every source and default options otherwise (window 5, minimum length 3, best match, no cross-source mode). This differs from the example's per-source thresholds on purpose: the measurement compares passes, not settings. Say so in the result file.

**The two configurations, each in a fresh process:**
- **Together:** one process, one `Extractor` with all the sources.
- **Apart:** one process per source, run one after another, each with a one-source `Extractor`.

Each process opens its indexes, matches every document once untimed (warm-up), then once timed, one call per document, on one thread. It prints one JSON line with the open time, the timed match time and, per source, the number of groups and entries and a SHA-256 of the results. `measure_command.py` wraps each process and records its wall time, peak working set and peak private memory.

**Reported, per set of sources:**
- **Time:** the timed match time of together against the sum over the apart processes; the wall time of the together process against the sum of the apart processes' wall times (this includes start-up and opening, which apart pays once per source).
- **Peak memory:** together's peak private and peak working set against the apart processes' largest (sources run one after another) and their sum (sources run at once, in separate processes). Say beside it that working set includes the memory-mapped index pages, which are file-backed and shared, and that private memory doesn't.
- Rounds: 5, alternating together and apart, reporting the median and the range.

**Checks,** in the script: for every source, the groups, entries and result digest in together equal those of that source's apart process (M5's P2). If they differ, stop.

The result file, `tools/several-sources/results/x7-<set>.md` and `.json`, records:
- the commit (full hash) and tag, if any, and the wheel's or extension's build;
- the commands, as run;
- the input versions: GeoNames download dates and SHA-256, the local list's SHA-256, the synthetic text manifest's SHA-256 and the final documents' SHA-256; for S3, UMLS 2026AB (English rows);
- Python and rustc versions;
- the machine (CPU, RAM, Windows build) and the date.

Aggregate numbers only. No document text, terms or place names in the results or logs. For S3, run `tools/compare/check_no_umls.py --meta <META>` on the result file before staging it.

Run every command in [AGENTS.md](../../AGENTS.md), then **stop for the maintainer's review.** The maintainer commits Part A before Part B, so the results name a commit with no uncommitted changes.

Estimate: 2 to 3 hours, no timed runs.

## Part B: the measurement

### Setup (untimed)

- **The commit:** `git status` shows no changes under `crates/`, `python/`, `tools/several-sources/`, the Cargo files, `pyproject.toml` or `uv.lock`. Build the release CLI and the release wheel from it, install the wheel, and record the commit and the wheel's SHA-256. If X4 runs on the same night, use X4's build (question 4).
- **Data:** `python tools/geonames/fetch.py --all` and `python tools/geonames/synthtext.py tools/geonames/data/cities500.txt`, if they aren't already on the machine from X4.
- **Indexes:** cities500 and the local list (seconds), `allCountries-PA` (about 54 s and 3.9 GiB peak in M9, before the prefix filter), and for S3 the UMLS index (about 2.5 minutes), unless X4 has just built them from the same commit.
- **The machine:** Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro. Nothing else heavy running. One-core runs pinned to logical CPU 2 (`--affinity 4`), as in X4.

### Runs

```console
uv run python tools/several-sources/bench.py --sources s1 --rounds 5
uv run python tools/several-sources/bench.py --sources s2 --rounds 5
uv run python tools/several-sources/bench.py --sources s3 --rounds 5   # only if question 2 says so
```

| Set | Estimate | From |
|---|---:|---|
| S1 | 2 to 3 minutes | M9: cities500 at 289 documents/s on this text; the local list adds little |
| S2 | 5 to 10 minutes | M9: allCountries-PA at 1.0 on the synthetic text, plus opening; 0.9 is slower than 1.0 |
| S3 | 15 to 25 minutes | M10a and M11 timings on UMLS at 0.9, on 1,000 documents of 200 words |

Each run keeps a time limit of twice its estimate.

### Results

- `tools/several-sources/results/x7-s1.md` and `.json`, and the same for S2 (and S3).
- The README's section 9 gets the S1 numbers and a link, in a sentence or two.
- The notes say what the numbers mean: how much one pass saves in time against separate passes, and the memory cost of holding every source in one process against running sources one after another. M5 found 4–5% with four synthetic sources; say whether these agree.

## Out of scope

- Library, CLI and Python package code; `tools/geonames/` (read and run only); every other tool.
- The project README, guides, `plan.md`, `requirements.md` and `decisions.md`.
- Clinical text, MedMentions and MIMIC; UMLS in the example itself.
- Disambiguation of place names (decided for M9: raw matches).
- spaCy. One `Doc` read for all sources is M6's to measure.
- Thresholds other than 0.9 in the measurement, and threads or processes beyond one per pass.

## Done when

- The example is in `docs/examples/several-sources/`, its README quotes every file in full, and it runs on real `cities500.txt` and on the fixture.
- `tests/python/test_several_sources_example.py` passes, and every command in AGENTS.md passes.
- Part A is reviewed and committed.
- Part B's runs pass their checks, and the result files record the commit, commands, input versions, machine and date, with aggregate numbers only.
- The notes give the actual times against the estimates, any deviation, the optional UMLS version if question 2 asks for it, and a draft commit message for each part (plain description, no attribution).

## Questions for the maintainer

1. **Vocabularies.** Option A (GeoNames plus a local list, recommended), B (two public vocabularies, with the R9.8 check against the second source's real files) or C (two GeoNames tables)?
2. **Which measurements.** S1 alone is the example as a reader runs it, but its local list is so small that "apart" costs barely more than GeoNames alone. S2 adds a large public vocabulary for little extra time. S3 adds UMLS, the setup most users of this project will have, but no reader without a license can repeat it. The proposal is S1 and S2; add S3?
3. **The GeoNames mapping.** Copy the GeoNames example's `geonames.toml` into the new folder (with a test that keeps them equal), or point the new config at `../geonames/geonames.toml`? The copy makes the folder self-contained, as a reader would use it; the link keeps one file.
4. **Which version and which night.** Part B is a few minutes (S1 and S2) or about 30 (with S3), so it fits on one of X4's nights, on X4's build. That needs Part A committed before X4's build is made. Alternatively it runs on its own night at its own commit. Which?
5. **Where the measurement lives.** A new `tools/several-sources/` folder, as proposed, or inside `tools/geonames/` next to `bench.py`, which already has `fetch.py`, `synthtext.py` and the build steps?
