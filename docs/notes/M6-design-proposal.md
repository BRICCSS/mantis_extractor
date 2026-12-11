# M6 design proposal: the spaCy/medspaCy component

Answers [tasks/M6-design-brief.md](../tasks/M6-design-brief.md). The maintainer answered every open question on 2026-12-09; the answers are in [Decisions](#decisions) and the sections below are written to match them. Concept IDs and categories in examples are made up (D5).

## Summary

- **One spaCy component**, factory `"speed_metal_oxide"` in module `speed_metal_oxide.spacy_component`, wrapping one `Extractor`. Sources are declared in the spaCy config under `sources`, by name, each with an index path (or RRF paths) and its own settings. A ready-made `Extractor` can come in through a spaCy registry function instead.
- **Tokens cross as a packed integer array** from `doc.to_array(...)`, read in Rust through the buffer protocol by a private method. The PyO3 bindings never import spaCy; only the pure-Python component module does. The public Python API doesn't grow.
- **Results go to span groups by default** (`doc.spans["medspacy_spans"]`), not `doc.ents`. This is the maintainer's decision: users are advised not to use `doc.ents`, because one entity per piece of text forces overlap choices. `result_type = "ents"` remains available.
- **Labels are always the bare concept ID**, whatever the number of sources. `span._.source` says where a span came from.
- **Extension attributes:** `similarity`, `concept_id`, `source`, `qualified_id`, `categories`, `semtypes`, `term`, `preferred`. medspaCy's `umls_matches` is dropped.
- **Stopwords come from spaCy** (`is_stop`) or from the user. The project ships no stopword list of its own.
- **Packaging:** an optional extra, `speed-metal-oxide[spacy]`, `spacy>=3.8.13,<4` (Q22), with the factory registered through a `spacy_factories` entry point. medspaCy isn't needed.
- **One small core change:** a caller-set stopword flag on `Token`. Nothing in the core knows about spaCy.
- **Every difference from medspaCy** is listed in section 4, split the way the M6.5 migration guide will be: replaces 1:1, breaking changes, and deviations to be aware of.

## Decisions

Maintainer answers, 2026-12-09.

| # | Question | Decision |
|---|---|---|
| Q1 | Names | Factory `"speed_metal_oxide"`, module `speed_metal_oxide.spacy_component` |
| Q2 | Token handoff | `doc.to_array` read through PyO3's buffer protocol; the bindings never import spaCy |
| Q3 | Core change | Add `Token.is_stop`, set by the caller |
| Q4 | Stopwords | spaCy's `is_stop` on by default; extra word list empty by default. The repo ships no stopword list of its own: stopwords come from spaCy or the user, which keeps the project vocabulary-agnostic |
| Q5 | Python token API | Private array method only. No public `match_tokens`; other tokenizers aren't supported from Python |
| Q6 | `CONJ` and `CCONJ` | Keep QuickUMLS's `CONJ`-only rule. TODO (lower priority): evaluate adding `CCONJ` |
| Q7 | Sentences | Spans cross sentence boundaries, as in medspaCy. TODO: an option to stop at them |
| Q8 | Ents-mode overlaps between sources | `cross_source = "source_order"` by default. Users are advised not to use `doc.ents`, so this mainly sets a sane default |
| Q9 | Labels | Always the bare concept ID, with one source or several. No label setting. Users find the source through `span._.source` |
| Q10 | Span group name | `"medspacy_spans"`, so pipelines switching from QuickUMLS change as little as possible; `{source}` placeholder for one group per source |
| Q11 | Category filter | Accept every category by default; no UMLS-specific default |
| Q12 | Config shape | The `sources` table only; no flat single-source form |
| Q13 | Ready-made `Extractor` | Through a spaCy registry function; no setter |
| Q14 | Threads inside a batch | Build the single-threaded batch call, measure, decide afterwards |
| Q15 | `to_disk` | Settings, paths and an index identity check; never copy index files |
| Q16 | spaCy versions and dev setup | `spacy>=3.8.13,<4` in the extra (raised from 3.7 during M6, Q22); spaCy (no models) in the dev group |
| Q17 | P8 (transformer pipeline) | Not measured. There's no requirement for it, and benchmarks stay on lightweight pipelines |
| Q18 | Type of `_.semtypes` | Tuple, as `ConceptMatch.semtypes` (D9) |
| Q19 | `_.umls_matches` | **Dropped entirely.** Each span already carries its concept's data, and group mode gives every concept its own span |
| Q20 | Default `result_type` | `"group"`. The extra migration step is worth avoiding the confusion `doc.ents` causes. The migration guide records this as the maintainer's (burgersmoke's) decision |
| Q21 | Spans with the same offsets (found during M6) | Extensions are read-only getters over match data stored on the `Doc`, so every span reads its own values. spaCy 3.8 stores plain extension values by attribute name and character offsets only, so same-offset spans overwrite each other's values, even across span groups (checked on 3.8.18) |
| Q22 | Source order in config files (found during M6) | Source order is the order of the `sources` table; no separate `source_order` setting (maintainer's decision, burgersmoke). The order survives config files only with confection 1.3.2 or later, which spaCy first requires in 3.8.13. Older spaCy releases, 3.7 and 3.8 up to 3.8.11, sort config sections by name when they write or read them. So the spaCy floor is 3.8.13 (Q16) |

## 1. Getting spaCy's tokens into the core

**Fields needed** (reference §5): text, character offset, trailing whitespace, `is_punct`, `is_space`, `is_bracket`, `like_num`, `pos_`, `lemma_`, plus `is_stop` (Q3, Q4). The core's `Token` has a field for each except `is_stop`. The lemma is used only for the negation exemption, and POS only for `ADP`, `DET` and `CONJ`.

**Options for the handoff:**

| | Shape | Cost per 500 tokens (estimate) | Bindings import spaCy? |
|---|---|---|---|
| A | Python lists built by reading each `Token`'s attributes | 0.5–1.5 ms (about 4,000 attribute reads) | No |
| B | One `numpy` array from `doc.to_array([...])`, read in Rust with PyO3's `PyBuffer` | 0.02–0.1 ms | No |
| C | Bindings read spaCy's internal C structs | Lowest | Yes, and tied to spaCy's binary layout |

**Decided: B** (Q2). `to_array` is spaCy's own fast path. `PyBuffer` is part of PyO3 and works under `abi3-py311`, so no new crate is needed (no `numpy` crate). The bindings see only integers and a few lookup values. Only `python/speed_metal_oxide/spacy_component.py` imports spaCy.

How B maps onto the core `Token`:

- **Text and offsets.** The bindings take `doc.text` once and convert spaCy's character offsets (`IDX`, plus token length) to byte offsets in one pass. ASCII text skips the conversion (the core already has this fast path in `CharOffsets`). Results come back as token indices, so the component builds `Span(doc, start, end)` directly instead of calling `doc.char_span`, which returns `None` on misaligned offsets.
- **Flags.** `IS_PUNCT`, `IS_SPACE`, `IS_BRACKET`, `LIKE_NUM`, and `IS_STOP` when spaCy stopwords are on.
- **POS.** spaCy stores POS as small symbol IDs. The component passes the IDs for `ADP`, `DET` and `CONJ`. Anything else becomes "other"; 0 (no tag) becomes `None`, as now.
- **Lemma.** Stored as a string hash. The component passes the hashes of the negation words. The bindings set the lemma to that negation word or to an empty lemma. When spaCy has no lemmatizer, `lemma_` is `""`, and QuickUMLS then treats no token as a negation. The core's current fallback (no lemma means lowercased text) would differ, so the spaCy path must always pass a lemma, even an empty one.

**Stopwords** (Q4). QuickUMLS uses NLTK's list plus `time`, with exact, case-sensitive text matching (reference §5a). The component has two settings, combined as a union:

- `use_spacy_stopwords` (default `true`): a token is a stopword if spaCy's `is_stop` says so. This is a different and larger list than NLTK's, and case-insensitive. It works with `spacy.blank`.
- `stopwords` (default empty): extra words, matched exactly as QuickUMLS does.

The project ships no stopword list. Parity tests turn spaCy's off and pass NLTK's list from the `tools/compare` environment. The core gets `Token.is_stop: bool`, set by the caller and checked next to the text lookup.

**Sentences** (Q7). QuickUMLS's component passes the whole `Doc` as one sequence, so spans can cross sentence boundaries. M6 keeps that.

**`CONJ` against `CCONJ`** (Q6). spaCy 3 tags coordinating conjunctions `CCONJ`, never `CONJ`, so QuickUMLS's `CONJ` rule never fires under spaCy 3. Only the stopword list stops spans at "and" and "or". M6 keeps `CONJ` only.

**Python entry point** (Q5). One private method on `Extractor`, `_match_token_array`, with a batch form, used only by the component. It returns the same `ConceptMatch` groups as `match`, with token indices. No public token API. Errors for tokens that don't describe the text name the token index, never the text (R12.2).

**What to measure for P9:** per 500-token note, separately: (1) `to_array` plus the buffer read, (2) matching in Rust, (3) creating spans and setting attributes. Step (3) will probably dominate, at roughly 5–20 µs per match. The estimate for (1) is well under P9's range, so P9 may be proven wrong on the low side.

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

The `config` dict is spaCy's, not a medspaCy format. spaCy saves it in the pipeline's `config.cfg`:

```ini
[components.speed_metal_oxide]
factory = "speed_metal_oxide"
result_type = "group"
span_group_name = "medspacy_spans"
cross_source = null
best_match = true
ignore_syntax = false
use_spacy_stopwords = true
stopwords = []
stop_at_invalid_middle = true
overwrite_ents = false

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

- **Sources** (Q12) are a table keyed by name; there is no flat single-source form. The per-source keys are exactly `Source`'s keyword arguments, so the CLI's TOML config (M5) and the spaCy config read the same way. Declaration order is source order, and it survives `to_disk` and `from_disk` (Q22). There is no separate `source_order` setting. A user who wants a fixed order without relying on the table can add one component per source, each with its own span group name.
- **Index or RRF:** each source gives either `index` or `mrconso` and `mrsty` (plus the build options), not both. RRF builds in memory at every pipeline load, which takes minutes for full UMLS, so the docs point to indexes.
- **Sources sharing a vocabulary:** two sources with the same `index` path share one `Vocabulary`, as M5 allows.
- **A ready-made `Extractor`** (Q13): `extractor = {"@misc": "my_project.make_extractor.v1"}`, naming a registered function, is accepted in place of `sources` (one or the other). This is spaCy's standard way to pass objects through a config. There is no setter.
- **`cross_source`:** `null` means "the mode's default": `"source_order"` in ents mode (Q8) and no cross-source resolution in group mode.
- **Call options:** `best_match` and `ignore_syntax` are component settings, as in medspaCy. R8.8 keeps them per call for `match`. A spaCy pipeline has no per-call arguments.

## 3. Results on the `Doc`

**Output mode** (Q20). `result_type = "group"` (default) or `"ents"`.

| | `"group"` (default) | `"ents"` |
|---|---|---|
| Where | `doc.spans[span_group_name]` | `doc.ents` |
| Several concepts for one span | One span per concept, all with the same offsets | One span: the group's first entry (highest similarity, then preferred; reference §6). The others are dropped. |
| Overlaps between sources | Kept | Resolved by `cross_source`, default `"source_order"` (Q8) |
| Overlaps with `best_match = false` | Kept | Skipped in output order, as medspaCy does |
| Existing entities | Untouched | Kept. With `overwrite_ents = true`, overlapping old entities are removed. |

`span_group_name` defaults to medspaCy's `"medspacy_spans"` (Q10), so downstream medspaCy components such as context find the spans where they look now. A `{source}` placeholder (`"concepts_{source}"`) gives one group per source.

**Labels** (Q9). Always the bare concept ID. There is no label setting. With several sources, two spans can have the same label from different vocabularies; `span._.source` (or `span._.qualified_id`) tells them apart.

**Extension attributes** (on `Span`; read-only getters, Q21):

| Attribute | Type | Notes |
|---|---|---|
| `similarity` | `float` | medspaCy default `-1.0` kept |
| `concept_id` | `str` | Same as the label |
| `source` | `str` | |
| `qualified_id` | `str` | `"{source}:{concept_id}"` |
| `categories` | `tuple[str, ...]` | D9 |
| `semtypes` | `tuple[str, ...]` | D9 alias of `categories` (Q18). medspaCy uses a `set`. |
| `term` | `str` | Vocabulary string matched |
| `preferred` | `bool` | |

`umls_matches` is dropped (Q19).

**Why getters** (Q21). spaCy keeps a plain extension value in `doc.user_data` under the attribute name and the span's character offsets. The label and the span group are not part of the key. In group mode, every concept for one piece of text has a span with the same offsets, so plain values would overwrite each other: every such span would read the last concept's `similarity`, `source` and so on. medspaCy has this problem. Here the component stores each match's values once in `doc.user_data`, as plain data that DocBin can save, keyed by offsets, label and source. The source goes in spaCy's own `span.id`, which DocBin keeps. Each attribute is a getter that finds its span's entry. The values are correct in both modes, and assigning to them raises an error.

Because the attributes are getters, the component registers them with `force=True`. If medspaCy's QuickUMLS component registered `similarity` or `semtypes` earlier in the same process, ours replace them, and medspaCy's component then can't write them. The two components don't share a process (the M6 comparison runs them in separate processes).

**Example `Doc`** (two sources, default group mode):

```python
doc = nlp("Amber spindles were seen near the left whorl.")
for span in doc.spans["medspacy_spans"]:
    print(span.text, span.label_, round(span._.similarity, 2), span._.source, span._.categories)
# Amber spindles  C9000002  1.0   findings  ('T901',)
# Amber spindles  C9000001  0.87  findings  ('T901',)
# whorl           C9000301  1.0   devices   ('T902',)
```

With `result_type = "ents"`, `doc.ents` holds two entities: "Amber spindles" (C9000002) and "whorl" (C9000301). Similarity values in examples are illustrative.

## 4. Compatibility with medspaCy

"medspaCy" here means the `medspacy_quickumls` component of `medspacy-quickumls` 3.2 with spaCy 3. This section is the starting list for the M6.5 migration guide. M6 keeps it current as built (see [What M6's task file should contain](#what-m6s-task-file-should-contain), step 8).

### Replaces 1:1

Same name, same meaning:

- Settings: `threshold`, `window`, `similarity_name`, `min_match_length`, `keep_uppercase`, `overlapping_criteria` (now per source); `best_match`, `ignore_syntax`; `result_type` values `"ents"` and `"group"`; `span_group_name` and its default `"medspacy_spans"`; `accepted_semtypes` (per source, alias of `accepted_categories`).
- Results: span label = concept ID; `_.similarity`.
- Behavior: in ents mode, the first entry of a group wins and existing entities are kept; spans cross sentence boundaries; the `CONJ` rule; the overlap score reported as a raw count (D3).

### Breaking changes

Code or config must change:

| Change | What to do |
|---|---|
| Factory `"medspacy_quickumls"` is `"speed_metal_oxide"`, and per-vocabulary settings sit under `sources.<name>` | Rewrite the `add_pipe` call (example below) |
| `quickumls_fp` is `sources.<name>.index`, a different index format | Build an index once from MRCONSO/MRSTY (CLI or `speed_metal_oxide.build_index`). QuickUMLS index folders can't be read. |
| No bundled sample vocabulary (`quickumls_fp = None`) (D5) | Always give a source |
| **Default `result_type` is `"group"`, not `"ents"`** (maintainer's decision, burgersmoke) | Read `doc.spans["medspacy_spans"]`, or set `result_type = "ents"` |
| `_.umls_matches` is removed | Read the span's own attributes. All concepts for one piece of text: the spans in the group with the same offsets (snippet below) |
| Span attributes are read-only (Q21) | Code that assigns `span._.similarity` or `span._.semtypes` must keep its own data instead |
| medspaCy's QuickUMLS component and this one can't run in the same process (Q21) | Replace the component, don't run both |
| Needs spaCy 3.8.13 or later (Q22) | Upgrade spaCy. On Python 3.11, medspaCy 1.3.1 can't be installed next to spaCy 3.8, because its PyRuSH dependency requires spaCy below 3.8 there; pipelines that keep other medspaCy components need Python 3.12 or later |
| `_.semtypes` is a tuple, not a set | `in` and loops work; replace set operations (`&`, `.add`) |
| `verbose` is removed (it would print input text, R12.2) | Drop the setting |
| No `medspacy.load(medspacy_enable=["medspacy_quickumls"])` integration | Add the component with `nlp.add_pipe` |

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

# Results are in span groups by default; span.label_, span._.similarity and
# span._.semtypes read as before. In place of ent._.umls_matches:
same_text = [s for s in doc.spans["medspacy_spans"] if (s.start, s.end) == (span.start, span.end)]
```

### Deviations and non-breaking changes to be aware of

Results can differ, or there is something new:

| Deviation | What users notice | Reproduce medspaCy? |
|---|---|---|
| Tied synonyms broken deterministically: preferred first, then term text (D12 item 1) | Occasionally a different concept or surviving span when scores tie | No; medspaCy's order is unspecified |
| Spans stop at invalid middle tokens such as commas (D12 item 2) | Fewer spans that cross punctuation | `stop_at_invalid_middle = false` |
| Rescoring compares normalized forms on both sides (D12 item 3) | Some extra matches on accented text | No |
| Stopwords from spaCy's `is_stop`, not NLTK's list plus `time` | Different span edges around common words | `use_spacy_stopwords = false` and `stopwords` = NLTK's English list plus `time` |
| All categories accepted by default, not medspaCy's `ACCEPTED_SEMTYPES` subset | More spans unless `accepted_semtypes` is set | Set `accepted_semtypes` to that list |
| Ents mode with several sources resolves overlaps by `cross_source` (default source order) | Only with several sources | One source behaves as before |
| Each span's attributes are its own (Q21). In medspaCy, spans with the same offsets share one set of attribute values, even in different span groups, so `similarity` and `semtypes` can belong to another concept | Correct values where medspaCy's were wrong | No |

Finding concepts that share text. Every span keeps its own values, so the spans in one group with the same offsets are all the concepts for that text (snippet above). With several sources, the `{source}` placeholder in `span_group_name` puts each source in its own group, so a group holds one vocabulary's spans and no `_.source` filter is needed. Separate groups organize the results; they are not what keeps values apart (Q21).

Additions, with no effect on an existing single-source pipeline: several sources; `_.concept_id`, `_.source`, `_.qualified_id`, `_.categories`, `_.term`, `_.preferred`; `overwrite_ents`; the `{source}` span-group placeholder; a registry-function `extractor`; `reload()`.

## 5. Batches and performance

- **`__call__(doc)`:** one Rust call per `Doc`, releasing the GIL once (R2.7).
- **`pipe(docs, batch_size)`:** spaCy calls this from `nlp.pipe`. The component reads every `Doc` in the batch (with the GIL), makes one Rust call for the batch (GIL released once), then writes spans.
- **Threads inside a batch** (Q14): the Rust call could match the batch's documents on several threads (`std::thread::scope`, no new dependency), keeping output identical and in order. M6 builds the single-threaded batch call and measures it; threads are decided afterwards.
- **`n_process`:** spaCy starts worker processes (spawn on Windows and macOS), so the component must pickle. It pickles its config, and each worker reopens the indexes from their paths. The indexes are memory-mapped, so workers share the operating system's page cache instead of each holding a copy. M6 tests `nlp.pipe(..., n_process=2)` on Windows.

**Measuring P6, P7 and P9** (a script under `tools/compare`, in its pinned environment; not in the package):

- The same text through the same pipeline twice, once with `medspacy_quickumls` and once with `speed_metal_oxide`, on the same synthetic vocabulary (QuickUMLS's index built from the same RRF files, as in M3).
- Time each component separately (iterate `nlp.pipeline` with `perf_counter_ns`), and report QuickUMLS's share p, the component's share, and total speedup.
- P6: `spacy.blank("en")` with medspaCy's PyRuSH sentence splitter and context. P7: `en_core_web_sm`. P8 (transformer pipelines) isn't measured (Q17).
- P9: the three-part split from section 1, per 500-token note.
- At least two vocabulary sizes, since p depends on vocabulary size. Real UMLS stays in M10.

## 6. Packaging and versions

| | Optional extra `speed-metal-oxide[spacy]` | Separate package |
|---|---|---|
| Install | `pip install speed-metal-oxide[spacy]` | Two packages |
| Releases | One | Two, version-matched |
| Isolation from spaCy versions | Module imports spaCy only when used | Full |

**Decided: the optional extra** (Q16). The component is a thin pure-Python module, and the main product (R3.6) shouldn't need a second package.

- **Registration:** a `spacy_factories` entry point (`speed_metal_oxide = "speed_metal_oxide.spacy_component:make_component"`), so `nlp.add_pipe("speed_metal_oxide")` works without an import, plus the usual `@Language.factory` decorator in the module. Importing `speed_metal_oxide` itself never imports spaCy.
- **medspaCy** isn't a dependency. It's only needed in `tools/compare`.
- **spaCy versions:** `spacy>=3.8.13,<4` (Q22). CI tests the lowest and the newest. 3.8.13 has Python 3.11 wheels for every platform we build for.
- **Python 3.11** stays the floor (R1.8). The bindings stay `abi3-py311`.
- **Dev dependencies:** spaCy (no models) goes into the dev group, so `uv run pytest`, pyright and stubtest cover the component. This affects only the repo's development environment, not users installing from PyPI. Tests that need `en_core_web_sm` live only in `tools/compare`. Risk: strict pyright may report unknown types from spaCy. If so, the task file says how far to relax it for that one module.

## 7. Serialization and reloads

Options for `nlp.to_disk`:

| | Saves | Portable | Notes |
|---|---|---|---|
| a | Settings and paths in `config.cfg` only | No | Small |
| b | a, plus each index's identity (size and checksum from the header) in the component's folder | No | `from_disk` warns if a path now holds a different index |
| c | a, plus copies of the index files | Yes | GBs per pipeline, and it would copy UMLS-derived data into a package that may be shared (license) |

**Decided: b** (Q15). Paths can use spaCy config variables (`${paths.findings_index}`), so a saved pipeline can be pointed at another machine's indexes when loaded. `from_bytes` and `to_bytes` follow the same rule, without copying the index.

**Reloads:** the component's `reload()` calls `Vocabulary.reload()` once per distinct vocabulary and returns which sources changed. Calls already running keep their snapshot, and the next `Doc` sees the new index (M5's per-call snapshot). With `n_process`, each worker has its own vocabularies, so a reload in the parent doesn't reach workers. That's documented, not solved, in M6.

## 8. Testing

- **No large models:** build `Doc`s by hand with `Doc(nlp.vocab, words=..., spaces=..., pos=..., lemmas=...)` on `spacy.blank("en")`, with synthetic vocabularies from the existing fixtures. Each test names its reference section.
- **Handoff equivalence:** the private array method gives the same groups as the Rust core's `match_tokens` on the same tokens, exported from the `Doc` the way `crates/cli/examples/match_tokens.rs` replays saved spaCy tokens. Random `Doc`s, in the property style of `extractor_tests.rs`; both `ignore_syntax` values; one and several sources.
- **Span writing:** the component's spans and attributes match the groups the array method returns, in both output modes.
- **Handoff edge cases:** non-ASCII text (offset conversion), whitespace tokens, empty `Doc`, a `Doc` with no POS or lemmas, negation lemmas, `is_stop` on and off.
- **Behavior:** group mode is the default; ents mode with existing entities and `overwrite_ents`; labels are bare concept IDs with several sources; `{source}` span groups; each same-offset span reads its own values, also after a DocBin round trip; attributes are read-only; no `umls_matches` extension registered; no shared mutable defaults; output identical across runs (R8.6).
- **Pipeline round trips:** `to_disk`/`from_disk` (source order kept, identity check warns), `nlp.pipe` with `batch_size`, `n_process=2`, a registry-function `extractor`.
- **Against medspaCy** (in `tools/compare`, `en_core_web_sm`): the M3 fixtures through both components with identical settings, `result_type = "ents"`, and NLTK's stopword list. Differences must be explained by reference §8, D12 or section 4, as in M3. Port medspaCy's own QuickUMLS tests (threshold 1.0 with a typo gives no entities, span groups) to synthetic vocabularies.

## TODOs after M6

Not part of M6. Recorded here so they aren't lost; the maintainer decides when each one gets a milestone.

1. **`CCONJ`** (lower priority): evaluate also treating `CCONJ` as a span edge, using the M6 comparison. It would be a documented deviation (D12).
2. **Sentence boundaries (Q7).** Low-priority, unscheduled performance experiment for an opt-in boundary check. On documents with sentence starts already marked, count the retrieval calls that cross a boundary after the current span filters and total their time in milliseconds per document. Compare default settings with `ignore_syntax=True`. If the potential savings warrant a trial, cap windows at sentence boundaries within one document-level call and measure end-to-end latency with the option on and off. Include segmentation time when boundaries must be computed solely for matching.
3. **Threads inside a batch:** decide from M6's measurements.
4. **All concepts on one span:** a vocabulary-neutral attribute such as `span._.concepts`, only if users ask for one after `umls_matches` is gone.
5. **Reload in worker processes:** a way for `reload()` to reach `n_process` workers, if needed.

## What M6's task file should contain

**Steps:**
1. Core: `Token.is_stop` and its check, with tests.
2. Bindings: the private `_match_token_array` method on `Extractor`, with its batch form; updated stubs; R12.2-safe errors. No public token API.
3. `python/speed_metal_oxide/spacy_component.py`: factory, config handling, extension registration, group and ents output, `pipe`, pickling, `to_disk`/`from_disk`, `reload()`.
4. `pyproject.toml`: the `spacy` extra, the `spacy_factories` entry point, spaCy in the dev group.
5. Tests (section 8).
6. `tools/compare`: the medspaCy comparison and the P6, P7 and P9 timing script; results in `tools/compare/results/`.
7. Fill in P6, P7 and P9 in `performance-predictions.md` under "What happened", and mark P8 as not measured, by decision (Q17).
8. Notes file `docs/notes/M6-spacy-component.md` with measurements and any new QuickUMLS/medspaCy bugs found. It also carries section 4's three lists (replaces 1:1, breaking changes, deviations), kept current as built, each item with the setting or test that shows it. Any behavior change during M6 updates the lists in the same step. M6.5 writes the migration guide from them.

**Measurements:** P9 split per 500-token note; P6 and P7 component shares and speedups at two vocabulary sizes; `n_process=2` memory per worker.

**Allowed dependencies:** `spacy>=3.8.13,<4` (optional extra and dev group). Nothing new in Rust: PyO3's buffer support is already there. No `numpy` or `rayon` crates. medspaCy, `en_core_web_sm` and NLTK data only in `tools/compare`.

**Out of scope:** everything under [TODOs after M6](#todos-after-m6); a public token API; a label setting; `umls_matches` or any replacement for it; a flat config form; a stopword list shipped in the repo; copying index files in `to_disk`; P8 and transformer pipelines; `medspacy.load` integration; spaCy 4; real UMLS measurements (M10); GeoNames (M9); retrieval changes (D13); the migration guide itself (M6.5).
