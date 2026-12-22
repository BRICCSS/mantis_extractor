# M9 notes: GeoNames speed benchmark

**Status:** done (2026-12-10). Every step of the revised [tasks/M9-geonames.md](../tasks/M9-geonames.md) is finished, and every vocabulary in its Measurements section was built and measured. The first, partial M9 (a GeoNames loader, CLI flags and a config type) was removed by M9a; its notes are kept below under [History](#history-the-removed-loader-replaced-by-m9a).

**Results replaced:** [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md) now holds later runs on the i9-12900K, with the prefix filter (first [X4](X4-benchmark-reruns.md), then [X4b](X4b-geonames-pinned-repeats.md)). M9's numbers below are from the version of that file before commit `2b5e9be`.

## Summary

- **New `tools/geonames/`,** with no library code: `fetch.py` (GeoNames and the pinned GeoVirus), `synthtext.py` (place-dense synthetic text), `bench.py` (builds, count check, matching), four mappings, `exclude.txt` (138 names), a README and 34 offline tests. Nothing in `crates/`, `python/`, `tests/python/` or `docs/examples/` changed.
- **Every index was built with `build --mapping`** from copies of the worked example's `geonames.toml`. The example's mapping reads the full allCountries table (13.5M rows) unchanged, with no row errors. Every index's concept count equals the count check's.
- **Builds:** cities500 in 1.4 s and 0.2 GiB; allCountries in 198 s and 8.7 GiB peak working set (9.1 GiB committed); allCountries P and A in 54 s and 3.8 GiB. Trusted opens take 0.2–0.3 ms.
- **Matching** (Python, one thread): 170–320 documents/s at threshold 1.0 on every vocabulary and text. At 0.8, allCountries drops to 72–85 documents/s, 2.2–2.4 times slower than at 1.0. No loop came near the 600 s limit.
- **Agreement with the proposal's first look** (§7, same machine): identical group counts on MedMentions for cities15000, cities500 and allCountries at both thresholds. Matching is 8–33% faster than that first look, which timed the CLI process before the CPMerge tuning.
- **A raw extraction pass, by design** (the maintainer's decision, 2026-12-11). The benchmark measures speed and shows what matching GeoNames produces as it is. No disambiguation is done: nothing decides whether a matched name refers to a place, or to which place. So many matches aren't places, above all in MedMentions, which mentions few places. There, allCountries gives 7.5 groups per abstract at 1.0, nearly all of them common words, personal names or eponyms. For example, "Lund" is always the Lund and Browder burn chart, named after two physicians, and "Kawasaki" is mostly Kawasaki disease. This was intentionally not addressed. The exclude list only shows what a simple word list would remove: 54% of those groups, from a list chosen from the same counts.
- **Common names have thousands of places.** On GeoVirus with allCountries, one name matches 3,173 places in a single group; the median group has 3 entries.

## Setup

- **Machine:** 13th Gen Intel Core i7-13620H (6 performance and 4 efficiency cores, 16 threads), 32 GB RAM, Windows 11 Home. The same machine as the proposal's first look; not the machine M8 used (i9-12900K). Nothing else heavy ran during the benchmark.
- **Commit:** `84c2416` on `main`, which includes the CPMerge retrieval tuning (`de8c158`). No changes to library code; the new tools were uncommitted.
- **CLI:** `cargo build --release -p mantis-extractor-cli`, rustc 1.100.1.
- **Python extension:** `uv sync --reinstall-package mantis-extractor` after updating from `main`. uv runs `maturin pep517 build-wheel --editable`, which built the release profile: its verbose log shows "Finished `release` profile [optimized]". Python 3.14.5, the project's uv environment.
- **GeoNames:** downloaded by `fetch.py --all` on 2026-12-11 UTC (the evening of 2026-12-10 locally). `allCountries.txt` is 1,791,049,873 bytes; the SHA-256 of each table is in the results file.
- **GeoVirus:** matched the pinned size and SHA-256. 229 articles, 385,316 characters, as the task says.
- **MedMentions:** the `full` corpus from `tools/medmentions/fetch.py`, checked with `--verify-only`.
- **Synthetic text:** `synthtext.py` on `cities500.txt` with the defaults (seed 1, 1,000 documents of 200 words, 1.19M characters). 37,240 of 185,183 word slots (20.1%) start a place name; 30% of those have a typo. The manifest's SHA-256 is in the results file.
- **Results:** [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md), with the raw numbers in `benchmark.json`. One run, with `uv run python tools/geonames/bench.py` and its defaults.

## Tools

All in `tools/geonames/`, standard library only; `bench.py` runs in the uv environment because it imports `mantis_extractor`. Only `fetch.py` uses the network. Details in the [README](../../tools/geonames/README.md).

- **`fetch.py`** downloads `cities15000`, `cities500`, `readme.txt`, `featureCodes_en.txt` and, with `--all`, `allCountries`; unpacks the zips; records each file's size, SHA-256 and date in `data/manifest.json`; and downloads GeoVirus, checked against the pinned size and hash before it gets its final name. `python tools/geonames/fetch.py --all`
- **`synthtext.py`** writes place-dense synthetic text from a GeoNames file, deterministic across Python versions. `python tools/geonames/synthtext.py tools/geonames/data/cities500.txt`
- **`bench.py`** builds the four indexes through `measure_command.py`, runs the count check, matches the three texts and writes the results. `uv run python tools/geonames/bench.py`
- **`mappings/`:** `cities15000.toml`, `cities500.toml`, `allCountries.toml` (no `keep_if`) and `allCountries-PA.toml` (the example's `keep_if`).
- **`exclude.txt`:** 138 names in three groups, explained in the README.

## Tests

`uv run pytest tools/geonames`: 34 tests, offline, on the synthetic GeoNames fixture and small files the tests write.

- **Mappings (6):** exactly the four files; each equals the example's `geonames.toml` apart from `path` and, where step 1 says, `keep_if`; the example still has the filter the P and A mapping copies.
- **`fetch.py` (7):** manifest writing, reading and checking (a changed file, a missing file, a GeoVirus that isn't the pinned one); a pinned download with the wrong size or the wrong hash is rejected and deleted, leaving nothing in the folder; a matching one is saved; the pinned values are the task's; the whole fetch with downloads replaced by local copies (unpacking, manifest entries, nothing downloaded again when current, everything again with `--refresh`); a zip without the expected table.
- **`synthtext.py` (11):** names are the fixture's 15 distinct `name` and `asciiname` values in file order; the filler list; the same seed gives identical bytes; another seed gives other text; the manifest's inputs and hashes; a smaller run removes old documents; the place-name share is 0.20 ± 0.01 with 70% exact; sentences start with a capital and end with a period, 8 to 21 words with the fixture's names; a typo is exactly one edit; only `Random.random()` is called; a row without 19 fields is refused.
- **`bench.py` (10):** the exclude tally on hand-built groups (exact comparison, groups left empty dropped); `exclude.txt` parsing and size; the count check on the fixture without `keep_if` (14 concepts) and with it (9), worked out by hand; rows with blank terms, Rust-whitespace-only terms, U+001C (not whitespace in Rust), a shared ID, CRLF and blank lines; keys the check doesn't model are refused; a short row; the percentile.
- **Cross-check, not committed:** the edge-case file from the count-check test, built with the CLI, gives the same concept count (3) as the Python check.
- The nine AGENTS.md commands pass. No Rust or library test changed.

## Measurements

All from [results/benchmark.md](../../tools/geonames/results/benchmark.md), on the i7-13620H. Matching: Python `Extractor` with one `Source`, Jaccard, other options default, one thread, one document per call, timed after one untimed pass.

### Builds (R7.2)

| Vocabulary | Rows | Concepts (index = count check) | Terms | Build s | Peak working set | Peak committed | Data file |
|---|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 34,272 | 34,272 | 39,192 | 0.2 | 36 MiB | 35 MiB | 5.0 MiB |
| cities500 | 237,769 | 237,769 | 244,559 | 1.4 | 195 MiB | 209 MiB | 27.3 MiB |
| allCountries | 13,484,939 | 13,484,939 | 10,180,112 | 198.0 | 8.7 GiB | 9.1 GiB | 1,339.1 MiB |
| allCountries P and A | 13,484,939 (5,779,522 pass `keep_if`) | 5,779,522 | 4,078,217 | 53.7 | 3.8 GiB | 3.9 GiB | 495.1 MiB |

Every concept count agrees with the count check. GeoNames IDs are unique and every row has a nonblank name, so concepts equal the rows the mapping keeps. Terms are fewer than concepts because places share names.

### Matching speed (R5.4, R7.3)

Documents/s:

| Vocabulary | Terms | GeoVirus 1.0 | GeoVirus 0.8 | Synthetic 1.0 | Synthetic 0.8 | MedMentions 1.0 | MedMentions 0.8 |
|---|---:|---:|---:|---:|---:|---:|---:|
| cities15000 | 39k | 258 | 226 | 317 | 276 | 271 | 235 |
| cities500 | 245k | 240 | 194 | 289 | 232 | 258 | 204 |
| allCountries P and A | 4.1M | 194 | 122 | 200 | 127 | 224 | 139 |
| allCountries | 10.2M | 172 | 72 | 174 | 79 | 205 | 85 |

- GeoVirus averages 1,683 characters per article, the synthetic documents 1,192 and MedMentions 1,592, so documents/s compare only within a column. MB/s and p50 and p99 per document are in the results file. p99 is 1.2–6 times p50; GeoVirus has the widest spread, probably because its articles vary most in length.
- At threshold 1.0, vocabulary size costs little: 10.2M terms run at 55–76% of the speed of 39k terms.
- At 0.8 the full table is costly: allCountries is 2.2–2.4 times slower than at 1.0, against 1.2–1.3 times for cities500. Not profiled.

### Matches

| Vocabulary | Threshold | GeoVirus groups (entries) | Synthetic groups | MedMentions groups | MedMentions groups after exclude | Largest group |
|---|---:|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 1,011 (1,585) | 7,744 | 330 | 231 | 9 |
| cities15000 | 0.8 | 1,112 (1,806) | 8,347 | 447 | 342 | 10 |
| cities500 | 1.0 | 2,300 (8,006) | 30,060 | 1,208 | 820 | 69 |
| cities500 | 0.8 | 2,603 (9,158) | 31,545 | 1,714 | 1,178 | 69 |
| allCountries P and A | 1.0 | 5,606 (87,512) | 37,794 | 6,422 | 2,619 | 2,624 |
| allCountries P and A | 0.8 | 6,453 (99,438) | 39,355 | 8,254 | 4,196 | 2,646 |
| allCountries | 1.0 | 6,120 (114,555) | 39,727 | 7,496 | 3,465 | 3,262 |
| allCountries | 0.8 | 7,042 (130,820) | 41,321 | 9,853 | 5,741 | 3,285 |

"Largest group" is the largest over the three texts.

- **MedMentions** mentions few places, so in this raw pass most of its matches aren't places. allCountries finds 7.5 groups per abstract at 1.0 and 9.9 at 0.8. The exclude list removes 54% and 42% of them; with the P and A filter, 59% and 49%. That overstates what the list would do on other clinical text, because it was chosen from these counts. Most of what remains:
  - personal names and eponyms. In these abstracts "Lund" is always the Lund and Browder chart. "Kawasaki" is Kawasaki disease twice and the city once, in a manufacturer's address. Each mention counts many times, once per place with the name.
  - real places named in affiliations;
  - at 0.8, fuzzy matches of ordinary words with place names ("spinal" and "Espinal", "quality" and "Equality", "American" and "Americana").
- **GeoVirus** is place-dense news text. The exclude list removes 23% of allCountries' groups there and 9% of cities500's. Some of those are real place mentions, such as "Central" or "West" on their own; the annotations weren't used, so this isn't scored (out of scope).
- **Entries per group** grow with the table: on GeoVirus, 1.6 per group with cities15000, 3.5 with cities500 and 19 with allCountries. The largest group is a common name ("San Jose", 3,173 places on GeoVirus); with allCountries at 1.0 the median group has 3 entries, and 158 of the 6,120 groups have more than 100. Every entry becomes a Python object, so part of allCountries' extra time at 1.0 is probably building these. Not measured separately.
- **Synthetic text:** 26,146 slots hold an exact cities500 name and 11,094 a name with a typo. cities500 finds 30,060 groups at 1.0 and only 1,485 more at 0.8, probably because one changed character changes several of a short name's trigrams, so most typos fall below 0.8. Not checked.

### Comparison with the proposal's first look (§7)

Same machine, same 1,000 MedMentions abstracts, Jaccard, warm cache. The proposal timed the CLI (`match`, including process start-up and JSON output) on 2026-12-09 GeoNames data converted to RRF, before the CPMerge tuning; here the Python `Extractor` is timed in process, after the tuning.

| Vocabulary | Threshold | Proposal s (docs/s) | Now s (docs/s) | Proposal groups | Now groups |
|---|---:|---:|---:|---:|---:|
| cities15000 | 1.0 | 4.1 (244) | 3.68 (271) | 330 | 330 |
| cities15000 | 0.8 | 4.6 (217) | 4.26 (235) | 447 | 447 |
| cities500 | 1.0 | 4.3 (233) | 3.87 (258) | 1,208 | 1,208 |
| cities500 | 0.8 | 5.5 (182) | 4.91 (204) | 1,714 | 1,714 |
| allCountries | 1.0 | 5.7 (175) | 4.89 (205) | 7,496 | 7,496 |
| allCountries | 0.8 | 15.7 (64) | 11.82 (85) | 9,853 | 9,853 |

- **Groups are identical,** and the largest groups nearly so (5, 25 and 272 against 5, 25 and 273): the mapping reads GeoNames as the proposal's converter did, and a day's GeoNames edits changed almost nothing.
- **Speed is 8–33% higher.** The CLI's start-up and output and the CPMerge tuning (1.2–1.3 times on UMLS) both count, and these runs can't separate them. The largest gain is allCountries at 0.8.
- **The allCountries build** took 198 s and 8.7 GiB against the proposal's 180 s and 8.5 GiB, with 50 more terms and 42 more concepts (a day of GeoNames edits, and the few dozen rows the proposal's converter dropped). The data file is 4% larger (1,339 against 1,288 MiB). Category strings differ (`code:PPLC` against `P.PPLC`), but that doesn't obviously explain the difference. Not investigated.

### Comparison with M8's synthetic vocabularies

M8 ran on a faster desktop (i9-12900K) before the CPMerge tuning, so only ratios compare. M8's MedMentions abstracts, Jaccard, p50 per abstract: 100k terms 4.85 ms at 1.0 and 5.80 ms at 0.8; 10M terms 5.45 ms and 8.00 ms (the 0.8 cell stopped after 12 abstracts).

| | Large ÷ small p50 at 1.0 | Large ÷ small p50 at 0.8 |
|---|---:|---:|
| M8: 10M ÷ 100k synthetic terms | 1.12 | 1.38 |
| GeoNames: allCountries (10.2M) ÷ cities500 (245k) | 1.26 | 2.33 |
| GeoNames: allCountries P and A (4.1M) ÷ cities500 | 1.16 | 1.45 |

- At 1.0, GeoNames scales about like M8's synthetic vocabulary.
- At 0.8, the full table costs more than synthetic terms of the same count. A likely cause, not profiled: place names are short and come from many languages, so common character sequences of English text have long posting lists, and more candidates per span get through. The P and A subset scales like M8.
- In absolute terms, allCountries at 0.8 (11.5 ms per abstract on the laptop) is slower than M8's 10M terms (8.0 ms on the desktop). The machines differ, so this doesn't separate vocabulary from hardware.

## Deviations

- **`exclude.txt` allows comment and blank lines** (`#` at the start of a line) so the three groups can be labeled in the file. The task says one name per line.
- **`bench.py --top-terms N`** prints the most frequent matched terms on MedMentions to the terminal, to choose and review the exclude list. It writes nothing to the results or logs.
- **`bench.py` also writes `results/benchmark.json`,** the same aggregate numbers as the Markdown, and has `--vocabularies`, `--texts`, `--thresholds`, `--budget`, `--skip-build`, `--skip-count` and `--no-cargo` for partial runs. The committed results come from one run with the defaults.
- **`fetch.py` doesn't download a file again** when the manifest lists it and it is unchanged; `--refresh` forces it. The manifest records a date per file and, for each unpacked table, the SHA-256 of the zip it came from. GeoVirus isn't in the manifest, because its size and hash are pinned in the script.
- **The count check refuses mapping keys it doesn't model** (such as `comment`, `required` or `header = true`) instead of ignoring them. It supports the four benchmark mappings.
- **Peak memory needs Windows,** as `measure_command.py` does. Elsewhere `bench.py` records only the build time.
- **MedMentions:** the first 1,000 documents of the `full` corpus. The task doesn't name the corpus; `st21pv` has the same documents.
- **Synthetic sentences** can run past 20 words when a multiword place name ends them: a sentence ends after the piece that reaches its length.
- **The filler list has 210 words** ("about 200").
- **Notes layout:** the old Summary, Public API, Tests and Deviations sections are unchanged under the History heading, one heading level lower. The old partial notes' Measurements, Dependencies, Questions and Suggested next steps sections said only "not done yet" or "none" and are replaced by the sections above.

## Dependencies

None added. The tools use the Python standard library; `bench.py` also imports `mantis_extractor` from the project's uv environment, and runs `tools/retrieval-eval/measure_command.py` and `tools/medmentions/pubtator.py` unchanged.

## Questions

None. The question about `exclude.txt` was settled by the maintainer on 2026-12-11. This is a raw extraction pass, to show speed and output, with no disambiguation of place names. Matches that aren't places are acknowledged and intentionally not addressed. `exclude.txt` and the counts after it stay, as step 5 asks, only to show what a simple word list would remove. It isn't tuned further. Nothing needed a change outside `tools/geonames/` and this notes file.

## Suggested next steps

- **Alternate names (follow-up).** `alternateNamesV2.zip` from the same GeoNames folder: tab-separated, no header, 10 columns (`alternateNameId`, `geonameid`, `isolanguage`, `alternate name`, `isPreferredName`, `isShortName`, `isColloquial`, `isHistoric`, `from`, `to`). M9a's mapping can already read it as a second `[[file]]`: `id = 1`, `terms = [{ column = 3 }]`, `keep_if` with `{ column = 2, in = ["en"] }` (this also drops the pseudo-languages `link`, `post`, `iata`, `abbr`, `wkdt` and others, and country variants such as `en-GB`, if any), `{ column = 6, empty = true }` and `{ column = 7, empty = true }` to leave out colloquial and historic names, and `existing_concepts_only = true` so that only places the main file kept get names. The follow-up needs: `fetch.py` to download the file (check its size first); new mappings; the count check extended to two files and `existing_concepts_only`; and the proposal's cities500 + V2 English and allCountries P and A + V2 English vocabularies (417k and 5.3M terms). Nothing in the core.
- **flashgeotext (R5.5)** and the **CI benchmark (R5.6)** on cities500, which builds in 1.4 s with 0.2 GiB.
- **Profile allCountries at 0.8** with M8b's tools, to see whether candidate volume or building Python objects for large groups costs the time.
- **For the worked example** (not changed here, as the task says):
  - Say what the full table costs: allCountries with no filter takes about 3.3 minutes and 9 GiB to build on this laptop, or 54 s and 3.9 GiB with the example's `keep_if`; cities500 takes 1.4 s.
  - Its `extractor.toml` uses threshold 0.8. With the full table, 0.8 is 2.2–2.4 times slower than 1.0 and finds ordinary words in place names ("spinal" and "Espinal"). Consider recommending 1.0 for place names, or saying what 0.8 costs.
  - Common names match thousands of places ("San Jose": 3,173). The example could show `accepted_categories` (a feature code such as `code:PPLC`, or a country) to keep groups small.
  - Nothing in the mapping needed changing: quoting off read every row of allCountries.

## History: the removed loader (replaced by M9a)

**Replaced by M9a.** M9a removed the GeoNames loader and everything built on it: `geonames.rs`, `build --geonames` and its filter flags, and config `type = "geonames"`. GeoNames is now read through a mapping file like every other source; see [docs/examples/geonames/](../examples/geonames/README.md) and [M9a-source-agnostic-input.md](M9a-source-agnostic-input.md). The sections below that describe the API, the CLI and the config are kept as history only. The synthetic fixture stays.

### Summary

- New `crates/core/src/geonames.rs`, exported from `lib.rs`: `load_geonames`, `load_geonames_files`, `GeoNamesOptions` and `check_feature_class`, plus their error types.
- Each kept row becomes one concept with ID `geonameid`. `name` is added first as preferred, then `asciiname` as not preferred, unless it equals `name`. The `alternatenames` column is never read. Categories are the class (`P`), the class and code (`P.PPLC`) and the country (`FR`); each is left out when its field is empty.
- Filters: `feature_classes` (class or class and code, checked before reading), `countries` (exact; rows with an empty country are dropped when the filter is set) and `min_population` (class P only; empty population dropped).
- A name whose normalized form is empty is skipped. A place with no name left is omitted, with its categories.
- An empty `BuildOptions::language` works: the index header stores a zero-length string, and a round-trip test checks it. So the step 3 question doesn't arise.
- `build --geonames PATH` builds an index from a GeoNames main table. The filters are `--feature-classes`, `--countries` and `--min-population`; the source name defaults to `geonames`, and the header records an empty language.
- Config `type = "geonames"` loads the file at each run. `name` defaults to `geonames`, and sources with the same file and settings share one vocabulary.
- New synthetic fixture `crates/core/tests/fixtures/synthetic/geonames.txt`: 14 rows, IDs `9000001`–`9000014`, made-up names. It covers shared names, accents, multiword names, empty class, empty country and empty population. The CLI and Python tests can reuse it.

### Public API

*Replaced by M9a: this API no longer exists. Kept as history.*

#### Rust

```rust
use mantis_extractor::{BuildOptions, GeoNamesOptions, Vocabulary, build_index, load_geonames_files};

let filter = GeoNamesOptions {
    feature_classes: Some(["P".into(), "A.ADM1".into()].into()),
    countries: None,
    min_population: 1000,
};
let options = BuildOptions { language: String::new(), ..Default::default() };
let store = load_geonames_files(Path::new("cities500.txt"), options, &filter)?;
build_index(&store, Path::new("geonames.mantis"), Some("geonames"))?;
```

Errors:
- `GeoNamesRowError { line }`: "invalid or unreadable GeoNames row at line N", the same shape as `RrfError`.
- `InvalidFeatureClass { entry }`: a bad filter entry.
- `GeoNamesError`: `Row` or `FeatureClass`, from `load_geonames`.
- `GeoNamesFileError`: `Io(path, kind)`, `Row(path, GeoNamesRowError)` or `FeatureClass`, from `load_geonames_files`.

#### CLI

```console
mantis-extractor build --geonames cities500.txt --feature-classes P,A.ADM1     --countries FR,US --min-population 1000 --output geonames.mantis
mantis-extractor match --index geonames.mantis --threshold 1.0 --input docs/
```

- The input is either `--mrconso` with `--mrsty`, or `--geonames`. Using both, or neither, is refused by the argument parser.
- `--language` conflicts with `--geonames`.
- `--feature-classes`, `--countries` and `--min-population` require `--geonames` and conflict with `--mrconso` and `--mrsty`.
- Feature-class entries are checked by the parser, before any file is read.
- `--lowercase`, `--normalize-unicode` and `--source-name` work as for RRF; `--source-name` defaults to `geonames`.
- `info` on a GeoNames index shows `"language":""`.

#### Config

```toml
[[source]]
type = "geonames"                  # name defaults to "geonames"
path = "cities500.txt"             # relative to the config file
feature_classes = ["P", "A.ADM1"]
countries = ["FR", "US"]
min_population = 1000
lowercase = false                  # also normalize_unicode
threshold = 1.0                    # and every other per-source matching key
accepted_categories = ["P.PPLC"]
```

- `mrconso`, `mrsty`, `language` and `validate` are errors with `type = "geonames"`.
- `feature_classes`, `countries` and `min_population` are errors with `rrf` and `index`.
- A bad `feature_classes` entry is reported before the file is read.
- The module comment's example in `config.rs` now has a GeoNames source.

#### Python

Not done yet (step 4).

### Tests

- **Unit tests in `geonames.rs` (11):**
  - terms and preferred flags;
  - `asciiname` equal to `name`, or empty;
  - `name` keeping its preferred flag when folding makes `asciiname` equal to it;
  - names that fold to nothing;
  - empty class and country;
  - each filter alone and combined, including `min_population` leaving A, H and classless rows alone and dropping a P row with an empty population;
  - valid and invalid filter entries, with the check made before reading;
  - CRLF lines;
  - ten malformed rows: 20 and 18 columns, non-numeric and empty IDs, populations `-1`, `+1`, `1.5` and one that overflows `u64`, invalid UTF-8, and a blank line. Each one gives only "line 2".
- **`crates/core/tests/geonames.rs` (5, plus 1 ignored):**
  - in-memory against opened index: 2 build settings × 2 filter sets × 7 option sets, 924 (text, options) cases and 840 groups, all identical;
  - geonameid and categories in match entries;
  - byte-identical files from repeated builds, reversed rows and rotated rows (R8.6);
  - file errors name the file and line and contain no word from the row;
  - file and reader loads agree;
  - `real_cities15000_loads` (`#[ignore]`, needs `MANTIS_EXTRACTOR_GEONAMES_DIR`): not run yet, because no GeoNames data is downloaded.
- **CLI unit test in `config.rs` (1):** two GeoNames sources with the same file and settings share one `Vocabulary` (`Arc::ptr_eq`), even with their countries listed in another order. A source with another `min_population` gets its own.
- **`crates/cli/tests/geonames.rs` (6):**
  - `build --geonames` then `match --index` gives the same lines as config `type = "geonames"`, without the config's `source` and `qualified_id` keys. Checked in 4 cases: defaults; threshold 0.8 with `--no-best-match`; lowercase and Unicode folding; and all three filters with `accepted_categories`. Each case checks `source_name` `geonames` and an empty language.
  - match lines carry the geonameid, `geonames:<id>` and the categories, including a row with no class;
  - `--source-name` and config `name` override the default;
  - flag conflicts and requirements: 4 conflicts with `--geonames`; each GeoNames flag with RRF flags and with no input; a bad feature class refused before a missing file is read; a negative population;
  - a bad row is reported by file and line, without its text;
  - 15 bad configs, each naming the file, the source and the key: the RRF keys and `validate` with `geonames`, the GeoNames keys with `rrf` and `index`, a missing `path`, a bad feature class (checked before reading), a missing file, a negative population, and a duplicate default name.
- The existing RRF build and config tests pass unchanged.
- The comparison with Python `Vocabulary.from_geonames` waits for step 4.
- All nine AGENTS.md commands pass.

### Deviations

- **Two extra public error types,** `GeoNamesRowError` and `InvalidFeatureClass`. The task names only `GeoNamesError` and `GeoNamesFileError`. Splitting them keeps a filter error from carrying a file path and line it doesn't have, and gives the public check function a return type.
- **The `InvalidFeatureClass` message quotes the rejected entry.** It comes from the caller's options, not from the GeoNames file or the text being matched, so R12.2 doesn't apply.
- **`min_population = 0` turns the filter off.** So with the default, P rows with an empty population are kept. The task says an empty population is dropped, which applies only when a minimum is set.
- **The GeoNames build flags also conflict with `--mrconso` and `--mrsty`.** The task only says they require `--geonames`. But clap doesn't enforce `requires` when the required flag conflicts with one already given, so `build --mrconso ... --mrsty ... --feature-classes P` would have quietly ignored the filter. The conflict makes the parser refuse it.
- **Population is checked on every row,** filtered or not. A malformed value is an error even with no `min_population`, as step 2 says.
