# Design decisions

A running log of design questions. Each entry stays **Open** until the maintainer decides, then gets a date and the outcome. Settled requirements are in [requirements.md](requirements.md).

Agents: do not change the status of a decision. If your work turns up evidence for an open decision, write it down in the task's notes section or a file under `docs/notes/`, and leave the decision to the maintainer.

| ID | Topic | Status |
|---|---|---|
| D1 | Multiple vocabularies: one extractor or several | Decided 2026-12-07: B, one extractor with several sources |
| D2 | Tokenization without spaCy | Provisional 2026-12-07: Hugging Face `tokenizers` (pre-tokenizers only); confirm after M3.5 |
| D3 | Features and similarity measures | Open (all four QuickUMLS measures are kept, R8.8) |
| D4 | Index file format and Rust crates | Open |
| D5 | Can UMLS Category 0 content be redistributed? | Open, maintainer to ask NLM |
| D6 | Public evaluation corpus | Decided 2026-12-05: MedMentions |
| D7 | Extra vocabularies and formats | Decided 2026-12-05: GeoNames first; SKOS/AGROVOC later |
| D8 | Free-threaded Python | Open |
| D9 | A vocabulary-neutral replacement for semantic types | Decided 2026-12-06: `categories`, with `semtypes` as an alias |
| D10 | Type stubs | Open; starting point below |
| D11 | Supply-chain security | Open; baseline below |
| D12 | Intentional deviations from QuickUMLS | Decided 2026-12-07 (from the M3 comparison) |
| D13 | Candidate retrieval algorithm | Decided 2026-12-07: keep both behind the trait for the M8 benchmark; ship the winner as default |

---

## D1. Multiple vocabularies: one extractor or several?

**Status:** Decided 2026-12-07: B. One extractor holds several sources; this is the primary, most efficient path. Users may still create one extractor per source (A is B with one source), including as separate spaCy pipeline components, but that is their choice and not the design target. The "still to settle" items below (API shape, cross-source overlap resolution, whether merging indexes helps) remain for the M5 task.

- **A.** Separate extractor instances, one per vocabulary.
- **B.** One extractor holding several sources.

Current leaning, B, built like this:
- Each source has its own index on disk and its own matching settings (threshold, similarity measure, case handling, minimum length, stopwords).
- Text is tokenized and windowed once; each source's matcher runs over the shared windows.
- Every match carries its source and a namespaced concept ID, such as `umls:C0011849`.
- Overlaps are resolved within each source by default; cross-source resolution is optional.
- A is B with one source.

Why: one pass over the text, one result list, no user-side merging. Per-source settings avoid one global threshold that suits neither fuzzy symptom terms nor exact device codes. Separate index files keep licensing (UMLS vs. open vocabularies) and rebuilds independent.

Still to settle: whether merging indexes buys anything beyond the shared front end (benchmark), whether anyone needs cross-source overlap resolution, and the API shape.

---

## D2. Tokenization without spaCy

**Status:** Provisional, 2026-12-07: option A, the Hugging Face `tokenizers` crate (pre-tokenizers only, `default-features = false`, pure-Rust regex backend). Confirm or revise after the M3.5 measurements ([tasks/M3.5-tokenizer-evidence.md](tasks/M3.5-tokenizer-evidence.md)). Conditions that would reopen it: the build pulls in C or C++ code (R1.1); boundary agreement with spaCy at gold mention spans is much worse than the existing UAX #29 tokenizer; or the dependency cost is out of proportion. Whatever is chosen must supply the fields the span rules use (punctuation, bracket, number and space flags), because the library gives offsets only; POS tags stay absent without spaCy (R8.2).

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

**Status:** Open.

Settled: prefer existing Rust crates; rebuild only (R2.9); one version number for library and index (R2.10); several processes can open the same index (R2.4); portable across platforms (R2.6); rebuild writes a new file and swaps it in (R2.11).

To compare: memory-mapped files (for example `memmap2`); ready-made structures such as `fst`; zero-copy serialization (for example `rkyv`) vs. simpler formats (`bincode`, `postcard`); plain files vs. embedded databases. The header should record format version, build settings, source name and a checksum. On Windows an open memory-mapped file can't be replaced, so think about how a running process picks up a rebuilt index.

Until D4 is decided, code builds indexes in memory behind an interface that doesn't assume a file format.

---

## D5. Can UMLS Category 0 content be redistributed?

**Status:** Open; the maintainer will ask NLM. Not legal advice.

Category 0 sources have no extra restrictions, but the general UMLS license terms still apply, and they limit redistributing the Metathesaurus or subsets of it. Until NLM answers, nothing from UMLS goes in the repo.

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

- **GeoNames** (tab-separated text, CC BY 4.0): first non-clinical, non-RRF vocabulary and a speed benchmark. First-release target; may be cut if it's more complicated than expected.
- **flashgeotext** (Python, exact Aho-Corasick matching over GeoNames names): lower-priority comparison in the GeoNames benchmark.
- **SKOS with AGROVOC:** later work; may move up.
- **QuickUMLS on GeoNames converted to RRF:** backlog, lowest priority.
- Other later candidates: Library of Congress Subject Headings (SKOS), RxNorm (RRF), simple TSV/CSV, OBO ontologies.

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

**Status:** Open. Baseline: PyPI trusted publishing; build attestations; `cargo-deny` or `cargo-audit`, `pip-audit`, and Dependabot or Renovate; GitHub Actions pinned by commit SHA with least-privilege permissions; optionally a software bill of materials.

---

## D12. Intentional deviations from QuickUMLS

**Status:** Decided 2026-12-07, after the M3 comparison ([notes/M3-comparison-harness.md](notes/M3-comparison-harness.md)).

R8.9 asks for results close to QuickUMLS, measured and explained. The M3 comparison found three behaviors where Speed Metal Oxide deliberately differs. Each must stay documented and covered by a test or a comparison-harness case.

1. **Tied synonyms.** When several terms of one concept have the same similarity, QuickUMLS keeps the one SimString returns first, which is not a specified order. We break ties deterministically: preferred first, then term text (R8.6). This can change which overlapping span survives when scores tie.
2. **Invalid middle tokens.** QuickUMLS's check that should stop a span at a disallowed middle token never fires (reference §5a, §8 item 4), so spans cross commas and similar tokens. We implement the intended rule: `stop_at_invalid_middle` is on by default. It can be turned off to reproduce QuickUMLS, and the comparison harness does so.
3. **Rescoring input.** QuickUMLS rescores the un-normalized query against a candidate that was retrieved after NFKD normalization, so some legitimate matches (composed accents, for example `éé`) are dropped. We compare normalized forms on both sides and keep those matches.

The reported overlap score stays QuickUMLS's raw count (D3). The reference file records how QuickUMLS behaves; this entry records where we chose not to.

---

## D13. Candidate retrieval algorithm

**Status:** Decided 2026-12-07 (R5.2).

Both algorithms are implemented behind the core's `CandidateRetriever` trait for the M8 benchmark: window enumeration with CPMerge (the QuickUMLS/SimString approach), and a Faerie-style retriever. Both are exact, so for the same index, query, measure and threshold they must return identical candidate sets; a test proves it. The winner of the benchmark becomes the default. The other stays only if it wins clearly on some workload (for example long documents), in which case the choice is a documented option; otherwise it is removed.

Constraints: results are defined by the per-span semantics in the reference (spans come from tokens and syntax rules), not by the algorithm; the index format (D4) must serve both retrievers; the benchmark follows R5.6 and the fair-comparison rules in D6.

