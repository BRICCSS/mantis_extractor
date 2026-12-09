# M6 design proposal: the spaCy/medspaCy component

Answers [tasks/M6-design-brief.md](../tasks/M6-design-brief.md). This is a proposal only: nothing here is decided until the maintainer answers the open questions at the end. Concept IDs and categories in examples are made up (D5).

## Summary

- **One spaCy component**, factory `"speed_metal_oxide"`, wrapping one `Extractor`. Sources are declared in the spaCy config by name, each with an index path (or RRF paths) and its own settings. A ready-made `Extractor` can come in through a spaCy registry function instead.
- **Tokens cross as a packed integer array** from `doc.to_array(...)`, read in Rust through the buffer protocol. The PyO3 bindings never import spaCy; only the pure-Python module `speed_metal_oxide.spacy_component` does. Estimated handoff: well under 1 ms per 500-token note, which may fall below P9's range.
- **Results go to `doc.ents` by default** (as in medspaCy), with `result_type = "group"` available. In ents mode, cross-source overlaps default to `cross_source = "source_order"`, and entities already on the `Doc` are kept.
- **Extension attributes** keep medspaCy's `similarity`, `semtypes` and `umls_matches` and add `concept_id`, `source`, `qualified_id`, `categories`, `term` and `preferred`. Labels are the concept ID with one source and the qualified ID with several.
- **Packaging:** an optional extra, `speed-metal-oxide[spacy]`, with the factory registered through a `spacy_factories` entry point. medspaCy isn't needed. spaCy `>=3.7,<4`.
- **One small core change:** a caller-set stopword flag on `Token`, so spaCy's `is_stop` can feed the span rules (R8.2). Nothing in the core knows about spaCy.
- **Deviations from medspaCy** are listed in one place at the end of section 4: those already decided, those your answers decide, and pure additions.

## 1. Getting spaCy's tokens into the core

**Fields needed** (reference §5): text, character offset, trailing whitespace, `is_punct`, `is_space`, `is_bracket`, `like_num`, `pos_`, `lemma_`. The core's `Token` already has a field for each. The lemma is used only for the negation exemption, and POS only for `ADP`, `DET` and `CONJ`.

**Options for the handoff:**

| | Shape | Cost per 500 tokens (estimate) | Bindings import spaCy? |
|---|---|---|---|
| A | Python lists built by reading each `Token`'s attributes | 0.5–1.5 ms (about 4,000 attribute reads) | No |
| B | One `numpy` array from `doc.to_array([...])`, read in Rust with PyO3's `PyBuffer` | 0.02–0.1 ms | No |
| C | Bindings read spaCy's internal C structs | Lowest | Yes, and tied to spaCy's binary layout |

**Recommendation: B.** `to_array` is spaCy's own fast path. `PyBuffer` is part of PyO3 and works under `abi3-py311`, so no new crate is needed (no `numpy` crate). The bindings see only integers and a few lookup values, so they stay spaCy-free. Only `python/speed_metal_oxide/spacy_component.py` imports spaCy. C is ruled out by R3.2's intent and by spaCy upgrades.

How B maps onto the core `Token`:

- **Text and offsets.** The bindings take `doc.text` once and convert spaCy's character offsets (`IDX`, plus token length) to byte offsets in one pass. ASCII text skips the conversion (the core already has this fast path in `CharOffsets`). Results come back as token indices, so the component builds `Span(doc, start, end)` directly instead of calling `doc.char_span`, which returns `None` on misaligned offsets.
- **Flags.** `IS_PUNCT`, `IS_SPACE`, `IS_BRACKET`, `LIKE_NUM`, and `IS_STOP` when spaCy stopwords are on.
- **POS.** spaCy stores POS as small symbol IDs. The component passes the IDs for `ADP`, `DET` and `CONJ`. Anything else becomes "other"; 0 (no tag) becomes `None`, as now.
- **Lemma.** Stored as a string hash. The component passes the hashes of the negation words. The bindings set the lemma to that negation word or to an empty lemma. When spaCy has no lemmatizer, `lemma_` is `""`, and QuickUMLS then treats no token as a negation. The core's current fallback (no lemma means lowercased text) would differ, so the spaCy path must always pass a lemma, even an empty one.

**Stopwords (R8.2).** QuickUMLS uses NLTK's list plus `time`, with exact, case-sensitive text matching (reference §5a). NLTK isn't available without a download, and network access is ruled out (R12.1). Options:

| | Source | Notes |
|---|---|---|
| a | spaCy's `is_stop` | Free with the `Doc`, works with `spacy.blank`. A different and larger list than NLTK's, and case-insensitive. |
| b | The extractor's list (`stopwords=[...]`) | Exact QuickUMLS semantics if the user passes NLTK's list. Empty by default today. |
| c | Both (union) | What R8.2 allows. |

**Recommendation:** support all three with two settings, `use_spacy_stopwords` (default `true`) and `stopwords` (a list, default empty), combined as a union. Parity tests turn spaCy's off and pass NLTK's list from the `tools/compare` environment. Reading `IS_STOP` needs a `Token.is_stop: bool` field in the core, set by the caller and checked next to the text lookup. That's a small core change with no spaCy dependency.

**Sentences.** QuickUMLS's component passes the whole `Doc` as one sequence, so spans can cross sentence boundaries. Recommendation: keep that for parity in M6. Stopping at sentence boundaries could be a later option.

**`CONJ` against `CCONJ`.** spaCy 3 tags coordinating conjunctions `CCONJ`, never `CONJ`, so QuickUMLS's `CONJ` rule never fires under spaCy 3. Only the stopword list stops spans at "and" and "or". Recommendation: keep `CONJ` only for parity, and ask the maintainer whether `CCONJ` should become a documented deviation (D12).

**Python entry point.** The bindings gain a token-taking method on `Extractor` and `Matcher`. Recommendation: a private array method for the component (`_match_token_array`), plus a public `match_tokens(text, tokens)` taking a list of simple token records, for users with other tokenizers. Both return the same `ConceptMatch` groups as `match`. Errors for tokens that don't describe the text name the token index, never the text (R12.2).

**What to measure for P9:** per 500-token note, separately: (1) `to_array` plus the buffer read, (2) matching in Rust, (3) creating spans and setting attributes. Step (3) will probably dominate, at roughly 5–20 µs per match.

## 2. Component shape and configuration

```python
import spacy

nlp = spacy.load("en_core_web_sm")
nlp.add_pipe(
    "speed_metal_oxide",
    config={
        "sources": {
            "findings": {"index": "data/findings.smo", "threshold": 0.7},
            "devices": {"index": "data/devices.smo", "threshold": 0.8, "window": 4},
        },
    },
)
```

The same as a config file:

```ini
[components.speed_metal_oxide]
factory = "speed_metal_oxide"
result_type = "ents"
label = "auto"
cross_source = "source_order"
best_match = true
ignore_syntax = false
use_spacy_stopwords = true
stopwords = []
stop_at_invalid_middle = true
overwrite_ents = false
span_group_name = "medspacy_spans"

[components.speed_metal_oxide.sources.findings]
index = "${paths.findings_index}"
threshold = 0.7
similarity_name = "jaccard"
window = 5
min_match_length = 3
accepted_categories = ["T901"]

[components.speed_metal_oxide.sources.devices]
index = "${paths.devices_index}"
threshold = 0.8
window = 4
```

- **Sources** are a table keyed by name. The per-source keys are exactly `Source`'s keyword arguments, so the CLI's TOML config (M5) and the spaCy config read the same way. Declaration order is source order. M6 must test that the order survives `to_disk` and `from_disk`. If it doesn't, an explicit `source_order` list is the fallback.
- **Index or RRF:** each source gives either `index` or `mrconso` and `mrsty` (plus the build options), not both. RRF builds in memory at every pipeline load, which takes minutes for full UMLS, so the docs point to indexes.
- **Sources sharing a vocabulary:** two sources with the same `index` path share one `Vocabulary`, as M5 allows.
- **A ready-made `Extractor`:** spaCy configs take only serializable values, but a config can name a registered function that returns any object. So `extractor = {"@misc": "my_project.make_extractor.v1"}` is accepted in place of `sources` (one or the other). This is spaCy's standard way to pass objects, and it keeps `add_pipe` as the only entry point. Recommendation: support it, and don't add a separate setter.
- **Call options:** `best_match` and `ignore_syntax` are component settings, as in medspaCy. R8.8 keeps them per call for `match`. A spaCy pipeline has no per-call arguments.

## 3. Results on the `Doc`

**Output mode.** `result_type = "ents"` (default, as in medspaCy) or `"group"`.

| | `"ents"` | `"group"` |
|---|---|---|
| Where | `doc.ents` | `doc.spans[span_group_name]` |
| Several concepts for one span | One span: the group's first entry (highest similarity, then preferred; reference §6). All entries go into `_.umls_matches`. | One span per entry, all with the same offsets. |
| Overlaps between sources | Resolved by `cross_source` (default `"source_order"`). | Kept. `cross_source` defaults to `None`. |
| Overlaps with `best_match = false` | Skipped in output order, as medspaCy does | Kept |
| Existing entities | Kept. With `overwrite_ents = true`, overlapping old entities are removed. | Untouched |

`span_group_name` defaults to medspaCy's `"medspacy_spans"`, so downstream medspaCy components such as context find the spans where they look now. A `{source}` placeholder (`"concepts_{source}"`) gives one group per source, as M5 §7 suggested.

**Ents-mode overlap default.** M5's concatenated output plus medspaCy's "first span added wins" would let the first source silently win every conflict. Options: `"source_order"` (the same outcome, but explicit and documented), `"score"` (fails unless every source uses the same similarity measure), or `"length"`. **Recommendation: `"source_order"`.** It works with any source settings, does nothing with one source, and makes declaration order the stated priority. Users who want the best score across sources set `"score"`.

**Labels.** Setting `label`: `"concept_id"`, `"qualified_id"`, `"source"`, `"category"` (the first category in stored order), or `"auto"`. **Recommendation: `"auto"` as the default:** the concept ID with one source, as in medspaCy, and the qualified ID with several, so bare IDs can't collide.

**Extension attributes** (on `Span`; every value set explicitly, never by changing a default):

| Attribute | Type | Notes |
|---|---|---|
| `similarity` | `float` | medspaCy default `-1.0` kept |
| `concept_id` | `str` | |
| `source` | `str` | |
| `qualified_id` | `str` | `"{source}:{concept_id}"` |
| `categories` | `tuple[str, ...]` | D9 |
| `semtypes` | `tuple[str, ...]` | D9 alias. medspaCy uses a `set`. |
| `term` | `str` | Vocabulary string matched |
| `preferred` | `bool` | |
| `umls_matches` | `set[UmlsMatch]` | Compatibility. `UmlsMatch` is a small frozen class in our package with `cui`, `semtypes` and `similarity`, plus `source` and `qualified_id`. |

If medspaCy's component is loaded in the same process, the extensions it registers are reused, not registered again. One note: medspaCy registers `umls_matches` with `default=set()` and then calls `.add()` on it. That appears to put every match into one set shared by every span that never had its own value set. M6 should confirm this in `tools/compare` and list it as a known QuickUMLS/medspaCy bug if it holds. We always assign a fresh set.

**Example `Doc`** (two sources, ents mode, `label = "auto"`):

```python
doc = nlp("Amber spindles were seen near the left whorl.")
for ent in doc.ents:
    print(ent.text, ent.label_, round(ent._.similarity, 2), ent._.categories)
# Amber spindles  findings:C9000002  1.0  ('T901',)
# whorl           devices:C9000301   1.0  ('T902',)

ent = doc.ents[0]
ent._.concept_id, ent._.source, ent._.preferred  # ('C9000002', 'findings', True)
sorted(m.cui for m in ent._.umls_matches)  # ['C9000001', 'C9000002']
```

The same text in group mode puts three spans in `doc.spans["medspacy_spans"]`: two for "Amber spindles" (C9000002, then C9000001) and one for "whorl".

## 4. Compatibility with medspaCy

| medspaCy setting or attribute | Speed Metal Oxide | Status |
|---|---|---|
| factory `"medspacy_quickumls"` | `"speed_metal_oxide"` | Renamed |
| `quickumls_fp` | `sources.<name>.index` | **Changed:** a Speed Metal Oxide index built from MRCONSO/MRSTY. QuickUMLS index directories can't be read. |
| `quickumls_fp = None` (bundled sample) | Required | **Dropped:** no UMLS sample can ship (D5) |
| `threshold`, `window`, `similarity_name`, `min_match_length`, `keep_uppercase` | Same names, per source | Same |
| `accepted_semtypes` | Per source, alias of `accepted_categories` | Same name. **Default changed:** medspaCy defaults to its own `ACCEPTED_SEMTYPES` subset; ours accepts all. |
| `overlapping_criteria` | Per source | Same |
| `best_match`, `ignore_syntax` | Same | Same |
| `result_type`, `span_group_name` | Same, plus `{source}` | Same |
| `verbose` | — | **Dropped:** would print input text (R12.2) |
| stopwords (NLTK plus `time`, fixed) | `use_spacy_stopwords`, `stopwords` | **Changed** (section 1) |
| spans cross commas (reference §8 item 4) | `stop_at_invalid_middle`, default `true` | **Changed** (D12 item 2); `false` reproduces QuickUMLS |
| span label = CUI | `label = "auto"` | Same with one source |
| `_.similarity` | Same | Same |
| `_.semtypes` | Same values, as a tuple | **Changed type:** code that calls set methods on it breaks |
| `_.umls_matches` items with `.cui`, `.semtypes`, `.similarity` | Same fields | Same; a fresh set per span |
| `medspacy.load(medspacy_enable=["medspacy_quickumls"])` | `nlp.add_pipe(...)` | No `medspacy.load` integration |

Migration:

```python
# Before
nlp.add_pipe(
    "medspacy_quickumls",
    config={
        "quickumls_fp": "/data/quickumls_index",
        "threshold": 0.8,
        "accepted_semtypes": ["T901"],
    },
)

# After: build the index once (CLI or speed_metal_oxide.build_index), then
nlp.add_pipe(
    "speed_metal_oxide",
    config={
        "sources": {
            "umls": {
                "index": "/data/umls.smo",
                "threshold": 0.8,
                "accepted_semtypes": ["T901"],
            }
        }
    },
)
# ent.label_, ent._.similarity, ent._.semtypes and ent._.umls_matches read as before.
```

### Every deviation from medspaCy's component, in one list

"medspaCy" here means the `medspacy_quickumls` component of `medspacy-quickumls` 3.2 with spaCy 3. Each item says what a user switching over would notice.

**Already decided (D12, D5, R12): no decision needed in M6**

| # | Deviation | What users notice | Can reproduce medspaCy? |
|---|---|---|---|
| 1 | Tied synonyms broken deterministically: preferred first, then term text (D12 item 1) | Occasionally a different concept or surviving span when scores tie | No; medspaCy's order is unspecified |
| 2 | Spans stop at invalid middle tokens such as commas (D12 item 2) | Fewer spans that cross punctuation | Yes: `stop_at_invalid_middle = false` |
| 3 | Rescoring compares normalized forms on both sides (D12 item 3) | Some extra matches on accented text | No |
| 4 | No bundled sample vocabulary; a source is required (D5) | `add_pipe` with no config fails with a clear error | No |
| 5 | Index format differs; QuickUMLS index folders can't be read | Indexes must be rebuilt from MRCONSO/MRSTY | No |
| 6 | No `verbose` setting (R12.2) | The setting is rejected | No |

**Proposed here: your answers decide them**

| # | Deviation | What users notice | Question |
|---|---|---|---|
| 7 | Stopwords from spaCy's `is_stop` by default, not NLTK's list plus `time` | Different span edges around common words | Q4 (parity: pass NLTK's list, turn spaCy's off) |
| 8 | All categories accepted by default, not medspaCy's `ACCEPTED_SEMTYPES` subset | More entities unless `accepted_semtypes` is set | Q11 |
| 9 | `_.semtypes` is a tuple, not a set | Code calling set methods on it breaks; `in` and iteration still work | Q18 |
| 10 | `_.umls_matches` holds every entry of the span's group, in a fresh set per span | More match objects per entity in ents mode; no cross-span leakage | Q19 |
| 11 | Factory and settings are renamed or nested under `sources` | The `add_pipe` call changes | Q1, Q12 |
| 12 | `CONJ`-only POS rule kept (parity), or `CCONJ` added | If added: spans no longer start or end on "and"/"or" when the stopword list doesn't catch them | Q6 |
| 13 | Labels with several sources are `source:concept_id` | Only with several sources; one source labels as before | Q9 |
| 14 | Ents-mode overlaps between sources resolved by `cross_source` | Only with several sources | Q8 |

**Additions: no change for existing single-source pipelines**

Several sources; `_.concept_id`, `_.source`, `_.qualified_id`, `_.categories`, `_.term`, `_.preferred`; `overwrite_ents`; the `{source}` span-group placeholder; a registry-function `extractor`; `reload()`; `match_tokens`.

**Kept the same on purpose:** `best_match` and `ignore_syntax` behavior; first-entry-wins in ents mode; existing entities kept; spans cross sentence boundaries (Q7); the overlap score reported as a raw count (D3); the `"medspacy_spans"` group name (Q10).

## 5. Batches and performance

- **`__call__(doc)`:** one Rust call per `Doc`, releasing the GIL once (R2.7).
- **`pipe(docs, batch_size)`:** spaCy calls this from `nlp.pipe`. The component reads every `Doc` in the batch (with the GIL), makes one Rust call for the batch (GIL released once), then writes spans. Releasing the GIL itself costs well under a microsecond, so batching matters mainly because it allows the next item.
- **Parallel matching inside a batch:** the Rust call could match the batch's documents on several threads (`std::thread::scope`, no new dependency). Output stays deterministic because each `Doc`'s results are independent and reassembled in order. Recommendation: build the single-threaded batch call in M6, measure, and decide on threads afterwards.
- **`n_process`:** spaCy starts worker processes (spawn on Windows and macOS), so the component must pickle. It pickles its config, and each worker reopens the indexes from their paths. The indexes are memory-mapped, so workers share the operating system's page cache instead of each holding a copy. M6 tests `nlp.pipe(..., n_process=2)` on Windows.

**Measuring P6–P9** (a script under `tools/compare`, in its pinned environment; not in the package):

- The same text through the same pipeline twice, once with `medspacy_quickumls` and once with `speed_metal_oxide`, on the same synthetic vocabulary (QuickUMLS's index built from the same RRF files, as in M3).
- Time each component separately (iterate `nlp.pipeline` with `perf_counter_ns`), and report QuickUMLS's share p, the component's share, and total speedup.
- P6: `spacy.blank("en")` with medspaCy's PyRuSH sentence splitter and context. P7: `en_core_web_sm`. P8 needs `en_core_web_trf` and PyTorch, so it's optional in M6.
- P9: the three-part split from section 1, per 500-token note.
- At least two vocabulary sizes, since p depends on vocabulary size. Real UMLS stays in M10.

## 6. Packaging and versions

| | Optional extra `speed-metal-oxide[spacy]` | Separate package |
|---|---|---|
| Install | `pip install speed-metal-oxide[spacy]` | Two packages |
| Releases | One | Two, version-matched |
| Isolation from spaCy versions | Module imports spaCy only when used | Full |

**Recommendation: the optional extra.** The component is a thin pure-Python module, and the main product (R3.6) shouldn't need a second package.

- **Registration:** a `spacy_factories` entry point (`speed_metal_oxide = "speed_metal_oxide.spacy_component:make_component"`), so `nlp.add_pipe("speed_metal_oxide")` works without an import, plus the usual `@Language.factory` decorator in the module. Importing `speed_metal_oxide` itself never imports spaCy.
- **medspaCy** isn't a dependency. It's only needed in `tools/compare`.
- **spaCy versions:** `spacy>=3.7,<4`, the 3.x lines current at the time of writing. CI tests the lowest and the newest. M6 confirms that the lowest has wheels for Python 3.11 on every platform we build for, and raises the floor if not.
- **Python 3.11** stays the floor (R1.8). The bindings stay `abi3-py311`.
- **Dev dependencies:** spaCy (no models) goes into the dev group, so `uv run pytest`, pyright and stubtest cover the component. Tests that need `en_core_web_sm` live only in `tools/compare`. Risk: strict pyright may report unknown types from spaCy. If so, the task file says how far to relax it for that one module.

## 7. Serialization and reloads

Options for `nlp.to_disk`:

| | Saves | Portable | Notes |
|---|---|---|---|
| a | Settings and paths in `config.cfg` only | No | Small |
| b | a, plus each index's identity (size and checksum from the header) in the component's folder | No | `from_disk` warns if a path now holds a different index |
| c | a, plus copies of the index files | Yes | GBs per pipeline, and it would copy UMLS-derived data into a package that may be shared (license) |

**Recommendation: b.** Paths can use spaCy config variables (`${paths.findings_index}`), so a saved pipeline can be pointed at another machine's indexes when loaded. `from_bytes` and `to_bytes` follow the same rule, without copying the index.

**Reloads:** the component's `reload()` calls `Vocabulary.reload()` once per distinct vocabulary and returns which sources changed. Calls already running keep their snapshot, and the next `Doc` sees the new index (M5's per-call snapshot). With `n_process`, each worker has its own vocabularies, so a reload in the parent doesn't reach workers. That's documented, not solved, in M6.

## 8. Testing

- **No large models:** build `Doc`s by hand with `Doc(nlp.vocab, words=..., spaces=..., pos=..., lemmas=...)` on `spacy.blank("en")`, with synthetic vocabularies from the existing fixtures. Each test names its reference section.
- **Equivalence:** for random `Doc`s (the property style of `extractor_tests.rs`), the component's spans and attributes equal `Extractor.match_tokens` on the same tokens. Run in both output modes, both `ignore_syntax` values, and with one and several sources.
- **Handoff edge cases:** non-ASCII text (offset conversion), whitespace tokens, empty `Doc`, a `Doc` with no POS or lemmas, negation lemmas, `is_stop` on and off.
- **Behavior:** ents overlap with existing entities and `overwrite_ents`; `"auto"` labels; `{source}` span groups; reuse of extensions already registered; no shared mutable defaults; output identical across runs (R8.6).
- **Pipeline round trips:** `to_disk`/`from_disk` (source order kept, identity check warns), `nlp.pipe` with `batch_size`, `n_process=2`, a registry-function `extractor`.
- **Against medspaCy** (in `tools/compare`, `en_core_web_sm`): the M3 fixtures through both components with identical settings and NLTK's stopword list. Differences must be explained by reference §8 or D12, as in M3. Port medspaCy's own QuickUMLS tests (threshold 1.0 with a typo gives no entities, every entity has a match object, span groups) to synthetic vocabularies.

## Open questions for the maintainer

1. Factory name `"speed_metal_oxide"`, module `speed_metal_oxide.spacy_component`?
2. Handoff via `doc.to_array` and PyO3's buffer protocol, with the bindings never importing spaCy (section 1, option B)?
3. Add `Token.is_stop` to the core so spaCy's `is_stop` can feed the span rules?
4. Stopword defaults: `use_spacy_stopwords = true`, `stopwords = []`? (Alternative: spaCy's off by default, which gives no stopwords unless the user supplies some.)
5. Public `match_tokens` on `Extractor` and `Matcher` in the Python API, or only the private array method?
6. Keep QuickUMLS's `CONJ`-only rule (parity), or also treat `CCONJ` as excluded (a D12 deviation)?
7. Ignore sentence boundaries in M6 (parity)?
8. Ents-mode default `cross_source = "source_order"`?
9. `label = "auto"` (concept ID with one source, qualified ID with several) as the default?
10. `span_group_name` default `"medspacy_spans"`, with `{source}` for one group per source?
11. Accept all categories by default, rather than medspaCy's `ACCEPTED_SEMTYPES` subset?
12. `sources` table only, or also a flat single-source form (top-level `index`, `threshold`, …) to make migration a smaller edit?
13. A ready-made `Extractor` through a registry function (`{"@misc": ...}`), with no separate setter?
14. Parallel matching inside a batch: measure in M6 and decide later?
15. `to_disk`: paths plus an index identity check, never copying index files (section 7, option b)?
16. spaCy `>=3.7,<4` in the extra, and spaCy (no models) in the dev group so the nine standard checks cover the component?
17. P8 (transformer pipeline) optional in M6?
18. `_.semtypes` as a tuple (D9's type), or a set as in medspaCy?
19. In ents mode, should `_.umls_matches` hold every concept in the span's group, or only the span's own concept?

## What M6's task file should contain

**Steps:**
1. Core: `Token.is_stop` and its check (if Q3 is yes), with tests.
2. Bindings: the array entry point (and `match_tokens` if Q5 is yes) on `Matcher` and `Extractor`, with the batch form; updated stubs; R12.2-safe errors.
3. `python/speed_metal_oxide/spacy_component.py`: factory, config handling, extension registration, ents and group output, `pipe`, pickling, `to_disk`/`from_disk`, `reload()`, `UmlsMatch`.
4. `pyproject.toml`: the `spacy` extra, the `spacy_factories` entry point, spaCy in the dev group.
5. Tests (section 8).
6. `tools/compare`: the medspaCy comparison and the P6–P9 timing script; results in `tools/compare/results/`.
7. Fill in P6, P7, P9 (and P8 if run) in `performance-predictions.md` under "What happened".
8. Notes file `docs/notes/M6-spacy-component.md` with the compatibility table as built, measurements, and any new QuickUMLS/medspaCy bugs found. It also carries the deviations list from section 4, kept current as built: every item marked as replaces 1:1, breaking, or a deviation or non-breaking change, with the setting or test that shows it. Any behavior change during M6 updates this list in the same step. M6.5 writes the migration guide from it.

**Measurements:** P9 split per 500-token note; P6 and P7 component shares and speedups at two vocabulary sizes; `n_process=2` memory per worker.

**Allowed dependencies:** `spacy>=3.7,<4` (optional extra and dev group). Nothing new in Rust: PyO3's buffer support is already there. No `numpy` or `rayon` crates. medspaCy, `en_core_web_sm` and NLTK data only in `tools/compare`.

**Out of scope:** stopping spans at sentence boundaries; treating `CCONJ` as excluded (unless Q6 says otherwise); copying index files in `to_disk`; reaching `n_process` workers on reload; threads inside a batch (unless Q14 says otherwise); `medspacy.load` integration; spaCy 4; real UMLS measurements (M10); GeoNames (M9); retrieval changes (D13); the migration guide itself (M6.5).
