# M5: Several sources in one extractor

**Status:** Ready to assign. Start after M8's step 1 (the retriever interface) is committed, and pull it first: both tasks change `crates/core/src/matcher.rs`.
**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R2.3, R3, R8, R12
- [decisions.md](../decisions.md): D1 in full, plus D4, D9, D12 and D13
- [notes/M5-design-proposal.md](../notes/M5-design-proposal.md): the design. This task file overrides it where they differ.
- [notes/M4-index-format.md](../notes/M4-index-format.md): `Matcher::open`, `reload`, `IndexInfo` and the stored source name
- The core's `matcher.rs`, `spans.rs`, `retrieve.rs` and `index/`; the Python bindings and stubs; the CLI

## Goal

One extractor holds several named sources, each with its own vocabulary and matching settings. The text is tokenized and windowed once. Results carry their source. Build it in the core, Python and the CLI, and prove the three equivalence properties of the proposal (§2): P1 (one source = `Matcher`), P2 (isolation) and P3 (determinism).

Single-source matching does not change. `Matcher`'s API and results stay exactly as they are.

## Decisions already made

Maintainer answers to the proposal's open questions (2026-12-08):

1. **IDs.** `concept_id` stays the bare ID. A new `qualified_id` is `"{source}:{concept_id}"`. To split one, cut at the first colon.
2. **Span rules are set on the extractor only.** Stopwords, negations, valid punctuation and `stop_at_invalid_middle` are extractor settings. A source can't override them. So there is exactly one span profile: one pass over the tokens per call. (This narrows D1's "per-source stopwords"; the maintainer will update D1's text.)
3. **Cross-source modes** as in proposal §4: `None` (default, within each source only), `"score"`, `"length"`, `"source_order"`, used only when `best_match` is true. They replace the within-source pass. With `"score"`, building the extractor fails unless every source uses the same measure.
4. **Output order:** the per-source result lists concatenated in declaration order, each in `Matcher`'s order (proposal §4). In a cross-source mode, the kept groups in global priority order.
5. **Names:** `Vocabulary`, `Source`, `Extractor` (Rust and Python).
6. **`Matcher` stays** as the one-source API, unchanged. Internally it runs as a one-source extractor, so there is one code path.
7. **CLI config format is TOML.**
8. **CLI output:** the existing flags keep exactly their current JSONL output. Config mode adds `source` and `qualified_id` after `concept_id`.
9. **`to_dict()`** keeps QuickUMLS's keys and adds `source` for `Extractor` results only. `Matcher` results' `to_dict()` is unchanged.
10. **Source names:** nonempty ASCII made of `A-Z a-z 0-9 _ - .`. No colon. Names are reported as given. Two names in one extractor that are equal ignoring ASCII case (`UMLS`, `umls`) are duplicates, an error when the extractor is built.

Other settled points:
- **Settings split** as in proposal §1, minus span rules (point 2). Per source: `threshold`, measure, `window`, `min_match_length`, `overlapping_criteria`, accepted categories, `keep_uppercase`; normalization is fixed in each index (R8.4). Per extractor: tokenizer, span rules, `cross_source`. Per call: `best_match`, `ignore_syntax`.
- **Per-source options are fixed when the extractor is built** and validated then. Errors name the source, never the text (R12.2).
- **Windows:** generate spans once with the largest `window` and the smallest `min_match_length` among the sources, then filter per source by token count and character length (proposal §1, the rule there). Add `token_count` to `CandidateSpan`.
- **Groups:** one group per (span, source) (proposal §4).
- **Source name default:** a source with no name given takes the vocabulary's stored source name (M4 header). If neither exists, building fails with an error that says so.
- **Each source keeps its own index.** No merged index, no shared term IDs, no statistics across sources (proposal §9).

## Changes from the proposal after M4

The proposal predates M4. Since M4, every vocabulary, in memory or opened from a file, is the same `Index` layout read by the same code. So:
- **`Vocabulary` is a concrete struct, not a trait.** It holds what `Matcher` holds today: the current index behind `RwLock<Arc<Index>>` and, when opened from a pointer, what `reload` needs. Constructors: from a `ConceptStore` (in memory) and `open(path, validate)`. Methods: `reload()`, `build_options()`, `source_name()`, `info()` where it applies. Future loaders (GeoNames, SKOS) end in a `ConceptStore`, so they need no new vocabulary type.
- **`Matcher` wraps a `Vocabulary`.** Its public API doesn't change.
- **Sources share vocabularies** through `Arc<Vocabulary>`. Several extractors can use one vocabulary, and one `reload()` updates all of them.
- **A match call takes a snapshot** of every source's current index at its start, so a reload during a call never mixes two versions of one source.
- **Retrieval:** use whatever retriever interface M8's step 1 produced, per vocabulary, exactly as `Matcher` uses it. M5 adds no retriever choice of its own.

## Steps

**Core**
1. Add `token_count` to `CandidateSpan` (counting DET and stopword tokens, as the window does; reference §5a). Test the filtering rule itself: for random tokens, windows and minimum lengths, filtering `visit_spans(W, m)` gives exactly `visit_spans(w, m′)`, in the same order.
2. Extract `Vocabulary` from `Matcher` as described above.
3. Add `SourceOptions` (`MatchOptions` without `best_match`, `ignore_syntax` and `span_rules`), `CallOptions` (`best_match`, `ignore_syntax`), the `Extractor` builder (sources in order, `span_rules`, `cross_source`) and its errors.
4. Matching: one pass over spans; per span, the sources whose limits accept it; the normalized query computed once per distinct normalization setting and shared; `SourceGroup { source: usize, entries: MatchGroup }`; within-source and cross-source resolution with the tie rules in proposal §4; `Extractor::source_name(i)`.
5. Reimplement `Matcher::match_tokens` and `match_text` as a one-source extractor.

**Python**
6. `Vocabulary` with `from_rrf(...)` (same arguments as `Matcher.from_rrf`), `open(path, *, validate=False)`, `reload() -> bool` and a `source_name` property. All loading and reloading releases the GIL.
7. `Source(vocabulary, name=None, *, ...)` with the per-source options of proposal §6, minus `stopwords`. `name` defaults to the vocabulary's stored source name. `accepted_categories` and `accepted_semtypes` as in `Matcher.match` (at most one).
8. `Extractor(sources, *, stopwords=None, cross_source=None)`, `source_names`, and `match(text, *, best_match=True, ignore_syntax=False)`, which releases the GIL once for all sources.
9. `ConceptMatch` gains `source: str | None` (`None` for `Matcher` results) and `qualified_id: str` (equal to `concept_id` when `source` is `None`). `to_dict()` as in decision 9.
10. Hand-written stubs and docstrings; stubtest passes.

**CLI**
11. `match --config FILE` with the TOML format of proposal §6. Source `type = "rrf"` (with `mrconso`, `mrsty`, `language`, `lowercase`, `normalize_unicode`) and `type = "index"` (with `path` and optional `validate`). `name` is optional when the index stores one. Relative paths are resolved against the config file's folder. `--config` conflicts with every vocabulary and per-source flag. Unknown keys are an error. Config errors name the file and the key, never document text.
12. JSONL in config mode: `source` and `qualified_id` after `concept_id`; `group` numbers groups across all sources within one input file. The existing flags' output is unchanged.

## Tests

Every behavior gets a test; say which section of the proposal or reference the expected result comes from.
- **P1:** the existing M1–M4 tests pass unchanged. Plus a seeded randomized comparison against a copy of today's `Matcher` code, kept as a test-only oracle: random vocabularies, texts and options, one source, identical groups in identical order.
- **P2:** randomized sets of two to four sources with different windows, minimum lengths, thresholds, measures, category filters and normalization settings. With `cross_source = None`, the output filtered to one source equals that source alone, for every source.
- **P3:** the same input from several threads gives the same output. A test that no output order depends on hash order (for example, sources added with names that hash in different orders).
- **Cross-source modes:** each mode's ranking and tie rules, including ties broken by source order, then generation order; `"score"` with mixed measures fails to build.
- **Names:** valid and invalid characters, colon rejected, case-only duplicates rejected, default from the stored source name, error when no name is available.
- **Reload:** a vocabulary shared by two extractors; `reload()` updates both; a call already running finishes on the old index.
- **Errors:** contain no input text (reuse the M4 recognizable-words approach).
- **Python:** P1 and P2 through the bindings, character offsets with non-ASCII text, the new `ConceptMatch` fields, `to_dict()` for both kinds of result, the GIL released across threads.
- **CLI:** a config with two sources (one RRF, one built index), relative paths, the JSONL keys, unchanged output for the old flags, and error tests for a bad config (unknown key, missing name, duplicate name, `--config` with a conflicting flag).

## Measurements

Short, synthetic vocabularies only (proposal §8, items 1 and 2): time per document for one extractor with 1, 2 and 4 sources against the same number of separate `Matcher`s, in Rust and in Python. Report the machine. No new tool crate: an ignored test or a short script is enough. The other §8 items (shared trigrams, merged index, parallel sources) are not part of this task.

## Allowed dependencies

- `crates/cli`: the `toml` crate (current release, pure Rust), added in `crates/cli/Cargo.toml`, not the workspace manifest.
- Nothing new in the core or Python.

## Out of scope

- Per-source span rules (decision 2).
- The spaCy component (M6), including labels, `ent._` attributes and span groups.
- GeoNames and SKOS loaders (M9 and later).
- Merged indexes, trigrams shared across sources, parallelism within one call.
- Any change to the index format, the retrievers (M8), single-source matching behavior or `Matcher`'s API.
- Changes to CI, `pyproject.toml`, the workspace `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- Any git commit, push or branch.

## Done when

- All nine commands in AGENTS.md pass from the repo root (run `uv sync` after Rust changes).
- The P1, P2 and P3 tests pass.
- A two-source CLI config and the same two sources built as a Python `Extractor` give the same matches.

## Notes file

Write `docs/notes/M5-several-sources.md` with these sections:
- **Summary**
- **Public API**: Rust, Python and CLI, with a short example of each
- **Tests**: what was compared, how many cases
- **Measurements**
- **Deviations**: check `git diff` against this file
- **Dependencies**
- **Questions**
- **Suggested next steps**

Then stop. Don't start M6.
