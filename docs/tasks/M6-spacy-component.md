# M6: The spaCy component

**Status:** Ready to assign.
**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R2.2, R2.7, R3 (especially R3.2, R3.4, R3.6), R8.1, R8.2, R8.6, R12
- [decisions.md](../decisions.md): D1, D5, D9, D12, D13
- [notes/M6-design-proposal.md](../notes/M6-design-proposal.md): the design and the maintainer's decisions (Q1–Q20). This task file overrides it where they differ.
- [reference/quickumls-behavior.md](../reference/quickumls-behavior.md): §5 (candidate spans and token fields), §6, §7 including "spaCy component", §8
- [notes/M5-several-sources.md](../notes/M5-several-sources.md): the `Vocabulary`, `Source` and `Extractor` API
- [notes/performance-predictions.md](../notes/performance-predictions.md): P6, P7 and P9
- [tools/compare/README.md](../../tools/compare/README.md): the comparison environment and how M3 ran
- The core's `tokens.rs`, `spans.rs` and `extractor.rs`; `crates/python/src/lib.rs`; `python/speed_metal_oxide/_core.pyi`; `crates/cli/examples/match_tokens.rs`
- medspaCy's component, as the compatibility target: `quickumls/spacy_component.py` in `medspacy-quickumls` 3.2

## Goal

A spaCy component, `"speed_metal_oxide"`, that runs one `Extractor` over the user's spaCy tokens and writes the results to the `Doc`, as the design proposal describes. Pipelines that use medspaCy's QuickUMLS component can switch with the changes listed in proposal §4 and nothing else. Measure P6, P7 and P9 against medspaCy's component.

`Matcher`, `Extractor.match` and the CLI keep their current behavior and output.

## Decisions already made

All in the proposal's Decisions table (2026-12-09). The ones that shape the code:

1. **Names:** factory `"speed_metal_oxide"`, module `speed_metal_oxide.spacy_component` (Q1).
2. **Handoff:** `doc.to_array(...)`, read in Rust through PyO3's buffer protocol (`PyBuffer`). The bindings never import spaCy; only `spacy_component.py` does (Q2).
3. **Python API:** one private method on `Extractor` for the component, with a batch form. **No public token API** (Q5).
4. **Stopwords:** `use_spacy_stopwords` (default `true`, from spaCy's `is_stop`) and `stopwords` (default empty, exact text), combined as a union. **The repo ships no stopword list** (Q4, R8.2).
5. **Span rules as QuickUMLS:** `CONJ` only, not `CCONJ` (Q6); spans cross sentence boundaries (Q7).
6. **Output:** `result_type = "group"` by default, `"ents"` available (Q20). `span_group_name = "medspacy_spans"`, with a `{source}` placeholder for one group per source (Q10).
7. **Labels:** always the bare concept ID. No label setting (Q9).
8. **Ents-mode overlaps between sources:** `cross_source` defaults to `"source_order"` in ents mode and to none in group mode (Q8).
9. **Attributes:** `similarity`, `concept_id`, `source`, `qualified_id`, `categories`, `semtypes` (a tuple, Q18), `term`, `preferred`. **No `umls_matches`**, no `UmlsMatch` class and no replacement (Q19).
10. **Config:** sources only under a `sources` table keyed by name; no flat form (Q12). Or a ready-made `Extractor` through a spaCy registry function (Q13). No setter.
11. **Batches:** single-threaded batch call; threads inside a batch are not built (Q14).
12. **`to_disk`:** settings and paths, plus an index identity check; never copy index files (Q15).
13. **Packaging:** optional extra `speed-metal-oxide[spacy]` with `spacy>=3.8.13,<4`; spaCy (no models) in the dev group (Q16). The floor was 3.7 until M6 found that older spaCy releases sort config sections by name (Q22).
14. **P8 isn't measured** (Q17).

## Consequences the proposal didn't spell out

- **`stop_at_invalid_middle` in Python.** The component exposes it (proposal §2 and §4: `false` reproduces QuickUMLS), so `Extractor` gains a keyword-only `stop_at_invalid_middle: bool = True`. It maps to the existing core `SpanRules` field. This is the only addition to the public Python API.
- **Relative paths** in the spaCy config resolve against the current working directory. spaCy gives a component no config-file folder at `add_pipe` time. This differs from the CLI (M5 resolves against the config file's folder), so document it.
- **`uv.lock`.** Adding spaCy to the dev group changes `uv.lock`. CI runs `uv sync --locked`, so regenerate the lock file with `uv lock` and leave it for the maintainer to commit.

## Steps

**Core**
1. Add `is_stop: bool` to `Token`, set by the caller. A token is a stopword when `is_stop` is true or its exact text is in `SpanRules.stopwords`, everywhere the span rules test for stopwords (reference §5a). `SimpleTokenizer` and the `match_tokens` example set it to `false`. Every existing test keeps passing unchanged.

**Bindings**
2. `Extractor(..., stop_at_invalid_middle=True)`, as above.
3. A private method on `Extractor` for one `Doc`, and a batch form for several, each releasing the GIL once per call. Input: the text and the `uint64` array from `to_array` (C-contiguous, a fixed column order you document in the stub), the spaCy IDs of `ADP`, `DET` and `CONJ`, and the hashes of the negation words. Rules:
   - Character offsets become byte offsets in one pass; ASCII text skips the conversion.
   - A lemma hash equal to a negation word's hash becomes that word; any other lemma becomes the empty string. Always pass a lemma, never `None` (proposal §1).
   - POS 0 becomes `None`; the three passed IDs become `"ADP"`, `"DET"`, `"CONJ"`; anything else becomes another value that fails every POS test.
   - The output gives, for each match, the start and end **token indices** along with the `ConceptMatch`, so the component never calls `doc.char_span`. `ConceptMatch`'s public fields don't change.
   - Errors name the token index or column, never text (R12.2).
4. Stubs and docstrings for both private methods; stubtest passes.

**spaCy component** (`python/speed_metal_oxide/spacy_component.py`)
5. The factory, with `@Language.factory` and the settings in proposal §2: `sources` or `extractor` (exactly one), `result_type`, `span_group_name`, `cross_source`, `best_match`, `ignore_syntax`, `use_spacy_stopwords`, `stopwords`, `stop_at_invalid_middle`, `overwrite_ents`. Per-source keys: `Source`'s keyword arguments, plus `index` (and `validate`) or `mrconso` and `mrsty` (and `language`, `lowercase`, `normalize_unicode`). Unknown keys and invalid combinations are errors that name the key, never text.
6. Build one `Extractor` from the config. Sources with the same `index` path share one `Vocabulary`. Source order is declaration order (no separate `source_order` setting, Q22).
7. `__call__` and `pipe(docs, batch_size)`: read `to_array` for each `Doc` (with the GIL), call the private method once per `Doc` or once per batch, then write the results:
   - Group mode: one span per concept, same offsets for concepts that share text, in result order, appended to `doc.spans[name]` (created if missing). `{source}` in the name is replaced by the source name.
   - Ents mode: the first entry of each group; skip spans that overlap existing entities or ones already added, unless `overwrite_ents` is true, in which case overlapping existing entities are removed.
   - Label = concept ID. Set every attribute explicitly.
8. Extension registration (proposal Q21): every attribute is a read-only getter, registered with `force=True`, that reads the span's entry from match data the component stores in `doc.user_data`. Key the entries by character offsets, label and source, and put the source in `span.id`. Store only plain values (strings, floats, bools, tuples) so DocBin can save them. Never mutate a default value.
9. `to_disk`/`from_disk` and `to_bytes`/`from_bytes`: the settings live in spaCy's config. The component writes each index's identity (size and checksum, from the index header) and warns on load if a path now holds a different index. Never copy index files.
10. Pickling for `nlp.pipe(..., n_process=...)`: the component pickles its config, and a worker reopens the indexes from their paths. A component built from a registry-function `extractor` pickles through the same function.
11. `reload()`: reloads each distinct `Vocabulary` once and returns the names of the sources that changed. Document that `n_process` workers don't see it.

**Packaging and CI**
12. `pyproject.toml`: the `spacy` optional extra (`spacy>=3.8.13,<4`), a `spacy_factories` entry point (`speed_metal_oxide = "speed_metal_oxide.spacy_component:make_component"`), and spaCy in the dev group. Importing `speed_metal_oxide` must not import spaCy; add a test.
13. `.github/workflows/ci.yml`: add one job that runs the component tests with the lowest spaCy the extra allows. The existing job covers the newest through `uv.lock`. Confirm that the lowest spaCy has Python 3.11 wheels for every platform in `wheel.yml`; if not, raise the floor and say so in the notes.

**Comparison and measurements** (`tools/compare`)
14. Install the locally built wheel into the `smo-compare` environment and document how in the README. Add medspaCy itself (for PyRuSH and context, P6) to `environment.yml` only if needed, pinned to a version that works with the pinned spaCy and `medspacy-quickumls` 3.2.
15. A comparison script: the M3 fixtures through `medspacy_quickumls` and `speed_metal_oxide`, both in ents mode with identical settings, NLTK's stopword list plus `time`, `use_spacy_stopwords = false` and `stop_at_invalid_middle = false`. Every difference is explained by reference §8, D12 or proposal §4. Results in `tools/compare/results/`.
16. A timing script for P6, P7 and P9 (see Measurements).

**Docs**
17. Fill in P6, P7 and P9 in `performance-predictions.md` under "What happened", and record P8 as not measured, by maintainer decision (Q17).

## Tests

Every behavior gets a test; say which section of the proposal or reference the expected result comes from. Use `spacy.blank("en")` and `Doc(nlp.vocab, words=..., spaces=..., pos=..., lemmas=...)` with synthetic vocabularies; no statistical models in `tests/python`.

- **`is_stop` (Rust):** a caller-marked stopword behaves exactly like a listed one at span starts and ends, including the negation exemption; existing span-rule tests unchanged.
- **Handoff equivalence:** for seeded random `Doc`s, the private method's groups equal the core's `Extractor::match_tokens` on the same tokens. Export the tokens the way `crates/cli/examples/match_tokens.rs` reads them, or compare inside a Rust test fed the same arrays. Cover both `ignore_syntax` values, one and several sources, and `stop_at_invalid_middle` on and off.
- **Handoff edge cases:** non-ASCII text, whitespace tokens, an empty `Doc`, no POS or lemmas (all lemmas empty), negation lemmas, `is_stop` on and off, a malformed array (wrong dtype, shape or column count) failing without text in the error.
- **Span writing:** spans and attributes equal the private method's groups, in both modes. Group mode is the default. Concepts sharing text give spans with identical offsets. Labels are bare concept IDs with several sources. `{source}` groups. Ents mode: existing entities kept, `overwrite_ents`, cross-source default.
- **Extensions:** no `umls_matches` registered; same-offset spans (two concepts, and one concept from two sources) each read their own values, also after a DocBin round trip; assigning an attribute raises; no shared mutable defaults; `semtypes` is a tuple equal to `categories`.
- **Config:** every setting; `sources` and `extractor` together rejected; unknown keys rejected; shared `index` paths share one vocabulary; a registry-function `extractor`.
- **Pipeline:** `nlp.to_disk`/`spacy.load` round trip with source order kept; the identity warning; `nlp.pipe` with several batch sizes gives the same output as calling the component per `Doc`; `n_process=2` (skip with a reason where spawning is unavailable); `reload()`.
- **Determinism:** the same `Doc`s give identical output across runs and threads (R8.6).
- **Packaging:** the entry point resolves `"speed_metal_oxide"` without importing the module first; `import speed_metal_oxide` doesn't import spaCy.
- **Errors:** contain no input text (reuse the M4 recognizable-words approach).
- **Ported medspaCy tests**, on synthetic vocabularies: a typo with threshold 1.0 gives no spans; a match gives a span with `similarity` and `concept_id` set; group mode output.

## Measurements

All in the `tools/compare` environment, on the machine of your choice (report it). Synthetic vocabularies only: export them with `tools/retrieval-eval`'s `rrf` command at two sizes (for example 10,000 and 100,000 terms), build both QuickUMLS's index and ours from the same RRF files, and use that tool's synthetic texts of about 500 tokens.

- **P9:** per 500-token note, three separate times: (1) `to_array` plus the buffer read, (2) matching in Rust, (3) writing spans and attributes. Median and spread over enough notes to be stable.
- **P6:** `spacy.blank("en")` with medspaCy's PyRuSH sentence splitter and context, once with each component: each component's share of pipeline time and the total speedup, at both sizes.
- **P7:** the same with `en_core_web_sm`.
- **`n_process=2`:** memory per worker.
- Not measured: P8 (decided), real UMLS (M10).

## Allowed dependencies

- Python: `spacy>=3.8.13,<4` as the `spacy` extra and in the dev group.
- Rust: nothing new. PyO3's buffer support is already available; no `numpy` or `rayon` crates.
- `tools/compare` only: the wheel built from this repo, and medspaCy (pinned) if P6 needs it. `en_core_web_sm` and NLTK data are already there.

## Out of scope

- Everything under the proposal's "TODOs after M6": `CCONJ`, stopping at sentence boundaries, threads inside a batch, an attribute listing all concepts for a span, reload reaching worker processes.
- A public token API; a label setting; `umls_matches` or any replacement; a flat config form; a stopword list in the repo; copying index files in `to_disk`.
- P8 and transformer pipelines; real UMLS measurements (M10).
- `medspacy.load` integration; spaCy 4.
- The migration guide (M6.5). Proposal §4's lists are its input; keep them current in the notes file instead.
- Changes to `Matcher`, `Extractor.match`, the CLI's behavior, the index format or retrieval (D13).
- GeoNames (M9).
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`. CI and `pyproject.toml` only as steps 12 and 13 say.
- Any git commit, push or branch.

## Done when

- All nine commands in AGENTS.md pass from the repo root (run `uv sync` after Rust changes), and the new CI job passes locally with the lowest spaCy.
- The handoff-equivalence and span-writing tests pass.
- The medspaCy comparison runs, and every difference is explained.
- P6, P7 and P9 are filled in.

## Notes file

Write `docs/notes/M6-spacy-component.md` with these sections:
- **Summary**
- **Using the component**: `add_pipe` examples (one source, several sources, registry-function `extractor`), a config block, and an example `Doc` in each mode
- **Compatibility with medspaCy**: proposal §4's three lists (replaces 1:1, breaking changes, deviations and non-breaking changes), updated to what was built, each item with the setting or test that shows it. Update these lists in the same step as any behavior change. M6.5 writes the migration guide from them.
- **Comparison with medspaCy**: counts and every difference explained
- **Measurements**: P6, P7, P9 and `n_process` memory, with the machine
- **Tests**: what was compared, how many cases
- **Deviations**: check `git diff` against this file
- **Dependencies**
- **Questions**
- **Suggested next steps**

Then stop. Don't start M6.5.
