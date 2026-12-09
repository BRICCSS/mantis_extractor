# M6 design brief: the spaCy/medspaCy component

**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R2.2, R3 (especially R3.2, R3.4, R3.6), R5, R8, R12, and the "Deferred: Python and spaCy interface details" item under Open
- [decisions.md](../decisions.md): D1 (several sources), D2 (tokenization), D9 (categories and `semtypes`), D10 (type stubs), D12 (deviations), D13 (retrieval)
- [reference/quickumls-behavior.md](../reference/quickumls-behavior.md): §5 (candidate spans and the token fields they use), §7 including "spaCy component"
- [notes/M5-design-proposal.md](../notes/M5-design-proposal.md) §7 ("spaCy (M6) implications") and [notes/M5-several-sources.md](../notes/M5-several-sources.md): the `Extractor`, `Source`, `Vocabulary` API M6 builds on
- [notes/performance-predictions.md](../notes/performance-predictions.md): P6–P9, which M6 is meant to test
- The current Python package: `python/speed_metal_oxide/_core.pyi` and `crates/python/src/lib.rs`
- medspaCy's QuickUMLS component, as the compatibility target: the `quickumls.spacy_component` module of the `medspacy-quickumls` package (version 3.2 is pinned in `tools/compare/environment.yml`), and medspaCy's own tests of it (`tests/quickumls/` in the medspaCy repository) for how users call it

## What this is

A **written design proposal only**. No code, no task file for M6 itself. The maintainer chooses from the proposal, and then an M6 task file is written. The proposal compares options and recommends one where the evidence allows, but every decision stays with the maintainer. This is the same process M5 followed.

## Decided background

- **R3.2, R2.2:** the core crate doesn't depend on spaCy or PyO3. The spaCy layer is Python on top of the bindings.
- **R3.6:** the spaCy integration is the main product. Matching uses the user's spaCy tokens, not the built-in tokenizer (R8.1).
- **R3.4:** be compatible with medspaCy's QuickUMLS component where practical, so pipelines can switch with few changes. `ent._.similarity` stays.
- **D9:** general names (`concept_id`, `categories`), with `semtypes` and `accepted_semtypes` as aliases. `ConceptMatch.to_dict()` gives QuickUMLS's keys.
- **D1 and M5 (built):** one `Extractor` holds several named `Source`s, each a shared `Vocabulary` with its own settings. Span rules (stopwords and the rest) belong to the extractor. Results carry `source` and `qualified_id` (`"{source}:{concept_id}"`). Cross-source overlap resolution is optional: `None`, `"score"`, `"length"`, `"source_order"`. A `Matcher` is the one-source case.
- **D13:** CPMerge is the only retriever. Nothing in M6 depends on retrieval.
- **Today's Python API matches plain text only** (`Matcher.match(text)`, `Extractor.match(text)`, using the built-in tokenizer). There is no Python entry point that takes caller-supplied tokens. The Rust core has one (`match_tokens`), and `crates/cli/examples/match_tokens.rs` replays saved spaCy tokens through it (M3.5).

## Questions the proposal must answer

1. **Getting spaCy's tokens into the core.** Which token fields the span rules need (reference §5: text, whitespace, POS, lemma, punctuation, bracket, number and space flags; offsets), how they cross from a `Doc` into Rust, and in what shape: parallel lists, a packed array, or something else. How character offsets map to the core's byte offsets and back. Where stopwords come from: spaCy's `is_stop`, the extractor's list, or both (R8.2). Estimate the handoff cost against P9 (a few ms for a 500-token note) and say what you would measure.
2. **Component shape and configuration.** A factory name and `nlp.add_pipe(...)` usage. spaCy configs hold only serializable values, so say how sources are declared there: index paths, RRF paths, or both; one source or several; names; per-source settings. Say how this relates to building an `Extractor` in Python, and whether a user can pass a ready-made `Extractor` or `Vocabulary` instead.
3. **Results on the `Doc`.**
   - `doc.ents` against span groups (medspaCy's `result_type = "ents"` or `"group"`), and the default.
   - Span labels: `concept_id`, `qualified_id`, `source` or a category. Bare IDs can collide across sources (M5 proposal §7).
   - Extension attributes: at least `similarity`, `categories` and `semtypes`, `concept_id`, `source` and `qualified_id`, plus a medspaCy-compatible match list if `umls_matches` is kept.
   - A group with several concepts for one span becomes several spans with the same offsets. Say how each output mode handles that.
   - Overlaps in ents mode: medspaCy keeps the first span added, so with M5's concatenated output the first source would silently win every conflict. M5's notes suggest defaulting to `cross_source="source_order"` in ents mode. Recommend a default and say what happens to entities already on the `Doc`.
4. **Compatibility with medspaCy.** A table of the medspaCy QuickUMLS component's settings and extension attributes, each marked same, renamed, changed or dropped, with a short migration example. Call out anything that can't match, for example a QuickUMLS index path against a Speed Metal Oxide index path.
5. **Batches and performance.** `nlp.pipe` behavior and batching; releasing the GIL once per `Doc` or once per batch; `n_process`. Say how P6–P9 will be measured: one medspaCy pipeline with QuickUMLS and with the new component, on the same text, reporting the component's share of pipeline time.
6. **Packaging and versions.** spaCy as an optional extra (for example `speed-metal-oxide[spacy]`) or a separate package; how the factory is registered (entry points or import side effects); whether medspaCy itself is needed; the supported spaCy versions (an open item in requirements.md); Python 3.11 as the floor.
7. **Serialization and reloads.** What `nlp.to_disk` and `from_disk` save for the component: settings only, paths, or index files. How `Vocabulary.reload()` works for a pipeline that is running.
8. **Testing.** How to test without large models (for example `spacy.blank("en")` with POS tags set by hand), equivalence with `Extractor.match` on the same tokens, and comparison against medspaCy's component on the M3 fixtures using the `tools/compare` environment.

## Constraints

- No code changes, and no changes to `pyproject.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- Results stay deterministic (R8.6). No input text in errors or logs (R12.2). No network access (R12.1).
- Nothing in the core may depend on spaCy. Say whether the PyO3 bindings may import spaCy, or whether only the pure-Python package does.
- Keep it short: a document the maintainer can read in about 15 minutes, with examples (`nlp.add_pipe` calls, a config block, an example `Doc` with its entities and attributes) rather than long prose.

## Deliverable

`docs/notes/M6-design-proposal.md` with:
- **Summary**: the recommended shape in a few lines;
- one section per question above, with options and a recommendation;
- **Open questions for the maintainer**: numbered, each answerable with a short reply;
- **What M6's task file should contain**: steps, tests, measurements, allowed dependencies and out-of-scope items.

Then stop.
