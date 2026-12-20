# Rust architecture

The CLI (`crates/cli`) and the PyO3 extension (`crates/python`) both call `crates/core`. Rust callers use the core directly. Two diagrams follow the data through the core. The first ends where a vocabulary is ready to search. The second starts when a caller submits a document.

## Building a vocabulary

```mermaid
flowchart TD
    cli["Rust CLI · build or match"] --> reader["mapping · delimited row reader"]
    py["PyO3 · from_mapping / from_rrf or index build"] --> reader
    files["Vocabulary files + TOML mapping or built-in RRF mapping"] --> reader
    reader -->|"terms, concept IDs, preferred flags, categories"| builder["store · ConceptStoreBuilder"]
    direct["Rust caller · add_term / add_category"] --> builder
    builder -->|"index_term normalizes each term"| store["ConceptStore · normalized terms and concept links"]
    store --> layout["index::layout · Parts::from_store and write_index, with optional prefix filter data"]
    layout -->|"owned bytes"| vocab["Vocabulary · searchable Index"]
    layout -->|"serialized bytes"| storage["build_index · write data and swap pointer"]
    storage -->|"Vocabulary::open maps data read-only"| vocab
```

A mapping describes which rows to keep and which columns supply terms, IDs and categories. The RRF shorthand supplies a built-in mapping for MRCONSO and MRSTY. Both paths feed the same builder. Its `BuildOptions` determine how to normalize the indexed terms and travel with the index for later queries. [Mapping reader](../crates/core/src/mapping.rs) · [RRF shorthand](../crates/core/src/rrf.rs) · [Builder](../crates/core/src/store.rs) · [Normalization](../crates/core/src/normalize.rs)

The layout stores postings (term IDs grouped by trigram and term size) alongside the term strings, preferred flags, concept links and categories. By default it also stores the prefix filter's data: for each trigram, the terms that have it among their rarest, with its position and a 64-bit signature of the term. [`IndexOptions`](../crates/core/src/index/mod.rs) can leave that out. Both owned and mapped bytes use the same lookup code. A file-backed vocabulary can share its data across processes. [Index layout](../crates/core/src/index/layout.rs) · [Vocabulary](../crates/core/src/vocabulary.rs) · [Index lifecycle and validation](guides/index-lifecycle.md)

## Matching a document

```mermaid
flowchart TD
    cli["Rust CLI · match"] -->|"text"| tokenize["match_text · SimpleTokenizer"]
    py["Python Matcher.match / Extractor.match · PyO3"] -->|"text"| tokenize
    spacy["spaCy component · Doc.text and Doc.to_array"] --> decode["PyO3 · token_array::decode"]
    decode -->|"supplied tokens and annotations"| spans["match_tokens → extractor::run → SpanRules::visit_spans"]
    tokenize -->|"tokens with UTF-8 byte offsets"| spans
    spans -->|"CandidateSpan text and original interval"| normalize["normalize · query_normalizer"]
    vocab["Vocabulary snapshot and source options"] -->|"build settings"| normalize
    normalize -->|"normalized query"| retrieve["retrieve · PrefixFilter or CpMerge"]
    vocab -->|"trigram postings and prefix filter data"| retrieve
    retrieve -->|"candidate term IDs"| score["extractor::match_span · Measure::reported_similarity"]
    vocab -->|"terms, concept links and categories"| score
    score -->|"ranked entries per source and span"| resolve["extractor::run · resolve overlaps if best_match"]
    resolve -->|"groups with original byte intervals"| output["Rust callers · CLI JSONL · Python ConceptMatch · spaCy spans"]
```

1. **Tokens and spans.** Plain text goes through the built-in tokenizer. A spaCy `Doc` already has token boundaries and may have stopword, POS and lemma annotations. The binding decodes those into core tokens and calls `Extractor::match_tokens` with the GIL released. Both routes validate token intervals and enumerate candidate spans. [CLI](../crates/cli/src/main.rs) · [spaCy component](../python/speed_metal_oxide/spacy_component.py) · [PyO3 entry points](../crates/python/src/lib.rs) · [Token decoding](../crates/python/src/token_array.rs) · [Span rules](../crates/core/src/spans.rs)
2. **One pass, several sources.** `Matcher` supplies one vocabulary and the options for this call. `Extractor` takes one snapshot per distinct vocabulary, visits spans once, then applies each source's window, minimum length and normalization settings. Sources with the same normalization settings reuse the normalized query for that span. [Matcher](../crates/core/src/matcher.rs) · [Extractor and shared matching engine](../crates/core/src/extractor.rs)
3. **Retrieval and scoring.** Retrieval finds normalized terms meeting the inclusive threshold using trigram **multisets**, which count repeated trigrams. For each query the index picks one of two methods that find the same terms. The prefix filter looks up only the query's rarest trigrams, and runs when the index holds its data and the threshold is high enough ([Jaccard 0.7 and up](guides/choosing-a-threshold.md#thresholds-the-prefix-filter-serves)). Otherwise CPMerge merges the postings. The engine then rescores each candidate on **sets** of distinct trigrams and drops zero scores. The displayed score can differ from the retrieval score. Concept links supply preferred flags and categories. After category filtering, each concept contributes its best synonym. Entries within the group rank by reported similarity first by default. [Prefix filter](../crates/core/src/index/filter.rs) · [CPMerge](../crates/core/src/retrieve.rs) · [Trigram construction](../crates/core/src/ngrams.rs) · [Similarity measures](../crates/core/src/similarity.rs)
4. **Overlap and output.** With `best_match`, the engine considers each group's top entry and greedily keeps disjoint intervals in priority order. Each source resolves overlaps independently by default. An extractor can also resolve across sources. Rust entries carry half-open UTF-8 byte intervals. The CLI and Python expose character offsets into the original text. The spaCy bridge also returns token indices so the component can write spans to `doc.spans` or `doc.ents`. [Worked match trace](guides/match-trace.md) · [Byte and character offsets](../crates/core/src/tokens.rs) · [spaCy usage](guides/migrating-from-medspacy-quickumls.md)

## Verification

Run these commands from the repository root. Each selects one named test. For measured agreement and accuracy on real text, see the [QuickUMLS comparison](../tools/compare/results/umls-2026AB-agreement.md) and [MedMentions evaluation](../tools/accuracy/results/medmentions-umls-2026AB.md).

| Question | What the check establishes and where it stops | Reproduce |
| --- | --- | --- |
| Does CPMerge find the same term IDs as scoring every term? | The test scores all eight synthetic terms for ten queries, including empty, short, Unicode and repeated-trigram inputs. It checks the ordered IDs for all four measures at thresholds 0, 0.3, 0.5, 0.7 and 1. This covers candidate retrieval. Final concept ranking happens later. [CPMerge implementation](../crates/core/src/retrieve.rs) · [Exhaustive test](../crates/core/src/retrieve.rs#L404) · [Scoring function](../crates/core/src/similarity.rs) | `cargo test -p speed-metal-oxide --lib retrieve::tests::postings_equal_exhaustive_search -- --exact` |
| Does the optimization also agree on larger generated vocabularies? | A seeded comparison checks 620 queries across three generated vocabularies, all four measures and 18 threshold inputs per query and measure. Its reference counts intersections using a simpler posting-list implementation. Both paths share trigram construction and score formulas. [CPMerge](../crates/core/src/retrieve.rs) · [Comparator and test](../crates/core/src/retrieve.rs#L517) | `cargo test -p speed-metal-oxide --lib retrieve::tests::cpmerge_equals_oracle_on_random_vocabularies -- --exact` |
| Does the prefix filter find the same term IDs as CPMerge's reference? | A seeded comparison on generated vocabularies, with repeated trigrams and non-ASCII text, for all four measures. Thresholds sit exactly at scores the terms can reach, and at the next representable number on each side. [Prefix filter](../crates/core/src/index/filter.rs) · [Test](../crates/core/src/retrieve.rs#L615) | `cargo test -p speed-metal-oxide --lib retrieve::tests::filter_equals_oracle_at_and_around_attainable_scores -- --exact` |
| Does leaving the filter out change any match? | Complete, ordered match groups are compared between indexes built with and without the filter, in memory and through files. The scope is the synthetic fixture and generated vocabularies. [Index options](../crates/core/src/index/mod.rs) · [Test](../crates/core/tests/index_file.rs#L269) | `cargo test -p speed-metal-oxide --test index_file filter_data_changes_no_results -- --exact` |
| Does sharing an extractor between threads change matches or their order? | Eight threads each replay the same 40 seeded text/options pairs through one multi-source, in-memory extractor. The test compares complete, ordered groups with a serial run in the same process. Its scope is result equality on the host running it. [Snapshot and ordering code](../crates/core/src/extractor.rs) · [Thread test](../crates/core/src/extractor_tests.rs#L443) | `cargo test -p speed-metal-oxide --lib extractor::tests::threads_get_the_same_output -- --exact` |
