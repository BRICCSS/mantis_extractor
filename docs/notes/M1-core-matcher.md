# M1 core matcher

## Summary

- `normalize.rs` implements vocabulary and query case rules, optional ASCII folding, and final NFKD decomposition. The store retains the build settings.
- `ngrams.rs` generates SimString's padded trigram multiset and QuickUMLS's unpadded trigram set. `similarity.rs` implements Jaccard, Dice, cosine and overlap for both representations.
- `rrf.rs` reads MRCONSO and MRSTY from buffered UTF-8 input, filters by language, and keeps the first preferred flag for each normalized term and concept pair. Malformed rows and read failures identify the table and one-based line number. `store.rs` holds term-to-concept links by integer ID and stores each concept's sorted, unique semantic types.
- `retrieve.rs` counts shared occurrence-numbered trigrams through posting lists. At threshold zero every stored term qualifies. The matcher drops zero scores after rescoring.
- `tokens.rs` supplies byte-addressed tokens, a replaceable tokenizer, and byte-to-character conversion. `spans.rs` validates caller-supplied offsets before visiting windows, applies the lexical and POS rules, and can enumerate all windows when syntax is ignored.
- `matcher.rs` normalizes each window, retrieves and rescores terms, filters by semantic type, groups concepts, and resolves overlapping groups. The caller chooses options per match.
- `crates/core/tests/fixtures/synthetic/` contains two hand-authored RRF tables covering 18 invented concepts. The integration suite checks hand-derived outputs and compares the inverted index to a brute-force scan for each measure at five thresholds.

All nine repository checks passed on Windows with Rust 1.100.1 and Python 3.14.5. The Rust suite ran 13 core unit tests, 11 fixture integration tests and one CLI test. Both Python smoke tests passed, as did format, lint, type and extension stub checks.

## Public API

The core crate re-exports the public types at its root. The usual path is `load_rrf(conso, sty, BuildOptions::default())`, then `Matcher::new(store)` and `matcher.match_text(text, &MatchOptions::default())`. Both readers implement `BufRead`. Loading returns a `ConceptStore` or `RrfError`.

`Matcher::match_tokens` accepts a slice of `Token` with source text, byte ranges, whitespace and optional annotations. Both match entry points return `Result<Vec<MatchGroup>, MatchError>`. A group contains one `MatchEntry` per surviving concept, with the original byte interval, pre-normalization span text, normalized vocabulary term, concept ID, reported score, semantic types and preferred flag. Use `byte_to_char_offset` at a Python boundary.

`MatchOptions` carries the measure, threshold, window, minimum length, overlap criterion, semantic-type filter, case handling and both match switches. Its `SpanRules` holds the stopwords, negation lemmas, valid punctuation and invalid-middle switch. The defaults use `QUICKUMLS_NEGATIONS` and `QUICKUMLS_DASHES`.

`CandidateRetriever` and `InvertedIndex` expose exact term retrieval. `Measure::retrieval_similarity` and `Measure::reported_similarity` expose the two scores. `Tokenizer`, `SimpleTokenizer` and `SpanRules::visit_spans` support working directly with tokens and windows.

## Deviations from the reference

- The built-in tokenizer uses Unicode word boundaries and processes the document as one sequence. It attaches trailing whitespace to the preceding token and preserves leading whitespace as a token. Its punctuation, bracket and numeric flags are simple lexical tests. It supplies no POS or lemma. External tokens can carry both. Missing POS matches no excluded tag, and a missing lemma uses lowercase token text for negation checks.
- Callers supply stopwords. The default set is empty, including for the domain stopword `time`, pending R8.2.
- `SpanRules::stop_at_invalid_middle` defaults to true, implementing the intended rule from §5a. Setting it to false allows a span to cross a comma while preserving the end-token restrictions. Tests cover both behaviors. The upstream bug is confirmed from the medspaCy QuickUMLS source (December 2026, during review): it builds the invalid-middle set from token indexes but checks token objects against it, so the check never fires. Setting the option to false reproduces QuickUMLS output, which the M3 comparison should use.
- QuickUMLS emits the final token of a sentence twice when it is a valid start token: once from the last-token shortcut in §5a and again from the window loop. With `best_match = false`, QuickUMLS therefore returns a duplicate group for that token. M1 emits it once. Added during review; confirmed against the medspaCy QuickUMLS source in December 2026.
- Rust exposes half-open byte intervals. Minimum length and overlap priority use the original interval's Unicode scalar count, including any determiners omitted from the lookup text.
- ASCII folding uses deunicode's mappings. The Latin fixture checks cover accents and ligatures. The transliteration tables can differ outside this coverage. For example, deunicode renders 🦄 as `unicorn`. Unmapped scalars are omitted. Rust and Python Unicode data versions can also differ.
- M1 uses exact inverted counting in memory. Term IDs follow lexical order. Within a concept, the highest reported score wins, with equal scores resolved by preferred flag then lexical term. Across concepts, entries sort by score plus preferred flag descending, concept ID ascending, then term ascending. Equal group priority retains window generation order. Semantic types are returned in lexical order.
- Per-call `best_match` and `ignore_syntax` are honored. The enum restricts the measure to the four supported choices. Match calls reject non-finite thresholds and values outside [0, 1]. Reported overlap retains the raw intersection count required by M1 and can exceed one. Only retrieval applies the threshold.
- The RRF reader checks the MRCONSO and MRSTY column counts (18 and 6) and accepts an optional trailing pipe. Invalid UTF-8, missing identifiers and invalid token ranges produce input-free errors.

## Dependencies added

The core's direct dependencies resolve to `deunicode 1.6.2`, `unicode-normalization 0.1.26`, `unicode-segmentation 1.13.3`, and `thiserror 2.0.21`. The lockfile also adds `tinyvec 1.13.3` and `thiserror-impl 2.0.21`. All are Rust crates. No development dependencies were added.

## Questions

No maintainer decision is needed for M1. The built-in tokenizer and default stopword policy remain open under D2 and R8.2.

## Suggested next steps

Review the fixture expectations and public types before exposing them in M2. In M3, run the shared cases against pinned QuickUMLS and compare token boundaries, comma-crossing windows, tied synonyms and Unicode folds.
