# M5 design brief: one extractor, several sources

**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:** [AGENTS.md](../../AGENTS.md), [requirements.md](../requirements.md) (R2.3, R3, R8), [decisions.md](../decisions.md) (D1, D2, D4, D9, D12, D13), the M2 Python API in [tasks/M2-bindings-and-cli.md](M2-bindings-and-cli.md), and the current core (`matcher.rs`, `spans.rs`, `store.rs`, `retrieve.rs`).

## What this is

A **written design proposal only**. No code, no task file for M5 itself. The maintainer will choose from it and then an M5 task will be written. The proposal compares options and recommends one where the evidence allows, but every decision stays with the maintainer.

## Decided background

- **D1 (2026-12-07):** one extractor holds several sources. This is the primary, efficient path. Users may still create one extractor per source, including several spaCy components. Each source has its own index file and its own matching settings, and concept IDs are namespaced (for example `umls:C0011849`). Text is tokenized and windowed once.
- **D9:** general names (`categories`, `concept_id`), with `semtypes` aliases for UMLS.
- **D12** deviations and **D13** (retriever behind a trait) apply per source.
- The on-disk format (D4) is **not decided**. The proposal must work whatever format M4 picks: treat a source's index as "something that can be opened and queried".

## Questions the proposal must answer

1. **Settings split.** Which options are per source and which are per extractor? Candidates for per source: threshold, measure, case handling, Unicode normalization, `min_match_length`, stopwords, accepted categories, `keep_uppercase`. Candidates for per extractor: tokenizer, `ignore_syntax`, sentence handling. `window` is the hard one, because spans are generated once. Propose a rule (for example, generate spans with the largest window and filter per source) and show it gives each source exactly what it would get alone.
2. **Equivalence.** Show that an extractor with one source returns exactly what today's `Matcher` returns. That's the compatibility promise to M2 users and the test M5 will need.
3. **Concept IDs and source names.** How namespacing works: format, who chooses the prefix, collisions, whether the bare ID stays available (for `to_dict()` and QuickUMLS migration).
4. **Results.** How each match reports its source (a new field, D9-style naming), and how groups are formed when several sources match the same span. Is a group per (span, source), or per span with entries from several sources? What do `best_match` and overlap resolution do within a source and across sources? D1 says within each source by default and across sources optionally. Specify both and the tie rules, keeping D12 determinism.
5. **Building and loading.** How sources are declared (Rust builder, Python constructor, CLI flags or a small config file) and loaded, including mixing source types later (RRF now; GeoNames and SKOS later, R3.1). No file format assumptions.
6. **Python and CLI surface.** Sketch the M2-compatible evolution: does `Matcher` stay as the one-source case, with a new `Extractor` for several sources, or does `Matcher` grow? Show type stubs for the proposal. Keep QuickUMLS-style option names (R8.8).
7. **spaCy (M6) implications.** How several sources appear on `Doc` and `Span` (labels, `ent._.` attributes, span groups), without designing M6.
8. **Performance.** What the shared front end saves (tokenize and window once) and what each source still costs. Whether merging indexes across sources could help is an open question for later measurement; say what you would measure.
9. **Licensing and rebuilds.** Separate index files keep UMLS and open vocabularies independent (D1). Note anything in the design that would break that.

## Constraints

- Results stay deterministic (R8.6). No input text in errors (R12.2). The core stays free of PyO3 and spaCy (R2.2, R3.2).
- Don't change code, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- Keep it short: aim for a document a maintainer can read in 15 minutes, with examples (Rust and Python snippets, an example result) rather than long prose.

## Deliverable

`docs/notes/M5-design-proposal.md` with: **Summary** (the recommended shape in a few lines), one section per question above with options and a recommendation, **Open questions for the maintainer** (numbered, each answerable with a short reply), and **What M5's task file should contain**. Then stop.
