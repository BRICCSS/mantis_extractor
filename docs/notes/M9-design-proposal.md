# M9 design proposal: GeoNames vocabulary and speed benchmark

**Status:** proposal for the maintainer, written from [tasks/M9-design-brief.md](../tasks/M9-design-brief.md). The maintainer answered the open questions on 2026-12-09 (see [Maintainer's answers](#maintainers-answers-2026-12-09)); the task file is [tasks/M9-geonames.md](../tasks/M9-geonames.md). Code references are to the core as of `03feb71`.

**Where the numbers come from.** GeoNames dump files downloaded on 2026-12-09 into a folder outside the repository, counted with throwaway scripts, then converted to the MRCONSO/MRSTY layout and built with the existing CLI (`build`, release build, on the maintainer's machine: i7-13620H, 32 GB RAM). Only counts are given. The few example rows are from GeoNames ([geonames.org](https://www.geonames.org), CC BY 4.0), shortened. MedMentions counts use the `full` corpus (1,022,917 word tokens).

## Summary

- **Shape.** A loader, `load_geonames_files(main, alternate_names, BuildOptions, GeoNamesOptions) -> ConceptStore`, next to `load_rrf_files`. Concept ID = `geonameid`. Terms = `name` (preferred) and `asciiname`, plus names from `alternateNamesV2.txt` when that file is given, filtered by language (default: English and untagged names). Codes, links, postal codes and Wikidata IDs are never terms. Categories = feature class, class plus code, and country, in GeoNames' own notation (`P`, `P.PPLC`, `FR`). Index file, `Vocabulary`, `Extractor` and reload are unchanged.
- **Don't use the `alternatenames` column.** It holds automatic ASCII transliterations and airport codes. With it, cities15000 matches nearly 8 times as often in MedMentions (10.9 against 1.4 per 1,000 tokens), mostly on words like "one", "due", "BMI" and "PCR" (§1).
- **Case-sensitive, no folding, by default.** Lowercasing multiplies matches on ordinary words by 7–10 (§2).
- **Filters at build time:** feature classes or codes, countries, minimum population, languages, historic and colloquial names. Category filters at match time pick among what was built (§3).
- **No metadata field and no index format change in M9.** `geonameid` is the join key for coordinates; country goes in categories (§4).
- **Interfaces:** `Vocabulary.from_geonames(...)`, `build_geonames_index(...)`, CLI `build --geonames`, config `type = "geonames"`, default source name `geonames` (§5).
- **Data:** a stdlib fetch tool like `tools/medmentions`. GeoNames changes daily, so the CI set is a snapshot kept as a release asset of this repo. Unit tests use synthetic GeoNames-format files (§6).
- **Benchmark:** GeoVirus as real place-dense news text (downloaded from a pinned commit, checked by hash, never committed), MedMentions as the real, clinical text, and synthetic text generated locally from GeoNames names (Wikipedia was dropped; see the maintainer's answers). Full GeoNames builds here in 3 minutes with an 8.5 GiB peak (`name` and `asciiname`), or 4.7 minutes and 10.9 GiB with the column. So it runs locally (R7.2), and CI uses cities500 (§7).
- **Smallest version worth shipping:** the main-table loader only (`name` and `asciiname`, the three filters, categories), with Python, CLI and config entry points, the fetch tool and the speed benchmark on cities500. Deferring the alternate-names file costs English exonyms only: "Cologne" for Köln, though large cities often have the English form in `name` already (Munich); deferring flashgeotext costs R5.5, which is already lower priority (§10).

## Maintainer's answers (2026-12-09)

- **Scope (Q13): the smallest version first** (§10). The first release gets the main-table loader, its Python, CLI and config entry points, the fetch tool and a benchmark run by hand. The alternate-names file, flashgeotext, the CI benchmark and any metadata field are follow-ups. So Q1, Q2 and Q6 (alternate names, languages, metadata) and Q8 (the CI snapshot) wait for those follow-ups.
- **The recommendations are accepted** for Q4, Q5, Q7, Q9, Q10 and Q12: `min_population` applies to class P only; case-sensitive with no folding; numeric fixture IDs `9000001`–`9999999`; default source name `geonames`; `build --geonames`.
- **Categories (Q3): GeoNames' own notation, `["P", "P.PPLC", "FR"]`.** The precedent is GeoNames itself: `featureCodes_en.txt` writes codes as `P.PPLC` and `A.ADM1`, and countries are bare ISO 3166 codes. The three kinds can't be confused: classes are one letter, codes contain a dot, countries are two letters. The `country:` prefix first proposed here is dropped. (GeoNames-based extractors such as Mordecai and CLIFF report class, code and country as separate result fields; that needs a metadata field, which is deferred.)
- **Benchmark text (Q12): no Wikipedia.** Wikipedia was only a source of unlabeled, place-dense text; nothing was to be scored against it. Fetching it needed a network script, a User-Agent with a contact supplied through an environment variable, and pinned revisions, which is too many moving parts for what it gives. The benchmark uses MedMentions (already fetched by `tools/medmentions`) for real text, and synthetic text generated offline from the GeoNames file for place-dense text. The maintainer then found **GeoVirus** (Gritta et al.): 229 Wikinews articles on disease outbreaks with annotated place mentions, published in the GitHub repository `milangritta/Pragmatic-Guide-to-Geoparsing-Evaluation`. That repository is GPL-3.0, and this project is MIT, so the file is not committed. `fetch.py` downloads it from a pinned commit (`6947d46`, 2019-11-09) and checks a pinned SHA-256, so it never changes. It supplies the real general-domain prose that Wikipedia would have, and its annotations would allow an accuracy check later.
- **Exclude list (Q11): in the benchmark only, not in the core.** The benchmark keeps its own list in `tools/geonames/` and drops matches whose `term` is on it. The loader gets no exclude option in M9. The speed numbers still include matching those names, which costs little for a short list. The extractor's existing stopwords can do part of the job with no code (§3), but they apply to every source and can't remove names like "Hospital".

---

## 1. Which GeoNames files and fields

**Files.** All are tab-separated UTF-8 with 19 columns, except the alternate-names file (10).

| File | Download | Places (rows) | Feature classes |
|---|---:|---:|---|
| `cities15000` | 3.4 MB zip | 34,270 | P only |
| `cities1000` | 11.1 MB | 172,371 | P only |
| `cities500` | 14.0 MB | 237,763 | P only |
| `allCountries` | 422.6 MB (1.79 GB unpacked) | 13,484,916 | P 5.24M, H 2.61M, S 2.55M, T 1.84M, A 544k, L 496k, V 124k, R 58k, U 16k |
| `alternateNamesV2` | 205.2 MB (787 MB unpacked) | 19,255,763 rows | |

The cities files are subsets of `allCountries` with the same columns. Only 659,963 places in `allCountries` have a population above 0.

**Distinct terms** (after strip and NFKD, case kept). "Pairs" are (term, place) links before de-duplication.

| Places | Concepts | `name` | + `asciiname` | + alternate names, en and untagged, from V2 | + `alternatenames` column |
|---|---:|---:|---:|---:|---:|
| cities15000 | 34,270 | 32,391 | 39,190 | | 352,271 |
| cities500 | 237,763 | 201,515 | 244,554 | 417,310 | 1,122,859 |
| allCountries, classes P and A | 5,779,502 | 3,313,031 | 4,078,197 | 5,296,918 | 8,946,476 |
| allCountries, A plus P with population ≥ 1,000 | 693,895 | 518,871 | 599,551 | | 2,176,998 |
| allCountries | 13,484,916 | 8,288,855 | 10,180,088 | | 18,372,258 |

Pairs for all of `allCountries`: 13.5M through `name`, 27.0M with `asciiname`, 48.6M with the column. Terms average 9–13 characters, against about 30 for M8's synthetic terms, so a GeoNames index is smaller per term.

**Alternate names: the column against the V2 file.**
- The GeoNames readme says the `alternatenames` column is a convenience copy of the alternate-names table without links and postal codes, **with ASCII names automatically transliterated** from other scripts. It is comma-separated, so the 41,006 V2 names that contain a comma are split into pieces.
- The V2 file has a language code per name and four flags (preferred, short, colloquial, historic). Its rows: 9.67M with a language code (678 codes; `zh` 1.09M, `en` 807k), 7.35M untagged, 1.12M Wikidata IDs (`wkdt`), 721k links, 148k postal codes, 102k UN/LOCODEs, 81k `lauc` codes, 21k IATA, 14k ICAO, 12.5k abbreviations, and about 12k rows with other non-language codes.
- In cities500, 31% of the column's entries are in non-Latin scripts.

**Where MedMentions matches come from** (case-sensitive exact n-grams of 1–3 words, at least 3 characters; per 1,000 tokens):

| Terms | cities15000 | cities500 | allCountries |
|---|---:|---:|---:|
| `name` + `asciiname` | 1.4 | 4.6 | 31.2 |
| + V2 en and untagged | at most 3.2 | at most 9.3 | 33.7 |
| + column | 10.9 | 18.0 | 72.3 |

The V2 figures for the cities files are upper bounds (the sum of the two sources' matches); allCountries' is exact. In cities15000 the column adds 9.5 per 1,000. Of that, 5.7 is codes (IATA codes like BMI, PCR, CNS, PET and CRP equal common medical abbreviations) and 3.0 is column entries that V2 doesn't have for those places, which the readme describes as automatic transliterations ("one" 751 times, "due" 453, "male" 237, "part" 189). For allCountries, the top P- and A-class collisions with names alone are "The" (7,328), "This", "Our", "Here", "All", "Health", "For" and "Hospital": all real place names somewhere.

**Recommendation.** Main table: `name` and `asciiname`. Alternate names only from the V2 file, never the column. Concept ID = `geonameid` as a decimal string. Rows with fewer or more than 19 columns, or a non-numeric `geonameid`, are errors that give the file and line number.

**Full GeoNames, measured.** Each vocabulary was converted to the MRCONSO/MRSTY layout and built with the existing `build` (write, validate, swap):

| Vocabulary | Distinct terms | Concepts | Build s | Peak working set | Index file |
|---|---:|---:|---:|---:|---:|
| cities15000, `name` + `asciiname` | 39,190 | 34,270 | 0.2 | 34 MiB | 4.9 MiB |
| cities500, `name` + `asciiname` | 244,554 | 237,763 | 1.2 | 191 MiB | 26.4 MiB |
| cities500 + V2 en and untagged | 417,310 | 237,763 | 2.0 | 230 MiB | 39.6 MiB |
| cities500 + column | 1,122,860 | 237,763 | 5.0 | 543 MiB | 102.8 MiB |
| allCountries P and A + V2 en and untagged | 5,296,918 | 5,779,500 | 57.4 | 3.9 GiB | 565.5 MiB |
| allCountries, `name` + `asciiname` | 10,180,062 | 13,484,897 | 179.9 | 8.5 GiB | 1,288.0 MiB |
| allCountries + column | 18,372,265 | 13,484,900 | 284.6 | 10.9 GiB (13.1 GiB committed) | 1,996.5 MiB |

For comparison, M8's 10M synthetic vocabulary (8.32M terms, 4.0M concepts) took 105.5 s and 9.4 GiB on a faster desktop, with a 2,449 MiB file. A few dozen places have no usable name (empty, or containing `|`, which the RRF conversion can't carry), so concept counts are slightly below row counts. GeoNames terms are shorter, so the files are about half the size per term. Concepts outnumber terms, so the concept and link sections weigh more. Most build memory is probably the in-memory `ConceptStoreBuilder` (a `BTreeMap` of strings) rather than the layout; this wasn't profiled. The throwaway converter is not part of this proposal.

## 2. Mapping to the concept store

**Example.** Paris, shortened (the `alternatenames` column has hundreds of entries; V2 has 187 rows for it):

```text
geonameid  name   asciiname  alternatenames                       lat       lon     class code  country  population
2988507    Paris  Paris      Baariis,Bahliz,…,Lutetia,…,PAR,…    48.85341  2.3488  P     PPLC  FR       2138551

alternateNamesV2 rows for 2988507 (some):  en|Paris|preferred   fr|Paris|preferred   la|Lutetia|historic
  fr|Paname|colloquial   iata|PAR   post|75001   link|https://en.wikipedia.org/wiki/Paris
```

With the defaults (languages `en` plus untagged):

| term | concept_id | preferred | categories |
|---|---|---|---|
| `Paris` | `2988507` | yes | `P`, `P.PPLC`, `FR` |

`PAR`, postal codes and links are never terms. `Lutetia` comes in with `languages=["en", "la"]`, and `Paname` with `languages=["fr"]` and colloquial names on (the default).

**Preferred term: `name`, one per place, not per language.**
- Only 317,577 of 13.5M places have an English name flagged preferred in V2 (3,029 of the 34,270 in cities15000), so a per-language preferred flag would leave most places with none.
- The store keeps the first preferred flag for each (term, concept) (`store.rs`), so the loader adds `name` before `asciiname` and alternate names. A V2 name equal to `name` then stays preferred.
- Other languages' preferred names can come later as an option.

**Categories.** `accepted_categories` is an exact-string, any-of filter (`extractor.rs`), so a class filter only works if the class is its own category. Each place gets:
- the class, `P`;
- class and code, `P.PPLC` (GeoNames defines codes within a class; the prefix keeps the two levels distinct in one filter);
- the country as a bare ISO code, `FR`, as GeoNames writes it. It is the only way a result can show the country without a metadata field (§4), and it tells "Paris, FR" from "Paris, US".

Then `accepted_categories=["P", "A"]` keeps populated places and admin areas, and `["P.PPLC", "A.PCLI"]` capitals and countries. Because the filter is any-of, `["P", "FR"]` means "P anywhere, or anything in France", not "P in France". Use the build filters for that (§3). Rows without a class (5,002) get only the country.

**Which alternate names to keep** (V2 only):

| Kind | Default | Why |
|---|---|---|
| language codes (`en`, `en-US`, …; a filter on `en` also matches `en-*`) | `en` | English text (R3.5). An option takes any list. |
| untagged (7.35M rows) | keep | Many are local official names that English text uses as is. |
| `historic` (45k) | keep | "Bombay" still appears in text. Option to drop. |
| `colloquial` (5k) | keep | "Big Apple". Option to drop. |
| `short` (130k) | keep | "California" for "State of California". |
| `link`, `post`, `wkdt`, `iata`, `icao`, `faac`, `unlc`, `lauc`, `abbr`, `tcid`, `phon`, `piny`, `fr_1793`, and any other code that isn't a 2- or 3-letter language | drop, not configurable in M9 | Not names, or collide with abbreviations. |

**Normalization defaults: `lowercase=false`, `normalize_unicode=false`.**
- Case: lowercasing raises MedMentions matches (`name` and `asciiname`, at least 3 characters) from 1.4 to 9.4 per 1,000 tokens in cities15000, 4.6 to 45.2 in cities500, and 31.2 to 271.7 in allCountries. Place names are capitalized in English text. Matching still lowercases an all-uppercase span (reference §4), so "PARIS" will not match a case-sensitive "Paris"; that is the trade.
- Folding: `asciiname` already gives an unaccented variant ("Zurich" for "Zürich"). `normalize_unicode=true` would also transliterate every non-Latin name with `deunicode`, much as the column does, and could turn a name into an empty string. The loader must skip names whose normalized form is empty. Today's store doesn't check.
- `BuildOptions::language` is the RRF `LAT` filter. For GeoNames, the loader writes the language filter there (`"en"`, `"en,la"`, `"*"` for all, `""` without a V2 file), so `info` shows it.

**Ambiguity.** In allCountries, 1,337,443 of 8,276,748 lowercased names belong to more than one place; 3,495 belong to 100 or more, and one to 3,248. A match group has one entry per concept, so one span can return thousands of entries. In cities500 the maximum is 69. On 1,000 MedMentions abstracts, the largest group from allCountries had 273 entries (396 with the column) (§7). The benchmark should report group sizes. Ranking by population needs metadata (§4).

## 3. Filters at build time

| Filter | Loader | Match time | Note |
|---|---|---|---|
| feature classes and codes (`P`, `A`, `P.PPLC`) | yes | yes (categories) | Build-time filtering shrinks the index and speeds retrieval. A category filter runs after retrieval and only drops entries. |
| countries (ISO codes) | yes | yes (`FR`, any-of) | Combining country with class needs the build filter. |
| minimum population | yes | no | Recommend it applies to class P only. Only 659,963 of 13.5M places have a population, so most of the 544k A-class areas would be dropped. |
| languages (V2) | yes | no | Default `["en"]` plus untagged. |
| historic, colloquial | yes | no | Default keep. |
| exclude list (names to drop) | no (decided: benchmark only) | the benchmark drops matches by `term` | For "The", "This", "Hospital" (§1). Stopwords at match time help only if the list has the capitalized forms too: the lookup is exact and case-sensitive (reference §5a). They apply to every source in the extractor. |

Measured effect of class and population filters on size: allCountries `name` + `asciiname` is 10.2M terms. Restricted to P and A it is 4.1M, and to A plus P with population ≥ 1,000 it is 0.6M (§1).

## 4. Metadata such as coordinates (D9)

| Option | Index format | Cost | Results |
|---|---|---|---|
| **A. None; join on `geonameid`** (recommended for M9) | unchanged | none | `concept_id` is the key into any GeoNames copy. Class, code and country are in `categories`. |
| B. Encode in categories (`lat:48.85`) | unchanged | category names grow by millions | Pollutes filters and sorting; rejected. |
| C. Generic per-concept attributes section (string key/value per concept) | **changed** (D4, R2.10) | Coordinates as text, about 26 bytes per concept with offsets: about 6 MiB for cities500 and 340 MiB for allCountries (+26% on 1,288 MiB). | A new `attributes` field on results, the same for every vocabulary. |
| D. Sidecar file beside the index (`<pointer>.attrs`) | unchanged | the same bytes, in a second file | Must follow the pointer swap and reload. Two files to keep in step. |

**Recommendation: A for M9.** Coordinates don't change matching, and a user can join in a few lines:

```python
with open("cities500.txt", encoding="utf-8", newline="") as f:
    rows = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
    coords = {r[0]: (float(r[4]), float(r[5])) for r in rows}   # geonameid -> (lat, lon)
```

If a metadata field is wanted, C is the general design (D9's "new field"). It is an index format change. The strict version rule (M4 question 4) already forces a rebuild every release, so the cost is design and validator work, not migration. It should be designed for every vocabulary (for UMLS, for example, a concept's preferred name), not for GeoNames alone.

## 5. Interfaces

**Rust** (next to `rrf.rs`, in a new `geonames.rs`):

```rust
pub struct GeoNamesOptions {
    pub languages: Option<BTreeSet<String>>,    // None = every language; default Some({"en"})
    pub untagged: bool,                          // V2 names with no language code; default true
    pub historic: bool,                          // default true
    pub colloquial: bool,                        // default true
    pub feature_classes: Option<BTreeSet<String>>, // "P", "A", "P.PPLC"
    pub countries: Option<BTreeSet<String>>,     // "FR", "US"
    pub min_population: u64,                     // class P only; default 0
}
pub fn load_geonames(main: impl BufRead, alternate_names: Option<impl BufRead>,
                     options: BuildOptions, filter: &GeoNamesOptions) -> Result<ConceptStore, GeoNamesError>;
pub fn load_geonames_files(main: &Path, alternate_names: Option<&Path>,
                           options: BuildOptions, filter: &GeoNamesOptions) -> Result<ConceptStore, GeoNamesFileError>;
```

Errors follow `RrfError` and `RrfFileError`: file, line and kind only, never row text (R12.2). The main file is read first. V2 rows are kept only for places kept from the main file, using a `HashSet<u32>` of IDs; lookups only, so output order can't depend on it (R8.6). Plain `.txt` only: no zip reading in the library, and no new dependency.

**Python:**

```python
from speed_metal_oxide import Extractor, Source, Vocabulary, build_geonames_index

build_geonames_index(
    "data/geonames/allCountries.txt", "geonames.smo",
    alternate_names="data/geonames/alternateNamesV2.txt",
    feature_classes=["P", "A"], min_population=1000,
)                                                    # source_name defaults to "geonames"
geo = Vocabulary.open("geonames.smo")                # geo.source_name == "geonames"
small = Vocabulary.from_geonames("data/geonames/cities500.txt")  # in memory, no V2 file
extractor = Extractor([Source(umls, "umls", threshold=0.7),
                       Source(geo, threshold=1.0, accepted_categories=["P", "A"])],
                      cross_source="length")
```

- **Signatures:** `from_geonames(main, alternate_names=None, *, languages=("en",), untagged=True, historic=True, colloquial=True, feature_classes=None, countries=None, min_population=0, lowercase=False, normalize_unicode=False)`. `build_geonames_index` takes the same arguments plus `output` and `source_name="geonames"`.
- **GIL and errors:** both release the GIL and raise `OSError` and `ValueError` as the RRF functions do.
- **`Matcher.from_geonames`:** only if you want symmetry with `Matcher.from_rrf`. A one-source `Extractor` covers it.

**CLI:**

```console
speed-metal-oxide build --geonames allCountries.txt --alternate-names alternateNamesV2.txt \
    --languages en --feature-classes P,A --min-population 1000 --output geonames.smo
```

- `--geonames` conflicts with `--mrconso`, `--mrsty` and `--language`.
- The GeoNames flags require `--geonames`: `--alternate-names`, `--languages` (`*` for all), `--no-untagged`, `--no-historic`, `--no-colloquial`, `--feature-classes`, `--countries`, and `--min-population`.
- `--source-name` defaults to `geonames`.
- One `build` command keeps `info` and `validate` unchanged. A separate `build-geonames` subcommand is the alternative.

**Config:**

```toml
[[source]]
type = "geonames"                 # name defaults to "geonames"
path = "data/geonames/cities500.txt"
alternate_names = "data/geonames/alternateNamesV2.txt"   # optional
languages = ["en"]
feature_classes = ["P", "A"]
min_population = 0
threshold = 1.0
accepted_categories = ["P"]       # plus every other per-source key, as for type = "rrf"
```

Loading from text at every run suits cities files. Reading the 787 MB V2 file each time doesn't, so the documentation should point to `build` plus `type = "index"` for anything larger than cities500.

**Default source name.** `geonames` for both build entry points and for `type = "geonames"`. An in-memory `Vocabulary.from_geonames` has no stored name, like `from_rrf`, so the user names its `Source` (open question 9).

## 6. Getting the data

`tools/geonames/fetch.py`, standard library only, like `tools/medmentions/fetch.py`:
- **Default:** `cities15000.zip`, `cities500.zip`, `readme.txt` and `featureCodes_en.txt`.
- **`--alternate-names`:** adds `alternateNamesV2.zip` (205 MB).
- **`--all`:** adds `allCountries.zip` (423 MB).
- **Unpacking:** with `zipfile`, into git-ignored `tools/geonames/data/`.

**Checking.** GeoNames regenerates its dump daily and keeps no dated archive, so a pinned SHA-256 fails the next day. Two modes:
- **Snapshot (CI and anything reproducible):** cities15000, cities500 and the V2 rows for cities500's places, as assets of a release of this repo, with sizes and SHA-256 in `sources.json` (D6 already allows a release asset for MedMentions). CC BY 4.0 allows this with attribution and a note that the V2 file was filtered.
- **Live (local, full GeoNames):** downloads from `download.geonames.org`, then writes `data/manifest.json` with the date, sizes and SHA-256 of what it got. Benchmark reports print the manifest.

**Attribution.** The tool README, every benchmark report and the user documentation for the loader carry: "Contains data from GeoNames (https://www.geonames.org), licensed CC BY 4.0." A user who distributes an index built from GeoNames must attribute it too; the documentation says so.

**Test fixtures: synthetic only (recommended).** CC BY would allow a small real extract, but synthetic files avoid attribution notices inside an MIT repo, match D5's practice, and can hold every edge case on purpose:
- a comma inside a V2 name;
- an empty `asciiname`;
- code, link and postal rows;
- a non-Latin name that normalizes to nothing;
- `en-US`;
- a V2 row for an ID that is not in the main file;
- a 20-column row.

The IDs are integers, so fixtures use `9000001`–`9999999`, the numeric form of AGENTS.md's made-up range (open question 7). A test marked `#[ignore]` runs against real files when `SMO_GEONAMES_DIR` is set, as `SMO_UMLS_DIR` does for UMLS.

## 7. The speed benchmark (R5.4)

**Text.**

| Text | License | Places | Role |
|---|---|---|---|
| **GeoVirus** (chosen), 229 Wikinews articles, 385k characters, pinned commit and SHA-256 | GPL-3.0 repository, Wikinews text; downloaded, not committed | dense, real, annotated | Real place-dense text |
| MedMentions (already fetched) | CC0 | rare, collision-dense (§1) | The clinical case: the cost and noise of a GeoNames source next to UMLS |
| **Synthetic text from GeoNames names** (chosen), generated offline with a fixed seed (as `retrieval-eval` does) | GeoNames attribution only | as dense as wanted | Place-dense text, stress and scaling |
| ~~Wikipedia articles, pinned by revision ID~~ | CC BY-SA 4.0 | dense, real | Dropped by the maintainer (Q12): a network fetcher, a User-Agent contact and pinned revisions, for unlabeled text only |
| ~~Project Gutenberg travel books~~ | public domain in the US | dense, old spellings | Not used: still a download, and Gutenberg limits automated downloads |

**Vocabularies:** cities15000, cities500 with V2 English names (the CI pair), allCountries P and A with V2 English names, and allCountries `name` + `asciiname`. That spans 39k to 10.2M terms, comparable with M8's synthetic 100k–10M.

**Measures:**
- documents/s and MB/s on one thread;
- p50 and p99 per document;
- open (trusted and validated);
- build time, peak memory and file size (R7.2);
- thread scaling;
- match-group sizes;
- thresholds 1.0, 0.9 and 0.8 (Jaccard).

**What "fast" means without QuickUMLS:**
1. Faster than flashgeotext at threshold 1.0, on the same names and text (§8).
2. Throughput within a stated factor of M8's synthetic vocabulary of the same term count, which shows GeoNames has no hidden cost such as large groups.
3. The added cost of a GeoNames source in a UMLS extractor on MedMentions, as a percentage.

Concrete targets stay open, as for R5.1.

A first look, with the CLI as is (1,000 MedMentions abstracts, 1.59M characters, one thread, warm cache after one untimed run, Jaccard, other options default; times include start-up and JSON output):

| Vocabulary | Terms | t = 1.0: s (docs/s) | groups | t = 0.8: s (docs/s) | groups | largest group (entries) |
|---|---:|---:|---:|---:|---:|---:|
| cities15000 | 39,190 | 4.1 (244) | 330 | 4.6 (217) | 447 | 5 |
| cities500 | 244,554 | 4.3 (233) | 1,208 | 5.5 (182) | 1,714 | 25 |
| cities500 + V2 en | 417,310 | 4.5 (222) | 1,516 | 6.1 (164) | 2,296 | 36 |
| allCountries P and A + V2 en | 5,296,918 | 5.4 (185) | 6,858 | 9.9 (101) | 9,011 | 241 |
| allCountries names | 10,180,062 | 5.7 (175) | 7,496 | 15.7 (64) | 9,853 | 273 |
| allCountries + column | 18,372,265 | 6.8 (147) | 15,167 | 26.0 (38) | 18,444 | 396 |

- **Speed is in line with M8.** M8 matched MedMentions abstracts at 126 documents/s on 1M synthetic terms and 68–70 on 10M (Jaccard 0.7, a faster desktop). At threshold 1.0, vocabulary size costs little.
- **The output is the problem, not the speed.** allCountries gives 7.5–15 groups per abstract in biomedical text, nearly all of them common words (§1).

**Tool.** A new `tools/geonames/` for fetching, text preparation and the flashgeotext comparison (Python). `tools/retrieval-eval` gains a generic `--text DIR` input so its `build`, `large`, `threads` and `cold` commands run on GeoNames indexes and other text unchanged. (Deferred: the M9 task leaves `tools/retrieval-eval` alone.) No second Rust harness.

**GitHub Actions (R5.6), later:**
- **Data:** the snapshot is an estimated 20–40 MB zipped, cached by hash; the cities500 build takes 2 s and 230 MiB.
- **Run time:** matching a few hundred documents per configuration, a few minutes in all, with Speed Metal Oxide and flashgeotext on the same runner.
- **What stays off CI:** full allCountries (8.5 GiB peak, 3 minutes here). It doesn't fit a standard private-repository runner (about 7 GB of RAM at last check; verify), so it stays in R7's long-running tests, run by hand.

## 8. flashgeotext comparison (R5.5)

Facts, from the released package (0.5.5, 2025-01-21, read locally):
- **License and Python:** MIT, Python ≥ 3.10.
- **Dependencies:** `flashtext` 2.7 (MIT, last released 2018), `pydantic` 2 and `loguru`.
- **Demo data:** 22,194 city keys with 63k synonyms, and 140 countries. Its README credits GeoNames (CC BY 3.0) but doesn't name the file.
- **Installation:** in a tool environment only, never as a project dependency. A pinned `tools/geonames/requirements-flashgeotext.txt` with hashes, run with `uv run --with-requirements`.

| | flashgeotext | Speed Metal Oxide at threshold 1.0 |
|---|---|---|
| Algorithm | flashtext trie: leftmost, longest, non-overlapping keyword match | token windows (≤ `window` tokens), CPMerge, similarity = 1.0 on occurrence-numbered trigrams (in effect, equality of normalized strings) |
| Word boundaries | only ASCII letters, digits and `_` are word characters unless a script is set (`LookupData(script="latin")`) | Unicode word segmentation (UAX #29) |
| Case | case-sensitive by default; insensitive mode lowercases the text, which can shift offsets for a few characters | case-sensitive index; all-uppercase spans are lowercased (reference §4) |
| Names | whatever `LookupData` holds | the loader's terms |
| Ambiguity | one keyword → one key (the last added wins) | every concept with that term |
| Span rules | none | min length 3, window 5 (1.3% of allCountries names have more than 5 words), stopword and syntax rules, `stop_at_invalid_middle` |
| Output | per lookup, per key: count and `(start, end)` character spans | groups with character offsets |

**Fair comparison.**
- **Same names:** load the terms our loader produced into `LookupData(name="geonames", data={geonameid: [terms]}, script="latin")`. Its `validate()` would want each key among its own names, but `add()` doesn't call it.
- **Agreement, by span:** report the matched `(start, end)` sets of both tools, their overlap, and a sample of differences classified as boundary, punctuation inside a name, window, minimum length, all-caps or span rules. Concepts can't be compared, because flashgeotext keeps one per keyword.
- **Speed:** build time and documents/s in one Python process each, on the same text and runner.
- **Demo data:** optionally, flashgeotext on its own demo data as a third row, labeled as different names.

## 9. Several sources

**Suggested GeoNames source settings** next to UMLS:
- `threshold=1.0` (or 0.9), Jaccard.
- `window=5`.
- `min_match_length=3`.
- `accepted_categories=["P", "A"]` when the index has every class.
- `keep_uppercase=False`.

Fuzzy matching of place names at 0.7–0.8 against millions of names mostly finds other words.

**Overlaps, measured.** Over 1,000 MedMentions abstracts, 84% of the distinct spans matched by cities500 (with V2 English names, threshold 1.0) overlap a gold UMLS mention. Of those, 26% overlap a mention of type T083 (Geographic Area): real places that UMLS has too ("China", "India"). The rest overlap T170 (Intellectual Product), T073 (Manufactured Object), T093 (Health Care Related Organization, for example "Hospital") and others. In clinical text, most GeoNames matches compete with UMLS for the same span.

**Recommended cross-source setting for UMLS + GeoNames: `cross_source="length"`, UMLS listed first.**
- The longer span wins: "Lyme disease" (UMLS) over "Lyme" (a town), and "West Nile virus" over "West Nile".
- Equal spans go to the higher similarity, then the earlier source. "Ebola" (a river in GeoNames, class H, and a UMLS concept) goes to UMLS, unless the UMLS match was fuzzy and the GeoNames match exact.
- `source_order` would drop every place UMLS also matches, even a longer place name.
- Keep the extractor's default at `None` (M5). Recommend `length` in the documentation and examples.
- With spaCy (M6), POS rules stop sentence-initial "The" and "This" (DET). Without spaCy, the benchmark's exclude list handles them; users can do the same with stopwords that include the capitalized forms.

## 10. Smallest useful version

| Part | Minimum (first release) | Deferred | Cost of deferring |
|---|---|---|---|
| Loader | main table: `name`, `asciiname`, filters, categories | V2 alternate names and language filter | No English exonyms that `name` lacks (for example "Cologne" for Köln) and no historic or colloquial names. cities500 has 244,554 terms instead of 417,310. |
| Entry points | Python `from_geonames`, `build_geonames_index`; CLI `build --geonames`; config `type = "geonames"` | `Matcher.from_geonames` | none |
| Data | fetch tool, synthetic fixtures | release-asset snapshot | the CI benchmark waits |
| Benchmark | cities500 and allCountries names on GeoVirus, MedMentions and synthetic text, run by hand; R7.2 build numbers | CI job, flashgeotext | R5.5 and R5.6 for GeoNames slip |
| Metadata | none | attributes section (§4, C) | users join on `geonameid` |

The minimum is one loader of about the size of `rrf.rs`, plus entry points that mirror the RRF ones. Nothing else in the core changes.

---

## Open questions for the maintainer

Answered on 2026-12-09; see [Maintainer's answers](#maintainers-answers-2026-12-09). Kept here for the record.

1. **Alternate names:** V2 file only, never the `alternatenames` column (recommended), or the column as an opt-in? *Deferred with the V2 follow-up.*
2. **Default languages:** English plus untagged names (recommended), English only, or every language? *Deferred with the V2 follow-up.*
3. **Categories:** *Answered: `P`, `P.PPLC` and the bare country code `FR`, following GeoNames' own notation.*
4. **Population filter:** class P only. *Answered: as recommended.*
5. **Normalization defaults:** case-sensitive, no folding. *Answered: as recommended.*
6. **Metadata:** none in M9. *Answered: none; a general attributes section is a later decision.*
7. **Fixture IDs:** numeric `9000001`–`9999999`. *Answered: as recommended.*
8. **Data snapshot** as a release asset for CI. *Deferred with the CI benchmark; M9 uses live downloads with a recorded manifest.*
9. **Source names:** `geonames` by default, in-memory vocabularies unnamed. *Answered: as recommended.*
10. **CLI shape:** `build --geonames`. *Answered: as recommended.*
11. **Exclude list:** *Answered: a list kept by the benchmark only; no loader option and no core change in M9.*
12. **Benchmark text:** pinned Wikipedia revisions were recommended. *Answered: no Wikipedia; GeoVirus (pinned download), MedMentions and synthetic text generated offline.*
13. **Scope:** *Answered: the minimum in §10 first.*

## What M9's task file should contain

Scoped to the smallest version (§10), as decided.

**Steps**
1. `crates/core/src/geonames.rs`: `GeoNamesOptions` (`feature_classes`, `countries`, `min_population`), `load_geonames(main, options, filter)` and `load_geonames_files(main, options, filter)`, their error types, exported from `lib.rs`. Terms: `name` (preferred, added first) and `asciiname`. Categories: `P`, `P.PPLC`, `FR`. Skip names that are empty after normalization. `BuildOptions::language` is `""`. The alternate-names argument comes with the V2 follow-up.
2. Python: `Vocabulary.from_geonames` and `build_geonames_index` (GIL released), stubs in `_core.pyi`, stubtest passing.
3. CLI: `build --geonames` with `--feature-classes`, `--countries` and `--min-population`, and its conflicts; `type = "geonames"` in `config.rs`, with the same unknown-key and wrong-type checks as `rrf`; default source name `geonames`.
4. `tools/geonames/`: `fetch.py` (live download of `cities15000`, `cities500`, `readme.txt`, `featureCodes_en.txt`, and `allCountries` with `--all`; writes a manifest of dates, sizes and SHA-256; GeoVirus from a pinned commit, checked against a pinned SHA-256), an offline generator of synthetic place-dense text, the benchmark's exclude list and match filter, and a README with attribution.
5. `tools/retrieval-eval`: a generic `--text DIR` input.
6. Measurements by hand: R7.2 builds and the throughput table in §7, on cities15000, cities500 and allCountries (`name` + `asciiname`), with GeoVirus, MedMentions and synthetic text.
7. Notes in `docs/notes/M9-geonames.md`.

**Tests**
- Synthetic fixtures (IDs `9000001`–`9999999`) for: an empty `asciiname`, a name that normalizes to nothing, a 20-column row, a non-numeric ID. Each filter alone and combined; `min_population` leaves class A alone. Category strings. Preferred flag = `name` only. Errors give file and line only, with no row text (R12.2).
- The same vocabulary built in memory and from a file gives identical matches. Two builds give identical bytes (R8.6).
- CLI: `build --geonames` then `match --index` equals config `type = "geonames"` equals Python `Vocabulary.from_geonames`.
- Ignored test on real files with `SMO_GEONAMES_DIR`: row and term counts against the tool's own count.

**Measurements**
- Build table (§1) for the three vocabularies.
- Throughput table (§7), and match counts with and without the exclude filter.
- Group-size distribution.

**Allowed dependencies**
- None new in the core, the bindings or the CLI.
- Tools: Python standard library.

**Out of scope**
- The alternate-names file (V2), language filters and historic or colloquial switches.
- An exclude option in the loader or the core.
- flashgeotext (R5.5) and the CI benchmark (R5.6), with its data snapshot.
- A metadata field or any index format change.
- Matching or retrieval changes (D13).
- Reading zip files in the library.
- The admin hierarchy and admin names (admin1/admin2 files).
- spaCy (M6).
- SKOS.
- QuickUMLS on GeoNames (backlog).
- Committing any GeoNames data.
- Changes to `requirements.md` or `decisions.md`.
