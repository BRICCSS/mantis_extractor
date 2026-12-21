# M5: Several sources in one extractor

## Summary

One `Extractor` now holds several named sources. Each source is a shared `Vocabulary` with its own matching settings. The text is tokenized and its spans are generated once per call, results carry their source, and overlaps are resolved within each source by default or across sources if asked.

- **Core:** new `Vocabulary`, `Source`, `SourceOptions`, `CallOptions`, `CrossSource`, `Extractor` (with `ExtractorBuilder` and `ExtractorError`) and `SourceGroup`. `CandidateSpan` gained `token_count`.
  - `Matcher` now wraps a `Vocabulary` and matches as a one-source extractor through the same code.
  - Its public API and results are unchanged.
- **Python:** `Vocabulary`, `Source` and `Extractor`. `ConceptMatch` gained `source` and `qualified_id`. `to_dict()` adds `source` for `Extractor` results only.
- **CLI:** `match --config FILE` reads a TOML file. Config-mode JSONL adds `source` and `qualified_id` after `concept_id`. The old flags' output is unchanged, byte for byte.
- **Equivalence:** P1 (one source = `Matcher`), P2 (isolation) and P3 (determinism) are proven by seeded randomized tests against a test-only copy of the pre-M5 `Matcher` code.
- **Speed:** as the proposal predicted (§8), sharing the front end saves little CPU. Four sources in one extractor take 4–5% less time than four `Matcher`s, in Rust and in Python.
- **Checks:**
  - All nine AGENTS.md commands pass.
  - The done-when check passes: a two-source CLI config (one RRF, one built index) and the same sources as a Python `Extractor` give the same matches. The test is `test_cli_config_equals_python_extractor`.
  - `tools/index-eval` and `tools/tokenizer-eval` still compile, with no lockfile changes.

## Public API

### Rust

```rust
use std::sync::Arc;
use mantis_extractor::*;

let umls = Arc::new(Vocabulary::new(load_rrf_files(&conso, &sty, BuildOptions::default())?)?);
let geo = Arc::new(Vocabulary::open("geo.mantis", false)?);   // name "geo" stored in the index
let extractor = Extractor::builder()
    .span_rules(SpanRules { stopwords, ..Default::default() })
    .source(Source::new(Arc::clone(&umls)).named("umls").with_options(SourceOptions {
        threshold: 0.7,
        accepted_categories: Some(["T047".into()].into()),
        ..Default::default()
    }))
    .source(Source::new(geo).with_options(SourceOptions { threshold: 0.9, window: 3, ..Default::default() }))
    .cross_source(None)                 // or Some(CrossSource::Score | Length | SourceOrder)
    .build()?;                          // ExtractorError names the source, never the text
for group in extractor.match_text(text, &CallOptions::default())? {
    let name = extractor.source_name(group.source).unwrap();
    // group.entries is a MatchGroup, exactly as that source alone would report it
}
```

**`Vocabulary`**
- Constructors: `new(ConceptStore)` and `open(path, validate)`.
- `reload() -> Result<bool, IndexError>` updates every source and extractor that shares the vocabulary.
- `build_options()`, `source_name()`, and `info() -> Option<IndexInfo>` (`None` when built in memory).
- `with_retrieval(RetrievalAlgorithm)` and `retrieval()`; see Deviations 1.

**Taking a snapshot.** An `Extractor` call takes one snapshot of each distinct vocabulary when it starts. A reload during the call never mixes two versions, even when two sources share one vocabulary.

**`Extractor` accessors:** `source_count`, `source_name(i)`, `source_names()`, `vocabulary(i)`, `source_options(i)`, `span_rules()` and `cross_source()`.

**`SourceOptions`** is `MatchOptions` without `best_match`, `ignore_syntax` and `span_rules`. Normalization is fixed in each index (R8.4).

**Output order**, as decided in the task:
- `best_match` off: every group, by source in declaration order, each source in span-generation order.
- `best_match` on with no mode: each source's groups in `Matcher`'s order, concatenated in declaration order.
- With a mode: the kept groups in the mode's priority order.

**Cross-source modes.** Each mode replaces the within-source pass with one greedy pass. Its sort is stable over source-major, span-generation order, so ties go to the earlier source, then to the earlier span.

| `CrossSource` | Ranks groups by |
|---|---|
| `Score` | the similarity of the group's first entry, then character length. Building fails unless every source uses the same measure. |
| `Length` | character length, then the similarity of the group's first entry |
| `SourceOrder` | source index, then that source's own `overlapping_criteria` |

A group's first entry is the highest by similarity plus one for a preferred term, so it can be a preferred term with a lower similarity than another entry in the group. That is `Matcher`'s key too (reference §§6–7); the wording here was corrected after review.

### Python

```python
from mantis_extractor import Extractor, Source, Vocabulary

umls = Vocabulary.from_rrf("MRCONSO.RRF", "MRSTY.RRF", lowercase=True)
geo = Vocabulary.open("geo.mantis")                      # geo.source_name == "geo"
extractor = Extractor(
    [Source(umls, "umls", threshold=0.7, accepted_semtypes=["T920"]),
     Source(geo, threshold=0.9, window=3)],           # name from the index
    stopwords=["the", "of"],
    cross_source=None,                                # or "score", "length", "source_order"
)
>>> [[(m.source, m.qualified_id, m.text, m.similarity) for m in g] for g in extractor.match(text)]
[[('umls', 'umls:C9000002', 'amber spindle', 1.0), ('umls', 'umls:C9000001', 'amber spindle', 1.0)],
 [('geo', 'geo:C9100001', 'Oakridge', 1.0)]]
```

- **`Vocabulary`:** `from_rrf(...)` (the same arguments as `Matcher.from_rrf`), `open(path, *, validate=False)`, `reload() -> bool` and a `source_name` property. Loading, opening and reloading release the GIL.
- **`Source(vocabulary, name=None, *, threshold, similarity_name, window, min_match_length, overlapping_criteria, accepted_categories, accepted_semtypes, keep_uppercase)`**
  - These keep QuickUMLS's option names (R8.8).
  - Bad `similarity_name`, bad `overlapping_criteria`, or both category filters at once: `ValueError` at `Source()`.
  - Names, thresholds and `keep_uppercase`: checked when the `Extractor` is built.
  - Properties: `name` (the name given, else the stored name, else `None`) and `vocabulary`.
- **`Extractor(sources, *, stopwords=None, cross_source=None)`:** a `source_names` property and `match(text, *, best_match=True, ignore_syntax=False)`. `match` releases the GIL once for all sources. Build errors are `ValueError`. An `Extractor` with no sources is allowed and matches nothing; creating one emits a `UserWarning` through `warnings.warn`, as spaCy reports problems a user should see.
- **`ConceptMatch`:**
  - `source: str | None` is `None` for `Matcher` results.
  - `qualified_id: str` equals `concept_id` when `source` is `None`.
  - `to_dict()` adds `"source"` only for `Extractor` results.
- **Stubs:** written by hand in `_core.pyi`; stubtest passes.

### CLI

```toml
# mantis-extractor match --config extractor.toml --input DIR [--output FILE] [--no-best-match] [--ignore-syntax]
stopwords = "stop.txt"            # optional; relative paths are resolved against this file's folder
cross_source = "source_order"     # optional: score, length, source_order

[[source]]
name = "umls"                     # optional when the index stores a name
type = "rrf"                      # mrconso, mrsty, language, lowercase, normalize_unicode
mrconso = "vocab/MRCONSO.RRF"
mrsty = "vocab/MRSTY.RRF"
threshold = 0.6                   # also similarity, window, min_match_length,
accepted_semtypes = ["T047"]      # overlapping_criteria, keep_uppercase; accepted_categories

[[source]]
type = "index"
path = "geo.mantis"
validate = false
```

```json
{"file":"a.txt","group":0,"start":4,"end":17,"text":"amber spindle","term":"amber spindle","concept_id":"C9000002","source":"umls","qualified_id":"umls:C9000002","similarity":1.0,"preferred":true,"categories":["T902","T920"]}
```

- **Group numbers** run across all sources within one input file.
- **Unknown keys are errors.** So are keys that don't belong to the source's type (for example `lowercase` with `type = "index"`) and a missing `mrconso`, `mrsty` or `path`.
- **Error messages** name the config file, the source number and the key. For example, `extractor.toml: TOML parse error at line 5 ... unknown field 'thresold', expected one of ...`.
- **`--config` conflicts** with every vocabulary and per-source flag, and with `--stopwords` (see Deviations 4).
- **Output check:** `--output` may not name the config file or any file it reads.

## Tests

**Core** ([crates/core/src/extractor_tests.rs](../../crates/core/src/extractor_tests.rs), [spans.rs](../../crates/core/src/spans.rs)):

| Test | What it compares | Cases |
|---|---|---:|
| `filtering_the_widest_pass_gives_each_narrower_pass` | filtering `visit_spans(W, m)` by token count and length equals `visit_spans(w, m′)`, in order, for random tokens (DET/ADP tags), stopwords, both syntax modes | 24,128 (w, m′) pairs |
| `one_source_equals_the_matcher_oracle` (P1) | `Matcher` and a one-source `Extractor` against a copy of the pre-M5 `Matcher` code. Covers random vocabularies, normalization, all four measures, thresholds 0–1, windows 0–6, minimum lengths 0–8, both criteria, category filters, `keep_uppercase`, stopwords, `stop_at_invalid_middle`, `best_match`, `ignore_syntax` and POS tags. | 1,500 calls, 3,173 groups |
| `several_sources_equal_each_source_alone` (P2) | 2–4 sources (some sharing a vocabulary) with different settings. Output equals each source alone through the oracle, concatenated in source order, and filtering to one source equals that source alone. | 1,200 calls, 4,099 groups; 380 calls matched several sources |
| `threads_get_the_same_output` (P3) | 8 threads against one thread | 40 texts × 8 |
| `output_never_depends_on_hash_order` (P3) | different source names, filter-set and stopword insertion orders | 20 vocab pairs × 10 texts |
| `cross_source_output_is_a_greedy_pass_over_all_groups` | each mode against a reference (sort every group with `best_match` off by the mode's key, keep disjoint spans) | 600 calls, 1,064 kept groups |
| `cross_source_modes_rank_score_length_and_source_order`, `cross_source_ties_go_to_source_order_then_generation_order` | hand-built cases for each mode and for both tie rules, with source order swapped | |
| `score_mode_needs_one_measure`, `names_are_checked_when_the_extractor_is_built`, `a_source_takes_its_stored_name_unless_given_one`, `options_are_checked_when_the_extractor_is_built` | build errors, valid and invalid names (colon, empty, non-ASCII, case-only duplicates), default name from the index header, missing name | |
| `a_shared_vocabulary_reloads_for_every_extractor_and_never_mixes_versions` | two extractors share a vocabulary. A reader thread keeps matching while it is rebuilt and reloaded 6 times, and no call reports both versions. After a reload, both extractors see the new index. | |
| `matcher_errors_are_unchanged`, `errors_contain_no_input_text` | `Matcher`'s error order; every build and token error is free of a recognizable vocabulary/text word (M4's approach) | |

Every existing M1–M4 and M8a test passes. The only change to an existing test file is one line in `index/layout_tests.rs`, which calls the test-only `Matcher::from_index` with its new signature.

**Python** ([tests/python/test_extractor.py](../../tests/python/test_extractor.py), 10 tests):
- **P1 against `Matcher.match`:** 288 option combinations × 7 texts, more than 1,000 groups.
- **P2:** three sources, two of them sharing a vocabulary. Also, one source's results equal a `Matcher`'s.
- **Fields and offsets:**
  - character offsets on non-ASCII text (`é猫😀 amber spindle`);
  - `source`, `qualified_id` and `to_dict()` for both kinds of result;
  - the four cross-source modes.
- **Errors:** every build error and its `ValueError`.
- **Names and reloads:** the stored name and a shared reload.
- **Threads:** the GIL is released, and 8 threads get the same output.
- **CLI against Python:** a two-source CLI config against the same Python `Extractor`, with and without `--no-best-match` (the done-when check). It runs the CLI that `cargo test` builds (`target/debug`), or `MANTIS_EXTRACTOR_CLI`. If the CLI is missing, it skips with a message.

**CLI** ([crates/cli/tests/config.rs](../../crates/cli/tests/config.rs), 6 tests):
- **Two sources (one RRF fixture copied for relative paths, one index built by `build`):** config output equals the old-flag output of each source alone, with `group` renumbered and the two keys added, for default, `--no-best-match` and `--ignore-syntax`. Key order is checked.
- **Old flags:** their output has no new keys. The existing byte-for-byte tests in `cli.rs` and `index.rs` pass unchanged.
- **`source_order` and shared vocabularies:** `source_order` leaves no overlaps across sources. A third source naming the same files shares the vocabulary and loses every tie.
- **11 bad configs:**
  - an unknown key in `[[source]]` and at the top level;
  - a missing name;
  - a case-only duplicate name;
  - a missing `mrconso`;
  - a key of the wrong type;
  - a name with a colon;
  - a bad `similarity` or `cross_source` value;
  - a threshold of 2;
  - a missing index.

  Each error message names the file and key and never contains the document text. Five conflicting flags are also tested.
- **Output paths:** `--output` can't replace the config, the stopword file, an RRF file or an index pointer.
- **No sources:** a config with no `[[source]]` succeeds, prints `warning: <file>: no [[source]] entries; nothing will match` to stderr and writes no matches.

The core test `an_extractor_without_sources_matches_nothing` covers the empty extractor: it matches nothing in every mode and still rejects bad tokens. The Python test `test_an_extractor_without_sources_warns_and_matches_nothing` checks the `UserWarning` and that the standard filters can silence it or turn it into an error.

## Measurements

The maintainer's machine:
- 13th Gen Intel Core i7-13620H, 32 GB RAM, Windows 11 Home;
- rustc 1.100.1 and Python 3.14.5, release builds.

Setup:
- Four synthetic vocabularies of 50,000 terms each (made-up IDs), lowercased.
- 300 synthetic documents mixing terms, edited terms and filler, about 224 tokens each.
- Default options: Jaccard, threshold 0.7, window 5.
- Each figure is the best of 3 rounds. Every run checks that both ways find the same number of groups.

| sources | Rust: one extractor, ms/doc | Rust: separate `Matcher`s, ms/doc | ratio | Python: one `Extractor`, ms/doc | Python: separate `Matcher`s, ms/doc | ratio |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3.883 | 3.859 | 1.006 | 4.313 | 4.226 | 1.020 |
| 2 | 7.606 | 7.781 | 0.978 | 8.215 | 8.438 | 0.974 |
| 4 | 15.025 | 15.658 | 0.960 | 15.997 | 16.884 | 0.948 |

- **Time per source is flat:** each extra source costs about one source's retrieval.
- **What sharing saves:** tokenizing, span generation and (in Python) one call and offset conversion per extra source. That is 2–5%, as §8 predicted.
- **One source:** within noise of `Matcher`. The extra work (a boxed retriever, the per-span source filter) doesn't show.
- **The larger saving is under spaCy** (one read of the `Doc` instead of N, proposal §8). That is M6's to measure.

To reproduce:
- Rust: `cargo test --release -p mantis-extractor --lib -- --ignored --nocapture timing_sources`.
- Python: `uv run python tests/python/bench_sources.py`. The file name keeps pytest from collecting it.

## Deviations

From `git diff` against the task file:

1. **The retrieval algorithm lives on `Vocabulary`.**
   - What changed: M8 step 1 stored `RetrievalAlgorithm` in `Matcher`. It now lives on `Vocabulary` (`with_retrieval`, `retrieval`), and `Matcher::with_retrieval` / `retrieval()` delegate to it, so `Matcher`'s API is unchanged.
   - Why: the task says to use the retriever "per vocabulary, exactly as `Matcher` uses it". M8's reasoning applies too: a Faerie structure built at open time belongs with the index and must be rebuilt on reload.
   - **M8 step 2 should add `Faerie` there.** `RetrievalAlgorithm::over(&Index)` (crate-private, in `retrieve.rs`) is the one place an algorithm becomes a retriever.
2. **Owned accessors on `Vocabulary`.** `build_options()` and `source_name()` return owned values (`BuildOptions`, `Option<String>`), because the index behind them can be swapped by `reload`. `info()` returns `Option<IndexInfo>`: `None` for a vocabulary built in memory.
3. **Additions beyond the task's lists:**
   - `Extractor::{source_count, vocabulary, source_options, span_rules, cross_source}`.
   - `Source::{new, named, with_options}` helpers (the fields are public too).
   - Python `Source.vocabulary` and `Source.name` properties.
4. **CLI: `--stopwords` conflicts with `--config`.**
   - Stopwords are an extractor setting, so in config mode they come from the config's `stopwords` key, which keeps one place to set them. `--no-best-match` and `--ignore-syntax` work with `--config`, because they are per call.
   - The config's measure key is `similarity`, like the `--similarity` flag. `accepted_semtypes` is accepted as an alias of `accepted_categories`, as in Python.
   - Sources that name the same files with the same settings share one loaded vocabulary.
5. **`keep_uppercase` after a reload.** If a reload makes a source's index lowercased while the source keeps uppercase, the call returns `MatchError::Case`, which doesn't name the source. Building checks the case against the index as it was at build time.
6. **Source names are fixed at build.** A source that took its name from the index header keeps it even if a reload brings an index with a different stored name.
7. **Test and file additions:**
   - a test-only module `crates/core/src/test_support.rs` (a seeded RNG and vocabulary and text generators) for the unit tests;
   - `tests/python/bench_sources.py`, a measurement script that ruff and pyright check but pytest doesn't collect;
   - `index/storage.rs`'s `info_of` made `pub(crate)`.
8. **`toml` without default features.** It is used with `default-features = false, features = ["parse", "serde", "std"]`, so the writer crate isn't compiled.

## Review follow-up

The review found one gap: an index could store any source name up to 1,024 bytes, but an extractor accepts only `A-Z a-z 0-9 _ - .`. So an index built with `--source-name "UMLS 2025AA"` could not name its own source. The maintainer asked for both fixes:

1. **Index builds check the name (this changes M4's build behavior; the file format is unchanged).**
   - New public `check_source_name(name)`, using the same rule as the extractor.
   - `build_index` returns the new `IndexError::SourceName` before writing anything. In Python it is a `ValueError`.
   - The CLI `build --source-name` and Python `build_index(source_name=...)` check the name before reading the RRF files, so a large vocabulary isn't loaded for nothing.
   - Indexes already built with other names still open as before.
2. **A clearer error for older indexes.** When a source has no name of its own and its index stores an invalid one, building the extractor fails with the new `ExtractorError::InvalidStoredName`: "source 1: the name "UMLS 2025AA" stored in its index is invalid; give the source a name of its own (A-Z, a-z, 0-9, '_', '-' and '.')". A name given by the user still gets `InvalidName`.

Tests:
- `builds_store_only_valid_source_names` (core): invalid names fail and write no file; valid names are stored.
- `an_invalid_stored_name_asks_for_a_name_of_its_own` (core): uses an index written with the test-only writer, as an older build could have made it.
- `build_refuses_an_invalid_source_name_before_reading` (CLI): the name is rejected before the missing RRF files are reached.
- `test_build_refuses_an_invalid_source_name` (Python).

## Dependencies

- `toml` 1.2.3 in `crates/cli/Cargo.toml` only (pure Rust).
  - **Compiled:** `toml` brings in `toml_parser`, `toml_datetime`, `serde_spanned` and `winnow`.
  - **Listed in the lockfile but not compiled:** `toml_writer`, `indexmap`, `hashbrown` and `equivalent`. They are optional dependencies of `toml`, and a lockfile lists optional dependencies whatever features are used. `cargo tree` confirms they aren't built.
- Nothing new in the core or the Python bindings.

## Questions

1. **Empty extractor.** **Answered by the maintainer: not an error; at most a warning.** Done:
   - the core builds it and matches nothing (the Rust library stays silent);
   - Python emits a `UserWarning` with `warnings.warn`, as spaCy does for problems a user should see;
   - the CLI prints a warning to stderr.
2. **`--stopwords` with `--config`.** **Answered by the maintainer: keep the conflict.** In config mode, stopwords come only from the config's `stopwords` key.
3. **Source names after a reload.** **Answered by the maintainer: names stay fixed when the extractor is built.** Only a user who relies on the stored name and renames a source by rebuilding its index is affected. They see the new name after building a new extractor, which also re-checks names for duplicates.
4. **`Matcher` over a shared vocabulary.** **Answered by the maintainer: not needed now.** A one-source `Extractor` already shares a `Vocabulary`. An opened index file is memory-mapped, so a `Matcher` and an `Extractor` opening the same file share its pages anyway. The cost of not sharing falls only on vocabularies built in memory with `from_rrf`, and on calling `reload` twice.
5. **Retrieval on `Vocabulary`** (Deviations 1). **Answered by the maintainer: `Vocabulary` is fine.** M8 step 2 adds Faerie as a `RetrievalAlgorithm` variant, chosen with `Vocabulary::with_retrieval`.

## Suggested next steps

- Update D1's text: span rules are set on the extractor only (task decision 2). The `plan.md` row for M5 can also be updated.
- **M8 step 2:** add `RetrievalAlgorithm::Faerie` in `RetrievalAlgorithm::over` and choose it with `Vocabulary::with_retrieval`. The extractor needs no change.
- **M6** inherits one `Doc` read for all sources, plus `source` and `qualified_id` for labels and `ent._` attributes. For `doc.ents`, consider defaulting to `cross_source="source_order"` (proposal §7).
- If per-source cost matters later, the remaining §8 measurements are trigrams shared across sources with equal normalization, a merged index, and parallel sources within one call. They are still open. Retrieval is now nearly all of the per-source time.
