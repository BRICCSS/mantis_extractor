# Design decisions

A running log of design questions. Each entry stays **Open** until the maintainer decides, then gets a date and the outcome. Settled requirements are in [requirements.md](requirements.md).

Agents: do not change the status of a decision. If your work turns up evidence for an open decision, write it down in the task's notes section or a file under `docs/notes/`, and leave the decision to the maintainer.

| ID | Topic | Status |
|---|---|---|
| D1 | Multiple vocabularies: one extractor or several | Decided 2026-12-07: B, one extractor with several sources; details settled 2026-12-08 in M5 |
| D2 | Tokenization without spaCy | Decided 2026-12-08: B, the built-in `unicode-segmentation` tokenizer |
| D3 | Features and similarity measures | Open (all four QuickUMLS measures are kept, R8.8) |
| D4 | Index file format and Rust crates | Decided 2026-12-08: own layout, memory-mapped with `memmap2`; `u32` IDs, `u64` offsets; validate once, then trust |
| D5 | Can UMLS Category 0 content be redistributed? | Open, maintainer to ask NLM. Decided 2026-12-11: results may name CUIs and semantic types. Decided 2026-12-20: NLM's public training sample may be redistributed |
| D6 | Public evaluation corpus | Decided 2026-12-05: MedMentions |
| D7 | Extra vocabularies and formats | Decided 2026-12-05: GeoNames first; SKOS/AGROVOC later |
| D8 | Free-threaded Python | Open |
| D9 | A vocabulary-neutral replacement for semantic types | Decided 2026-12-06: `categories`, with `semtypes` as an alias |
| D10 | Type stubs | Open; starting point below |
| D11 | Supply-chain security | Open; baseline below |
| D12 | Intentional deviations from QuickUMLS | Decided 2026-12-07 (from the M3 comparison) |
| D13 | Candidate retrieval algorithm | Decided 2026-12-09: CPMerge is the only retriever; Faerie was benchmarked and removed |
| D14 | Source-agnostic index input | Decided 2026-12-10: one delimited-text input path for every source, RRF included as a built-in mapping (R9.4); the `csv` crate (R9.5); user-written TOML mappings using column values as they are (R9.6); GeoNames as the worked example (R9.8). Exact keys and API names left to the design proposal |
| D15 | Running benchmarks in GitHub Actions (R5.6) | Open, deferred until after the first release (2026-12-11); options A–C and a recommendation below |

---

## D1. Multiple vocabularies: one extractor or several?

**Status:** Decided 2026-12-07: B. One extractor holds several sources; this is the primary, most efficient path. Users may still create one extractor per source (A is B with one source), including as separate spaCy pipeline components, but that is their choice and not the design target. The details were settled on 2026-12-08 and built in M5 ([tasks/M5-several-sources.md](tasks/M5-several-sources.md), [notes/M5-several-sources.md](notes/M5-several-sources.md)).

- **A.** Separate extractor instances, one per vocabulary.
- **B.** One extractor holding several sources.

How B is built:
- **Sources.** A source is a `Vocabulary` (one index, built in memory or opened from its own file) plus its own matching settings, fixed when the extractor is built: threshold, similarity measure, window, minimum length, overlapping criteria, accepted categories and `keep_uppercase`. Normalization is fixed in each index (R8.4). Vocabularies can be shared by several sources and extractors; one `reload` updates all of them.
- **Extractor settings.** The tokenizer, the span rules (stopwords, negations, valid punctuation, `stop_at_invalid_middle`) and cross-source resolution belong to the extractor. **Span rules are not per source** (decided 2026-12-08; this narrows the earlier plan of per-source stopwords). `best_match` and `ignore_syntax` stay per call (R8.8).
- **One pass.** Text is tokenized and its spans generated once, with the largest window and the smallest minimum length among the sources; each source matches only the spans its own limits accept, so it gets exactly what it would get alone.
- **IDs.** `concept_id` stays the bare ID. Each match also carries `source` and `qualified_id` (`"{source}:{concept_id}"`, for example `umls:C0011849`). Names use `A-Z a-z 0-9 _ - .`, no colon; names equal ignoring case are duplicates. A source without a name takes the one stored in its index. Names are fixed when the extractor is built.
- **Groups and overlaps.** One group per (span, source). Overlaps are resolved within each source by default, and results are concatenated in source order. Cross-source resolution is optional: `score` (all sources must share a measure), `length` or `source_order`; ties go to the earlier source, then the earlier span.
- **Empty extractor.** Not an error: it matches nothing. Python warns with a `UserWarning`; the CLI warns on stderr.
- **Retrieval.** The retrieval algorithm (D13) is chosen per `Vocabulary`.
- A is B with one source: `Matcher` runs as a one-source extractor.

Why: one pass over the text, one result list, no user-side merging. Per-source settings avoid one global threshold that suits neither fuzzy symptom terms nor exact device codes. Separate index files keep licensing (UMLS vs. open vocabularies) and rebuilds independent.

Still open: whether merging indexes, or sharing query trigrams across sources, buys anything. M5 measured the shared front end at a 2–5% saving with four sources; retrieval is nearly all of the per-source cost. A merged index must never be the default, because it would mix licenses in one file.

---

## D2. Tokenization without spaCy

**Status:** Decided 2026-12-08: option B, the built-in `SimpleTokenizer` on the `unicode-segmentation` crate (UAX #29). It replaces the provisional choice of A from 2026-12-07. Evidence: [notes/M3.5-tokenizer-evidence.md](notes/M3.5-tokenizer-evidence.md).

Why B:
- **It matched or beat A on every M3.5 measure.**
  - 98.59% of spaCy's tokens reproduced exactly; A reproduced 95.76% (Whitespace) and 97.80% (Bert).
  - 100% of gold mentions fall on token boundaries.
  - 98.27% of match groups are equal to spaCy's with syntax rules on.
  - It is 3–7 times faster.
- **It costs nothing.** It is already in the core.
- **It is widely adopted.** As of December 2026, `unicode-segmentation` has about 757 million crates.io downloads and 2,538 dependent crates.
- **The Rust-only path is not the main product (R3.6).** spaCy users bring their own tokens, so the cheapest adequate tokenizer is the right one.

Ruled out:
- **A, Hugging Face `tokenizers`:** it can be built as pure Rust, but it adds 84 crates for a slightly worse result. That maintenance isn't worth it.

Possible later work:
- **C, our own rules on top of B,** only if a user who matches without spaCy needs closer agreement with spaCy. M3.5's questions 2 and 4 (a substitute for POS rules; whether to aim at spaCy's segmentation or at gold mentions) would need answers first.

The tokenizer must supply the fields the span rules use (punctuation, bracket, number and space flags), because the library gives offsets only. POS tags stay absent without spaCy (R8.2).

Settled: with spaCy, use spaCy's tokens and offsets. Without spaCy, use a Rust tokenizer that reports offsets into the original text (R8.1).

Candidates:
- **A. Hugging Face `tokenizers` crate, pre-tokenizers only.** Offsets included. Defaults pull in C/C++ (`onig`, `esaxx_fast`); use `default-features = false` with `fancy-regex` to stay pure Rust. Large for the small part we'd use.
- **B. `unicode-segmentation` crate (Unicode word boundaries, UAX #29).** Small, pure Rust; gives byte offsets.
- **C. Our own small tokenizer**, tuned to clinical text and close to spaCy's defaults where that matters.

Approach: the tokenizer sits behind a small Rust trait so it can be swapped. spaCy's tokens come in through the same interface. Compare candidates on clinical text against spaCy's tokens before choosing.

Offsets: suggest bytes inside Rust and characters (Python string indices) in the Python API, converted at the boundary.

---

## D3. Features and similarity measures

**Status:** Open. All four QuickUMLS measures (Jaccard, cosine, dice, overlap) are kept (R8.8).

Decided 2026-12-06: the reported overlap similarity keeps QuickUMLS's behavior, the raw intersection count, which can exceed 1 (reference §3 and §8, item 3). Retrieval still uses the overlap ratio. This may be revisited later; any change must be documented as a deviation from QuickUMLS.

Questions: whether to add features beyond SimString-style character trigrams, how thresholds interact with per-source settings, and how this affects the Faerie vs. CPMerge benchmark (R5.2). The exact QuickUMLS/SimString behavior to match is in [reference/quickumls-behavior.md](reference/quickumls-behavior.md).

---

## D4. Index file format and Rust crates

**Status:** Decided 2026-12-08: our own file layout, memory-mapped with `memmap2`, with a `crc32fast` checksum in the header. Evidence is in [notes/M4a-index-format-evidence.md](notes/M4a-index-format-evidence.md). The policies for validation, hostile files and swapping are below.

Settled: prefer existing Rust crates; rebuild only (R2.9); an index format version separate from the library version (R2.10, M13); several processes can open the same index (R2.4); portable across platforms (R2.6); rebuild writes a new file and swaps it in (R2.11).

Decision:
- **Layout:** M4a's custom-mmap candidate.
  - A header records magic bytes, the index format version, the library version, body length and a CRC-32. It should also record build settings and source name.
  - Bytes 44–48 hold the index format version (`u32`). The magic and this field keep their place in every format; nothing else in the header is frozen.
  - The source name must be a valid extractor source name: nonempty, only `A-Z a-z 0-9 _ - .` (D1). A build with any other name fails before writing anything (decided 2026-12-08, after the M5 review). The file format is unchanged, and indexes built earlier with other names still open; an extractor asks for a name of its own for such a source.
  - A section table follows.
  - The sections are little-endian integer arrays and UTF-8 blobs, each aligned to 8 bytes.
  - Every read is bounds-checked. The only `unsafe` code is the mapping itself.
- **Optional filter sections** (added 2026-12-19 for M11; evidence in [notes/X3-prefix-signature.md](notes/X3-prefix-signature.md)).
  - An index can also hold the data of the prefix and signature filter (D13): for each trigram, the terms that contain it within their prefix, with the trigram's position and a 64-bit signature of the term.
  - It is written by default and can be left out at build time. A header flag records whether it is present. Results are the same either way.
  - On UMLS 2026AB it adds about 1.5 GiB (74%).
- **Index format version** (added 2026-12-22 for M13; design in [notes/M13-design-proposal.md](notes/M13-design-proposal.md)).
  - A whole number, separate from the library's `X.Y.Z`. The library version stays in the header as information only and is never compared.
  - A library opens the formats in its readable range (`OLDEST_READABLE_FORMAT..=INDEX_FORMAT_VERSION`) and gives a clear error for any other, saying whether to rebuild or to upgrade.
  - The format goes up when an existing index would fail to open or give different results: a change to the layout, to a field's meaning, to term normalization or gram generation, or to the Unicode data behind them. Any change to the golden body bytes counts.
  - Format 0 is the format every index built since 2026-12-21 already has. **Changed 2026-12-22 (maintainer):** the first release, 0.1.0, keeps format 0 instead of moving to format 1, so those indexes need no rebuild. The format goes up only when a later change requires it.
- **Crates:** `memmap2` for mapping and `crc32fast` for the checksum. No serialization or database crate.
- **Term IDs are `u32`.**
  - This applies to posting lists in memory and on disk. It halves posting memory compared with `usize`.
  - One index can hold at most 4,294,967,295 distinct normalized terms.
  - The build checks the limit and returns an error, not a panic. The user documentation states the limit.
  - The limit is unlikely to be reached: M4a's largest test vocabulary (8,319,383 terms) is about 0.2% of it.
  - This answers the M8a TODO ([notes/M8a-core-cpmerge.md](notes/M8a-core-cpmerge.md), question 1).
- **Concept and category IDs follow the M4a prototype.**
  - Category IDs are `u32`.
  - Concept IDs are packed with the preferred flag into one `u32` per term-to-concept link (`concept << 1 | preferred`). That leaves 31 bits, so one index can hold at most 2,147,483,648 distinct concepts.
  - Both limits are far above any vocabulary we know of. UMLS has a few million concepts and about 130 semantic types.
- **Every narrowing is checked.**
  - The M4a prototype converts to `u32` with unchecked casts, which wrap silently past the limit.
  - M4 must use checked conversions, and the build must return an error when any limit is exceeded.
- **Offsets are `u64`.**
  - Every position into an array or string blob in the index file is `u64`. No section is limited to 4 G entries or 4 GiB.
  - M4a's prototype used `u32` offsets. At 10M terms its postings used about a tenth of that range: enough for real UMLS, but not for every future vocabulary.
  - Cost: the per-term and per-concept offset arrays double in size. Estimated at a few percent of the file at 10M terms; not measured.
- **Ruled out:**
  - `postcard` loads the whole index into private memory: about 3.3 GB per process at 10M terms (R2.4, D1).
  - `redb` queries about 20× slower at 10M terms and keeps a private cache of 1.3–1.7 GB per process. One damaged file made its default open panic.
  - `rkyv` is still before 1.0, and some Cargo features change its file format. Its default 32-bit pointers fail past 2 GiB. Its trusting open is `unsafe` and crashed on damaged files.
  - `fst` is mature, but has had no release since 2021. It saved almost nothing for the gram dictionary (14k–24k distinct grams).
  - `bincode`: its team stopped development permanently in 2025 ([RUSTSEC-2025-0141](https://rustsec.org/advisories/RUSTSEC-2025-0141)).

Why:
- **Adoption.** As of December 2026, `memmap2` has about 476 million crates.io downloads and 2,838 dependent crates, including Polars, ripgrep and gitoxide. It has four crates.io owners; each of the other candidates has one. Its GitHub repository has fewer stars (668) than rkyv (4,411) or redb (5,119), so downloads and dependents are the better measure of use.
- **Speed and resources.**
  - The mapped formats used about 5 MB of private memory per process. Several processes and sources share the file pages.
  - Their query speed matched an in-memory index.
  - The trusting open of this layout stayed memory-safe on damaged files.
- **Maintenance.**
  - Indexes are rebuilt, not migrated (R2.9, R2.10), so we decide when a format change forces a rebuild, not a dependency's release.
  - The cost is that we own the format, its validator and their tests. That was about 420 lines in the M4a prototype.

Replacing an open index on Windows (this corrects the earlier note here):
- M4a found that on NTFS, Rust's `std::fs::rename` and `remove_file` replace or delete a file that another process has mapped. The reader keeps serving the old version.
- The legacy Win32 `MoveFileExW` call fails with "access denied" while a reader has the file open. Python's `os.replace` uses that call.
- Filesystems without POSIX-semantics renames (FAT, exFAT, some network shares) were not tested.
- R2.11 was updated on 2026-12-08 to match. If the swap fails, the build reports a clear error naming the file and the likely cause.

Policies, decided 2026-12-08:
1. **Validate once, then trust.**
   - A full check (CRC and structure) costs about 1 s at 10M terms. It runs:
     - when an index is built;
     - when a user validates a downloaded or copied index;
     - when an index is opened that has no record of a check.
   - The result is recorded, and later opens trust it: cheap header and bounds checks only.
   - Every read stays bounds-checked, so a trusted open is still memory-safe.
2. **Hostile files.** For a crafted file that passes the checksum, the guarantee is no panic and no out-of-bounds read; results may be wrong. Signed indexes are not required now. Revisit if indexes are shared between organizations.
3. **Swap mechanism.**
   - Each build writes a new, versioned data file.
   - It then replaces a small pointer file with `std::fs::rename`.
   - A running process picks up the new build only when asked (`reload`).
   - Old data files are removed by later builds.
4. **Python build helper.** The Python package builds and swaps indexes through the Rust code, so Python users never call `os.replace` on an index.

M4a's other next steps for M4 also apply:
- a test that compares spans across an index round trip;
- a check that no tie rule depends on term-ID order.

---

## D5. Can UMLS Category 0 content be redistributed?

**Status:** Open; the maintainer will ask NLM. Not legal advice. Reporting concepts in results decided 2026-12-11 (below).

Category 0 sources have no extra restrictions, but the general UMLS license terms still apply, and they limit redistributing the Metathesaurus or subsets of it. Until NLM answers, no UMLS files, indexes or vocabulary tables go in the repo.

**Decided 2026-12-11 (maintainer): results may name UMLS concepts.** Reporting on CUIs and semantic types is common practice; what the license rules out is redistributing UMLS as a knowledge base. So results, notes and tool output may include:
- CUIs and semantic-type codes and names, with counts and statistics;
- a CUI's preferred name next to its CUI in a results table.

Still not allowed: UMLS files, indexes built from them, and anything that would rebuild part of the knowledge base, such as tables of a CUI's terms or sources, or term lists. Tests still use synthetic fixtures. The question about Category 0 redistribution above stays open.

**Decided 2026-12-20 (maintainer): NLM's UMLS training sample may be redistributed.** NLM already distributes it publicly on its [training page](https://www.nlm.nih.gov/research/umls/new_users/online_learning/Meta_006.html). The repo and the Python package may include its rows and an index built from them (M12). The rules above still apply to all other UMLS content.

Alternatives with no licensing question:
- **Synthetic RRF files:** made-up concepts in the MRCONSO/MRSTY layout. Use these for unit tests.
- **RxNorm Current Prescribable Content:** public domain, same RRF format, includes semantic types (`RXNSTY.RRF`).

---

## D6. Public evaluation corpus

**Status:** Decided 2026-12-05.

- **Corpus:** MedMentions (CC0): 4,392 PubMed titles and abstracts annotated with UMLS concepts, in PubTator format. Two annotation sets: `full` and `st21pv` (21 semantic types; the one most papers report). The source repo is archived and read-only.
- **Fetching:** a separate download step pinned to a fixed commit, checked with SHA-256, into a git-ignored data folder. CI caches it. A copy may be kept as a release asset of this repo, and a few documents may be committed as test fixtures.
- **UMLS version:** MedMentions was annotated against UMLS 2017AA. Benchmarks use the newest UMLS release that works. Map each gold CUI forward with UMLS's change-history files (for example `MRCUI.RRF`): keep unchanged CUIs, follow merges, set aside splits and deletions with no clear successor. Recheck semantic types against the current MRSTY. Report how many mentions were changed or set aside. Fall back to an older release if the loss is too large.
- **Scoring:** exact span + CUI, overlapping span + CUI, and CUI-per-document, reported separately.
- **Fair comparison:** same UMLS release, same semantic-type filter, same thresholds, same GitHub Actions runner (R5.6). QuickUMLS runs from a pinned environment.

---

## D7. Extra vocabularies and formats

**Status:** Decided 2026-12-05.

- **GeoNames** (tab-separated text, CC BY 4.0): first non-clinical, non-RRF vocabulary and a speed benchmark. First-release target. It was first allowed to be cut if it proved too complicated; **revised 2026-12-10:** the worked example (R9.8) and the speed benchmark both ship in the first release and can't be cut.
- **flashgeotext** (Python, exact Aho-Corasick matching over GeoNames names): lower-priority comparison in the GeoNames benchmark.
- **SKOS with AGROVOC:** later work; may move up.
- **QuickUMLS on GeoNames converted to RRF:** backlog, lowest priority.
- Other later candidates: Library of Congress Subject Headings (SKOS), RxNorm (RRF), simple TSV/CSV, OBO ontologies.
- **Revised 2026-12-10 (D14):** every vocabulary here except UMLS RRF is read through the delimited-text input path, with no code of its own. Formats that aren't delimited text (SKOS, OBO) are converted by the user first. The GeoNames-specific loader built in M9 is removed before release.

---

## D8. Free-threaded Python

**Status:** Open. Free-threaded builds (3.13t, 3.14t) can't use abi3 today, so supporting them means extra wheels. Releasing the GIL (R2.7) already lets threads run matching in parallel.

---

## D9. A vocabulary-neutral replacement for semantic types

**Status:** Decided 2026-12-06.

medspaCy users rely on `ent._.semtypes`, a UMLS idea. Options considered: a general field (for example `categories`) that each loader fills, with `semtypes` kept as an alias for UMLS; a free-form metadata dictionary; or both.

Decision:
- Each concept has a list of category strings, filled by its loader (for UMLS, the TUIs from MRSTY). The general name is `categories`; `semtypes` is an alias that returns the same value. The same applies to the filter option: `accepted_categories`, with `accepted_semtypes` as an alias.
- Python results are a typed class with general fields (`concept_id`, `categories` and so on), plus `to_dict()` returning QuickUMLS's keys (`cui`, `semtypes`, …) for migration.
- No vocabulary-specific metadata dictionary yet. Add one as a new field when a vocabulary needs it (for example GeoNames coordinates), without changing the existing fields.
- Core code keeps general names and does not hard-code UMLS-specific names into general types.

---

## D10. Type stubs

**Status:** Open. Starting point: keep the Python-facing API small, write `.pyi` stubs by hand, and run mypy's `stubtest` in CI so drift fails the build. Consider generating stubs (for example `pyo3-stub-gen`) if the API grows.

---

## D11. Supply-chain security

**Status:** Decided 2026-12-22 (maintainer), with M10's answers ([tasks/M10-release.md](tasks/M10-release.md), [notes/M10-release.md](notes/M10-release.md)). First used for 0.1.0.

- **Publishing:** PyPI trusted publishing from `release.yml`, in a `pypi` environment that needs the maintainer's approval, after the draft GitHub release has been checked. No API token. TestPyPI can be published to by hand, from the `testpypi` environment.
- **Attestations:** GitHub build provenance for every wheel and the sdist, and PyPI's PEP 740 attestations.
- **Auditing:** `cargo-deny` (advisories, licenses, sources and duplicate versions, rules in `deny.toml`) and `pip-audit` on the locked dependencies, in CI on every push and pull request. Dependabot opens weekly grouped updates for GitHub Actions, Cargo and uv.
- **Workflows:** GitHub Actions pinned by commit SHA, least-privilege permissions per job, and `persist-credentials: false`.
- **SBOM:** no separate one. Maturin puts a CycloneDX SBOM of the Rust dependencies in every wheel.
- **crates.io:** trusted publishing from `release.yml`'s `crates-io` job, after the approved `pypi` job (added 2026-12-22, after 0.1.0, which was published by hand).

---

## D12. Intentional deviations from QuickUMLS

**Status:** Decided 2026-12-07, after the M3 comparison ([notes/M3-comparison-harness.md](notes/M3-comparison-harness.md)).

R8.9 asks for results close to QuickUMLS, measured and explained. The M3 comparison found three behaviors where Mantis Extractor deliberately differs (items 1–3), the M7 benchmark found two more (items 4 and 5), and M10b changed the default threshold (item 6). Each must stay documented and covered by a test or a comparison-harness case.

1. **Tied synonyms.** When several terms of one concept have the same similarity, QuickUMLS keeps the one SimString returns first, which is not a specified order. We break ties deterministically: preferred first, then term text (R8.6). This can change which overlapping span survives when scores tie.
2. **Invalid middle tokens.** QuickUMLS's check that should stop a span at a disallowed middle token never fires (reference §5a, §8 item 4), so spans cross commas and similar tokens. We implement the intended rule: `stop_at_invalid_middle` is on by default. It can be turned off to reproduce QuickUMLS, and the comparison harness does so.
3. **Rescoring input.** QuickUMLS rescores the un-normalized query against a candidate that was retrieved after NFKD normalization, so some legitimate matches (composed accents, for example `éé`) are dropped. We compare normalized forms on both sides and keep those matches.
4. **Candidates exactly at the threshold.** (Added 2026-12-11, after M7; maintainer: document it, don't copy it.) QuickUMLS's SimString bounds the trigram overlap a candidate needs, for Jaccard, as `ceil(a × (|X| + |Y|) / (1 + a))` in floating point. When the exact bound is a whole number, rounding can push it one higher, and a candidate whose similarity equals the threshold is never retrieved. At 0.9 this happens for most sums of the two trigram counts that are multiples of 19, including 19, 38, 57 and 76 (for example 9 and 10, or 19 and 19), so it is common for short terms. At 0.8 it happens for a few sums from 63 up (terms of about 30 characters), and at 0.7 and 1.0 for none. We keep such candidates, as the threshold means (similarity at least the threshold), and offer no option to copy QuickUMLS here. On MedMentions at Jaccard 0.9 (M7), QuickUMLS returned 1 group whose top entry was exactly 0.9 and Mantis Extractor 953 (all English sources), or 1 and 1,419 (st21pv's sources); at 0.7 and 0.8 the counts agreed within 1.5%. Tests: `core_matcher.rs` and `test_matcher.py` (kept), `tools/compare/test_simstring_threshold.py` (dropped by SimString, run in the comparison environment).
5. **Entry order within a group.** (Added 2026-12-11, after M7; maintainer: an option, on by default.) QuickUMLS sorts a group's entries by similarity plus one for a preferred term (reference §6), so a preferred term at 0.75 comes before a non-preferred term at 1.0. Best match then ranks overlapping groups by their first entry's similarity (reference §7), so that weaker preferred term also decides which span survives. We sort by similarity first; the preferred flag only breaks ties, then concept ID and term as before. The option is `rank_by_similarity` (default `true`) on `MatchOptions` and `SourceOptions` in Rust, on `Matcher.match` and `Source` in Python, and in each source table of the spaCy component's config. It is not yet in the CLI or its config file, which use the default. Set it to `false` to reproduce QuickUMLS; the comparison harness and `tools/accuracy/run.py --compat` do. The best-match key stays the first entry's similarity under whichever order is in effect, so with the default it is the group's highest similarity. On MedMentions with UMLS 2026AB (M7a), exact F1 over all documents at Jaccard 0.7 rose from 17.8 to 24.5 (all English sources, st21pv filter), 21.9 to 30.4 (no filter) and 22.1 to 29.3 (st21pv's sources), with smaller gains at 0.8 and 0.9 and none at 1.0. That is more than M7's estimate from re-ranking saved groups (21.6, 28.0 and 26.5), which left best match out. Speed didn't change. Tests: `matcher.rs`, `core_matcher.rs`, `extractor_tests.rs`, and in Python `test_matcher.py`, `test_extractor.py` and `test_spacy_component.py`. Results: [tools/accuracy/results/medmentions-umls-2026AB.md](../tools/accuracy/results/medmentions-umls-2026AB.md).
6. **Default threshold 0.9.** (Added 2026-12-13, M10b; maintainer: raise it, let users lower it.) QuickUMLS defaults to Jaccard 0.7. Our default is 0.9, defined once as `DEFAULT_THRESHOLD` in the core and used by `MatchOptions`, `SourceOptions`, the CLI's `--threshold` and the TOML config. The Python signatures of `Matcher.match` and `Source`, and through `Source` the spaCy component, repeat the value, and a test checks that they agree with the core. The reasons:
   - **MIMIC-IV:** at 0.7, 16 of the 30 most frequent approximate matches over 2,000 notes were false positives (16,162 mentions), for example "There" as the insect genus *Therea*, 4,277 times. 0.9 removes 97% of those mentions.
   - **MedMentions:** with the default options, exact precision below similarity 0.9 is 1–12%, against 23–28% for exact matches, and exact F1 is highest or tied at 0.9 on every index and filter.
   - **Speed:** 0.9 is 6.6–9.6× faster per document than 0.7, measured on 2026-12-13 in X2 (additional optimizations were made after that).
   - **Literature:** several studies chose 0.9 deliberately.

   To reproduce QuickUMLS, set the threshold to 0.7. The comparison harnesses pass their thresholds explicitly. At 0.9, item 4 makes comparisons with QuickUMLS show more expected differences than at 0.7. Tests: `core_matcher.rs`, `cli.rs`, `test_matcher.py` and `test_spacy_component.py`. Evidence: [notes/M10b-default-threshold.md](notes/M10b-default-threshold.md); user guide: [guides/choosing-a-threshold.md](guides/choosing-a-threshold.md).

**CLI follow-up (decided 2026-12-11).** Single-source `match` will expose items 2 and 5 as independent flags so users can reproduce either behavior. Both default to `true`. In TOML, `stop_at_invalid_middle` belongs at the top level because all sources share candidate spans. Each `[[source]]` sets its own `rank_by_similarity` because entry ranking belongs to the source. The initial interface omits a combined `--compat` shortcut. [Follow-up task](tasks/M7b-cli-match-options.md)

The reported overlap score stays QuickUMLS's raw count (D3). The reference file records how QuickUMLS behaves; this entry records where we chose not to.

---

## D13. Candidate retrieval algorithm

**Status:** Decided 2026-12-09 (R5.2), after the M8 benchmark. CPMerge is the default and the only supported retriever. The Faerie-style retriever was removed after the benchmark; its last version, with the benchmark that compared them, is in commit `3477f16`. Evidence: [notes/M8-retrieval-and-performance.md](notes/M8-retrieval-and-performance.md).

**Amended 2026-12-19 (M11).** CPMerge is no longer the only retriever. When an index has filter data (D4), the prefix and signature filter serves Jaccard from 0.7, and Dice and Cosine from the equivalent thresholds (about 0.824 and 0.837). CPMerge serves Overlap, lower thresholds and indexes without the data. Both are exact and return the same candidates. Evidence: [notes/X3-prefix-signature.md](notes/X3-prefix-signature.md).

Why:
- **CPMerge was faster almost everywhere.** On a synthetic 100,000-term vocabulary, Faerie took 1.9–5.4 times CPMerge's time (geometric mean per text type) and was faster in 1 of 96 cells, by about 2%. On 10,000,000 terms it took 11–42 times as long and was never faster.
- **The gap grows with vocabulary size and with lower thresholds.** Faerie comes closest at threshold 1.0 and with Overlap, and falls furthest behind at thresholds 0.7–0.8 with Jaccard, Dice and Cosine.
- **Faerie has no memory advantage.** Open and matching memory are the same for both.
- **The condition for keeping a second retriever was not met.** It had to win clearly on some workload, and Faerie won on none.

Kept from the original decision:
- Retrieval stays behind the `CandidateRetriever` trait. Every retriever must be exact: for the same index, query, measure and threshold it returns CPMerge's candidate set.
- Results are defined by the per-span semantics in the reference, not by the algorithm.
- The index format (D4) does not change for retrieval, except for the optional filter sections (M11).
- The algorithm is chosen per `Vocabulary` (D1).

Possible later work: a new retriever would need to beat CPMerge on the M8 benchmark (`tools/retrieval-eval`) on a stated workload before it is added.

---

## D14. Source-agnostic index input

**Status:** Decided 2026-12-10: the principle (R9.4), the formats (R9.5), the mapping rule (R9.6) and what's out (R9.7). Details still **Open**, listed below. Brief: [tasks/M9a-source-agnostic-input-brief.md](tasks/M9a-source-agnostic-input-brief.md).

Decided:
- **No source gets its own input code.** No source gets its own Rust or Python code, CLI arguments or config type. UMLS RRF (R9.1) is read through a built-in mapping and keeps its shorthands (answer 1 below).
- **Why:** code per source doesn't generalize. Each vocabulary in D7 (GeoNames, SKOS/AGROVOC, LCSH, RxNorm, OBO, TSV) would bring its own loader, flags, bindings and tests, and the project can't be useful at scale that way.
- **Formats: delimited UTF-8 text, as the `csv` crate reads it with the exposed options** (R9.5).
  - The maintainer chose this boundary, so the `csv` crate is accepted as a core dependency.
  - Version 1.4.0 at the time; pure Rust, with no C code; MIT or Unlicense. Its dependencies are `csv-core`, `itoa`, `ryu` and `serde_core`.
- **Mappings use column values as they are** (R9.6): no transformations. Splitting a list inside one field, such as LOINC's `RELATEDNAMES2`, counts as a transformation and is left to the user.
- **One interface for everyone.** Rust, Python, the CLI and the config read files with the same parser and support the same mappings.
- **Not supported:** other encodings, multi-byte delimiters, compressed files, formats that aren't delimited text (R9.7). A UTF-8 byte-order mark at the start of a file is ignored.
- **GeoNames is the worked example** of setting up a source and its column mapping (R9.8), in the documentation, for the CLI, the config and Python, run in CI on the synthetic fixture.
- **M9's GeoNames-specific code is removed before the first release:** `crates/core/src/geonames.rs` and its exports, `build --geonames` with `--feature-classes`, `--countries` and `--min-population`, and config `type = "geonames"`. The synthetic GeoNames fixture can stay as test data.

**The directions first weighed** (brief, 2026-12-10):
- **B, a mapping, is the shape chosen.** It stays small because only delimited text is in scope and values are used as they are.
- **A, one neutral format, is no longer separate.** A neutral TSV with concept ID, term, preferred flag and categories is just one mapping, which the project may document or build in.
- **C, the core's `ConceptStoreBuilder` exposed to Python, is set aside.** It would give Python users a way to load data that CLI and config users don't have, against the one-interface rule. Reopen only if the maintainer decides otherwise.

**Sources the design must handle** (maintainer, 2026-12-10): UMLS (RRF), RxNorm (RRF), OMOP vocabularies (CSV), LOINC (CSV), and pipe-delimited text such as GUDID. GeoNames (TSV) stays the test case from M9. The brief has a table mapping each one.

**Answered 2026-12-10** (the brief's questions):
1. **RRF becomes a built-in mapping.** One input code path. `--mrconso`/`--mrsty` and `from_rrf` stay as shorthands, and a test shows RRF indexes are byte-identical to the current loader's (the golden body CRC). RxNorm is the same mapping with `RXNCONSO.RRF` and `RXNSTY.RRF` (corrected 2026-12-10: RxNorm has semantic types).
2. **No example mappings other than GeoNames in the first release.** Others are added only after being checked against the source's real files.
3. **Filtering across files: yes, as one per-file flag.** A file may add only to concept IDs that earlier files created. It compares no values, so it stays within R9.6, and lookups don't affect output order (R8.6).
4. **A mapping is a TOML file the user writes.** The same file serves CLI `build` (for example `build --mapping my_source.toml`), the match config (a generic source naming the file) and Python (the file's path). Paths in it resolve against its folder.
   - The maintainer first preferred no extra files, so as not to suggest which sources are supported.
   - That concern is met by shipping only the GeoNames example (answer 2). A user's own file is the clearest place for a multi-file mapping such as OMOP's.
5. **The comment character is exposed** in the first version: optional, off by default.
6. **Language becomes an optional free-text label** in the mapping, stored in the header and shown by `info`, never used to filter. The built-in RRF mapping sets `ENG`, keeping today's indexes unchanged.
7. **Benchmark scripts in `tools/` are allowed** to name GeoNames, since they are measurement code that never ships. They must build indexes only through the GeoNames example mapping, never with a loader of their own.

**Design proposal:** [notes/M9a-design-proposal.md](notes/M9a-design-proposal.md), 2026-12-10. The maintainer's answers to it the same day:
- the core may depend on `toml` and `serde`, next to `csv`, so the mapping is parsed once for every interface;
- a fixed `prefix` per category column is allowed, the one exception to "values as they are" (R9.6);
- columns count from 0;
- `Matcher.from_mapping` is added;
- an empty RRF term is skipped instead of indexed;
- `delimiter`, `header` and `quoting` are required in every mapping, with no defaults.

Nothing in D14 is open. Task file: [tasks/M9a-source-agnostic-input.md](tasks/M9a-source-agnostic-input.md).

---

## D15. Running benchmarks in GitHub Actions (R5.6)

**Status:** Open. **Deferred until after the first release** (maintainer, 2026-12-11). The options are recorded here so the choice can be made later. The MedMentions benchmark (M7) and the UMLS benchmarks (M10a) run locally on the maintainer's machine until then.

R5.6 asks for benchmarks to run automatically in GitHub Actions, with every compared tool on the same runner, and D6 asks for the same for MedMentions. For MedMentions and UMLS, that means the UMLS files and a QuickUMLS install on a runner. Two things stand in the way:

- **Licence (D5).** UMLS can't be in the repository. Caching UMLS files, or indexes built from them, in Actions raises the same question.
- **Size.**
  - M10a's QuickUMLS install from every English source peaked at 15.6 GB of private memory and took 17 minutes. The two all-source indexes take 6.6 GB on disk, before the UMLS files themselves.
  - M7's install limited to st21pv's 18 sources peaked at 10.5 GiB and took 10 minutes.
  - GitHub's standard Linux runner for public repositories has 16 GB of RAM and about 14 GB of free disk. GitHub-hosted jobs stop after 6 hours.
  - M7's full run list took 3 hours 38 minutes on one core.

The M7 scripts (`tools/accuracy/`) take every UMLS, index and output path as an argument, with `--meta` defaulting to `MANTIS_EXTRACTOR_UMLS_DIR`, so any option below can call them unchanged. The MedMentions files come from `tools/medmentions/fetch.py`.

**A. A GitHub-hosted runner downloads UMLS on each run.** The UMLS API key is kept as a repository secret, and each run builds both indexes.
- For: the most complete and repeatable option. It runs on GitHub's infrastructure, meets R5.6 in full with every tool on the same runner, and needs no machine of the maintainer's.
- Against:
  - The all-source QuickUMLS install doesn't fit a standard runner, so it probably needs a larger, paid runner. The 18-source pair might fit.
  - Each run downloads UMLS and builds indexes (10–20 minutes or more).
  - Caching to avoid that raises the licence question again, and the UMLS credentials live in GitHub.
  - Shared runners give noisier timings. The full run list plus setup comes close to the 6-hour job limit, so it would need to be split into several jobs.

**B. A self-hosted runner on the maintainer's machine.** It is started only by hand (`workflow_dispatch`) or on a schedule from `main`, never by pull requests.
- For:
  - UMLS never leaves the maintainer's machine, so there is no licence question.
  - It reuses the indexes already built, costs nothing per run, and gives stable timings. M7's numbers came from this machine, pinned to one performance core.
- Against:
  - It runs only when the machine is on and the runner service is up.
  - A self-hosted runner on a personal machine is a security risk if untrusted code can trigger it, so it must stay limited to `main` and manual or scheduled runs.
  - Results depend on one machine, which the maintainer has to keep up.

**C. CI benchmarks speed only, on a public vocabulary** (such as RxNorm, which D5 names). MedMentions accuracy stays a local run, as in M7.
- For:
  - No UMLS in CI at all. It runs on free standard runners, for every change if wanted.
  - It's the simplest to set up and maintain, and it catches speed regressions automatically.
- Against:
  - It meets R5.6 only for speed. Accuracy against MedMentions and agreement with QuickUMLS on UMLS aren't checked automatically, so a regression there shows up only when someone reruns the local benchmark.
  - Speed on a smaller public vocabulary isn't speed on full UMLS.

**The options combine.** C fits with either of the others: C on every change, plus A or B on demand for the full MedMentions benchmark.

**Recommendation (agent, M7, 2026-12-11; not a decision): B plus C.**
- C runs the speed benchmark on a public vocabulary for every change. B runs the full MedMentions and UMLS benchmarks on the maintainer's machine on demand or on a schedule.
- Together they cover R5.6 without paid runners and without UMLS leaving the maintainer's machine. Both reuse the existing scripts.
- If the self-hosted runner's security or upkeep is unwelcome, C alone, with the local M7 run repeated before each release, is the fallback. R5.6 would then be met for speed only.
