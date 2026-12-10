# M6 notes: the spaCy component

Task: [tasks/M6-spacy-component.md](../tasks/M6-spacy-component.md). Design: [M6-design-proposal.md](M6-design-proposal.md), decisions Q1–Q22.

## Summary

- **Component.** `nlp.add_pipe("speed_metal_oxide", config=...)` runs one `Extractor` over the `Doc`'s spaCy tokens and writes the results to `doc.spans["medspacy_spans"]` (default) or `doc.ents`. spaCy finds it through a `spacy_factories` entry point, without an import. Importing `speed_metal_oxide` doesn't import spaCy.
- **Handoff.** The component passes `doc.to_array(...)` (nine columns) to a private `Extractor` method, which reads it with PyO3's buffer protocol and returns token indices with each group. The bindings never import spaCy. Matching through the array takes the same time as `Extractor.match` on the text.
- **Core.** `Token.is_stop` marks a stopword like an entry in `SpanRules.stopwords`. `IndexInfo` gained `checksum`, for the saved-pipeline identity check.
- **Span attributes are read-only getters** (Q21, decided during M6). spaCy 3 stores a plain extension value under the attribute name and character offsets only, so spans with the same offsets share values, even in different span groups. In group mode every concept for one piece of text has such a span. Each match's data is stored once on the `Doc`, keyed by offsets, label and source (`span.id_`), and every span reads its own. medspaCy has the collision; this component doesn't.
- **Comparison with medspaCy.** 386 M3 configurations × 12 documents in ents mode: each component's entities equal the first-entry projection of M3's groups in every case. All 522 document runs that differ are explained by M3's labels (tied-synonym ordering, D12 item 1; normalized rescoring, D12 item 3). Shared entities have identical scores.
- **Speed.** The component alone is 4.8–5.0× faster than medspaCy's in both pipelines. Pipeline speedups on dense synthetic notes: P6 2.2× and 3.2×, P7 3.1× and 4.0× (10,000 and 100,000 terms).
- **Found during M6:** spaCy releases before 3.8.13 sort config sections by name, losing source order (the floor is now 3.8.13, Q22); unbounded batch memory (now capped); medspaCy's component can't be pickled, so it can't use `n_process` on Windows; medspaCy can't be installed next to spaCy 3.8 on Python 3.11.

## Using the component

One source:

```python
import spacy

nlp = spacy.load("en_core_web_sm")
nlp.add_pipe("speed_metal_oxide", config={"sources": {"umls": {"index": "data/umls.smo"}}})
doc = nlp("Amber spindle near the cinder whorl.")
for span in doc.spans["medspacy_spans"]:
    print(span.text, span.label_, span._.source, span._.similarity, span._.categories)
```

Several sources, with settings per source and component settings:

```python
nlp.add_pipe(
    "speed_metal_oxide",
    config={
        "sources": {
            "findings": {
                "index": "data/findings.smo",
                "threshold": 0.8,
                "accepted_categories": ["T901", "T902"],
            },
            "devices": {"index": "data/devices.smo", "window": 4},
        },
        "span_group_name": "concepts_{source}",  # one span group per source
    },
)
```

A ready-made `Extractor` from a registered function (it pickles for `n_process` through the same function; `reload()` isn't available, so reload its `Vocabulary` objects directly):

```python
from spacy.util import registry
from speed_metal_oxide import Extractor, Source, Vocabulary


@registry.misc("my_project.make_extractor.v1")
def make_extractor(index: str) -> Extractor:
    return Extractor([Source(Vocabulary.open(index), "umls", threshold=0.8)])


nlp.add_pipe(
    "speed_metal_oxide",
    config={"extractor": {"@misc": "my_project.make_extractor.v1", "index": "data/umls.smo"}},
)
```

The saved `config.cfg` (paths shortened; `${paths.…}` variables work as usual):

```ini
[components.speed_metal_oxide]
factory = "speed_metal_oxide"
extractor = null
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
index = "data/findings.smo"
threshold = 0.8
accepted_categories = ["T901", "T902"]

[components.speed_metal_oxide.sources.devices]
index = "data/devices.smo"
window = 4
```

Source order is the order of the `sources` table, and it survives `config.cfg` (Q22). Per-source keys: `Source`'s keyword arguments, plus `index` (and `validate`) or `mrconso` and `mrsty` (and `language`, `lowercase`, `normalize_unicode`). Sources with the same index path (or the same RRF files and build options) share one `Vocabulary`. Relative paths resolve against the current working directory. `cross_source = null` means none in group mode and `"source_order"` in ents mode.

Example `Doc`, group mode (synthetic fixture, the configuration above, `spacy.blank("en")`):

```
'amber spindle'  C9000002  findings  1.0   ('T902', 'T920')  True
'amber spindle'  C9000001  findings  1.0   ('T901', 'T920')  False
'cinder whorl'   C9000001  findings  1.0   ('T901', 'T920')  True
'amber spindle'  C9000002  devices   1.0   ('T902', 'T920')  True
...
```

The two "amber spindle" spans from `findings` have the same offsets and each reads its own categories and preferred flag. In ents mode (`result_type = "ents"`, one source), `doc.ents` holds one entity per span, the group's first entry: `('spindle', 'C9000003')`, `('cinder whorl', 'C9000001')`, `('amber spindle', 'C9000002')` for "Amber spindle near the cinder whorl, then amber spindle."

Attributes on every span the component writes: `similarity`, `concept_id` (the label), `source` (also `span.id_`), `qualified_id` (`"source:concept_id"`), `categories` and its alias `semtypes` (tuples), `term`, `preferred`. They are read-only. Spans the component didn't write read `similarity = -1.0` and `None` for the rest.

`reload()` reloads each distinct vocabulary once and returns the sources whose index changed. `n_process` workers keep the indexes they opened.

## Compatibility with medspaCy

The lists from proposal §4, updated to what was built. M6.5 writes the migration guide from them. "medspaCy" is `medspacy_quickumls` from `medspacy-quickumls` 3.2.

### Replaces 1:1

| Item | Shown by |
|---|---|
| Settings `threshold`, `window`, `similarity_name`, `min_match_length`, `keep_uppercase`, `overlapping_criteria`, `accepted_semtypes` (per source) | `test_every_setting_reaches_the_extractor`; the comparison passes them unchanged |
| `best_match`, `ignore_syntax`, `result_type` values `"ents"` and `"group"`, `span_group_name` with default `"medspacy_spans"` | `test_every_setting_reaches_the_extractor`, `test_ported_span_group_output` |
| Span label = concept ID; `span._.similarity` | `test_labels_are_bare_concept_ids`, `test_ported_match_sets_similarity_and_concept_id` |
| Ents mode: first entry of a group wins, overlapping spans skipped in output order, existing entities kept | `test_ents_mode_*`; comparison (every component output equals that projection of its engine's groups) |
| Spans cross sentence boundaries; `CONJ` (not `CCONJ`) stops spans | `test_pos_rules_use_spacy_tags` |
| A typo at threshold 1.0 gives nothing | `test_ported_typo_with_threshold_one_gives_nothing` |

### Breaking changes

| Change | What to do | Shown by |
|---|---|---|
| Factory `"medspacy_quickumls"` is `"speed_metal_oxide"`; settings per vocabulary sit under `sources.<name>` | Rewrite the `add_pipe` call | `tools/compare/compare_spacy.py` (`component_config`) |
| `quickumls_fp` is `sources.<name>.index`, a different index format | Build an index once (CLI or `build_index`) | `test_to_disk_round_trip_keeps_source_order` |
| No bundled sample vocabulary | Always give a source | `test_invalid_configs_name_the_key` |
| **Default `result_type` is `"group"`** (the maintainer's, burgersmoke's, decision) | Read `doc.spans["medspacy_spans"]`, or set `result_type = "ents"` | `test_group_mode_is_default_and_equals_raw_groups` |
| `span._.umls_matches` is removed | Read the span's own attributes; all concepts for one text are the spans in the group with the same offsets | `test_extensions_registered_without_umls_matches` |
| `span._.semtypes` is a tuple, not a set | Replace set operations | `test_semtypes_is_a_tuple_equal_to_categories` |
| **Span attributes are read-only** (Q21) | Keep your own data instead of assigning to `span._.similarity` or `span._.semtypes` | `test_attributes_are_read_only` |
| **medspaCy's QuickUMLS component and this one can't run in one process** (Q21): ours replaces `similarity` and `semtypes` with getters | Replace the component, don't run both | `compare_spacy.py` runs each in its own process |
| **Needs spaCy 3.8.13 or later** (Q22) | Upgrade spaCy. On Python 3.11, medspaCy 1.3.1 can't be installed next to spaCy 3.8 (its PyRuSH dependency requires spaCy below 3.8 there), so pipelines that keep other medspaCy components need Python 3.12 or later | `spacy-lowest` CI job |
| `verbose` is removed (R12.2) | Drop the setting | — |
| No `medspacy.load(...)` integration | Use `nlp.add_pipe` | — |

### Deviations and non-breaking changes

| Deviation | What users notice | Reproduce medspaCy? | Shown by |
|---|---|---|---|
| Tied synonyms ordered by preferred flag, then term text (D12 item 1) | Occasionally a different concept in ents mode | No | Comparison: 340 + 32 document runs, M3 label "ordering" |
| Rescoring compares normalized forms (D12 item 3) | Some extra matches on accented text | No | Comparison: 150 + 32 document runs, M3 label "normalization" |
| Spans stop at invalid middle tokens (D12 item 2) | Fewer spans across punctuation | `stop_at_invalid_middle = false` | `comma-strict` probe in the comparison |
| Stopwords from spaCy's `is_stop` | Different span edges near common words | `use_spacy_stopwords = false`, `stopwords` = NLTK English plus `time` | `test_is_stop_on_and_off`; the comparison uses this |
| Every category accepted by default | More spans unless `accepted_semtypes` is set | Set medspaCy's `ACCEPTED_SEMTYPES` list | — |
| Ents mode with several sources resolves overlaps by source order | Only with several sources | One source behaves as before | `test_ents_mode_takes_first_entry_and_skips_overlaps` |
| Each span's attributes are its own (Q21). In medspaCy, spans with the same offsets share one set of values, even in different span groups, so `similarity` and `semtypes` can belong to another concept | Correct values where medspaCy's were wrong | No | `test_concepts_sharing_text_have_identical_offsets_and_own_values`, `test_one_concept_from_two_sources_reads_its_own_values` |

Additions with no effect on a single-source pipeline: several sources; `_.concept_id`, `_.source`, `_.qualified_id`, `_.categories`, `_.term`, `_.preferred`; `span.id_` = source; `overwrite_ents`; the `{source}` span-group placeholder (one group per source, so no `_.source` filter is needed; separate groups organize results but aren't what keeps values apart); a registry-function `extractor`; `reload()`; values that survive `DocBin`, `Doc.to_bytes` and `Span.as_doc(copy_user_data=True)`; **`nlp.pipe(..., n_process=...)` works** (medspaCy's component holds a SWIG SimString object that can't be pickled, so its workers never start on Windows).

## Comparison with medspaCy

[tools/compare/results/spacy-component.md](../../tools/compare/results/spacy-component.md), from [compare_spacy.py](../../tools/compare/compare_spacy.py), in the `smo-compare` environment (spaCy 3.8.7, `en_core_web_sm` 3.8.0, `PYTHONHASHSEED=0`).

- 386 configurations (M3's grid plus the two comma probes) × 12 M3 documents = 4,632 document runs, ents mode, identical settings, QuickUMLS's stopwords.
- `en_core_web_sm` gives exactly M3's saved tokens.
- medspaCy wrote 5,260 entities and speed_metal_oxide 5,442; 4,706 have the same offsets and label, with score difference 0.
- Each component's entities equal the first-entry projection of M3's groups for its engine, in all 4,632 runs. So the component adds nothing to the core's results and medspaCy's adds nothing to QuickUMLS's.
- 4,110 runs are identical. The 522 that differ all have M3-labeled group differences for the same configuration and document: ordering (340), normalization (150), both (32). Unexplained: 0.

## Measurements

[tools/compare/results/spacy-timing.md](../../tools/compare/results/spacy-timing.md). Intel Core i9-12900K, 128 GB, Windows 11 Pro. Synthetic vocabularies of 10,000 and 100,000 terms; 200 synthetic notes of about 545 tokens, very dense in matches (about 230 groups per note).

| | 10,000 terms | 100,000 terms |
|---|---|---|
| P7 (`en_core_web_sm`): pipeline speedup, QuickUMLS share p | 3.1×, 84% | 4.0×, 94% |
| P6 (blank + PyRuSH + context, spaCy 3.7.5): pipeline speedup, p | 2.2×, 68% | 3.2×, 86% |
| Component alone (both pipelines) | 4.8–5.0× | 4.9–5.0× |
| P9 read (`to_array` + decode) | 0.28 ms | 0.32 ms |
| P9 write, ents mode (≈240 entities) | 0.90 ms | 1.0 ms |
| P9 write, group mode | 9.9 ms (4,705 spans) | 85 ms (27,983 spans) |
| `n_process=2`, peak working set per worker | 151–154 MiB | 356–370 MiB |

Verdicts are in [performance-predictions.md](performance-predictions.md): P6 held by its test but at the low end; P7 borderline (4.04× at 100,000 terms, just above the 4× bound, because these notes are so dense); P8 not measured (Q17); P9 held in ents mode, and in group mode its cost grows with concept spans (2–4 µs each).

`pipe()` first held every match of a spaCy batch (default 1,000 `Doc`s) as Python objects before writing: on these notes peak memory grew by about 13 MB per `Doc` in the batch. It now makes one Rust call per 32 `Doc`s and frees each call's matches before the next: peak 563 MB at any batch size, against 956 MB at 64 and more beyond.

## Tests

- **Rust:** `caller_marked_stopwords_act_like_listed_ones` (spans.rs). Existing tests unchanged; 91 pass, 7 ignored (slow).
- **Python:** `tests/python/test_spacy_component.py`, 55 tests; whole suite 99 passed, 1 skipped (slow).
  - Handoff equivalence: 301 `Doc`s (300 seeded random ones with non-ASCII words, whitespace tokens, brackets, numbers, random POS tags including `CONJ` and `CCONJ`, random and negation lemmas, some without POS or lemmas) replayed through `crates/cli/examples/match_tokens.rs` (now reading `is_stop` and a null `pos`). 8 configurations (`ignore_syntax`, `stop_at_invalid_middle`, `best_match`) × `is_stop` on and off × one source and two source orders; over 2,000 entries compared.
  - Batch call equals single calls; edge cases (non-ASCII, whitespace tokens, empty `Doc`, no POS or lemmas, POS rules, `is_stop`); 9 malformed arrays and bad offsets fail without the text; empty arrays of any shape.
  - Span writing in both modes against the private call's groups; same-offset spans; labels; `{source}` groups; appending to an existing group; ents mode with and without `best_match`, existing entities and `overwrite_ents`; `cross_source` in group mode.
  - Extensions: no `umls_matches`, read-only, `semtypes` tuple, defaults for other spans, `DocBin`/`Doc.to_bytes` round trips, `Span.as_doc`.
  - Config: every setting, 12 invalid configurations, relative paths, shared vocabularies, a registry `extractor` and the settings it excludes.
  - Pipelines: `to_disk`/`spacy.load` keeping a source order that isn't alphabetical (in `config.cfg` and after loading), `to_bytes`, identity warning, `pipe` at batch sizes 1, 3 and 1,000, `n_process=2` (runs on Windows), pickling, `reload()`.
  - Determinism across runs and 4 threads; packaging (entry point without import; `import speed_metal_oxide` doesn't import spaCy); errors and warnings without text; three ported medspaCy tests.
- **CI:** new `spacy-lowest` job installs the floor of the `spacy` extra (read from `pyproject.toml`) and runs the component tests. Run locally with spaCy 3.8.13, thinc 8.3.12 and confection 1.3.2 (the lowest each allows): 55 passed. spaCy 3.8.13 has CPython 3.11 wheels for Linux x86_64, the only platform `wheel.yml` builds. With spaCy 3.8.2, the first 3.8 release that isn't yanked, the source-order test fails: its config files still sort sections by name.

## Deviations

From the task file, checked against `git diff`:

1. **Span attributes are getters over stored match data** (Q21), not plain values; task step 8 and proposal §3 were updated with the maintainer's decision.
2. **spaCy floor raised to 3.8.13** (Q22, maintainer's decision). Source order is the order of the `sources` table, and the proposal said to fall back to an explicit `source_order` list if that order didn't survive `to_disk`. Config sections keep their order only with confection 1.3.2 or later, which spaCy first requires in 3.8.13; spaCy 3.7 and 3.8 up to 3.8.11 sort them by name when writing and reading. A `source_order` setting was built and then dropped by the maintainer in favor of the higher floor. Users who want an order independent of the table can add one component per source with its own span group name.
3. **`pipe()` makes one Rust call per 32 `Doc`s**, not one per spaCy batch (proposal §5), to bound memory (see Measurements).
4. **State file.** `to_disk` writes `component.json` with the index identities.
5. **Additions outside the component:** core `IndexInfo.checksum` (public field, filled from the header's body CRC; the CLI's output doesn't change); private `Vocabulary._identity()` and module function `_negation_words()` in the bindings; `retrieval-eval texts` to export its synthetic texts; `is_stop` and a nullable `pos` in the `match_tokens` example.
6. **RRF sources with the same files and build options share one `Vocabulary`**, like index paths.
7. **With `extractor`,** `cross_source`, `stopwords`, and `stop_at_invalid_middle` are errors (the `Extractor` has its own), and `reload()` raises.
8. **The decoder names the row that goes backwards** when token offsets overlap.
9. **P6 ran in a clone of `smo-compare`** on spaCy 3.7.5; `environment.yml` is unchanged (see Questions).

## Dependencies

- Python: `spacy>=3.8.13,<4` as the `spacy` extra and in the dev group (`uv.lock` regenerated: spaCy 3.8.18). No new runtime dependency for the base package.
- Rust: none.
- `tools/compare`: the wheel built from this repository. medspaCy 1.3.1 (and PyRuSH 1.0.13) only in a local clone for P6; not added to `environment.yml`.

## Questions

1. **P6 environment.** medspaCy 1.3.1 needs PyRuSH 1.0.13, which requires spaCy below 3.8 on Python 3.11, while `smo-compare` pins spaCy 3.8.7 (and M3's results depend on it). Options: keep the clone recipe in the README (done now); add a second environment file for P6; or move to Python 3.12, where PyRuSH allows spaCy 3.8 (needs a new SimString build and a rerun of M3). Recommendation: a second environment file, so P6 is reproducible without changing M3's pins. Since the floor became 3.8.13 (Q22), the P6 run on spaCy 3.7.5 used a spaCy the component no longer supports (it still ran correctly there). A second environment file on Python 3.12 would test P6 on a supported spaCy, if medspaCy's SimString packages install there; not yet tried.
2. **Docs per Rust call.** Confirm 32 as the cap in `pipe()`, or prefer a cap by tokens.
3. **`IndexInfo.checksum`** is a new public field of the core's `IndexInfo`. Confirm, or prefer a separate accessor.

## Suggested next steps

- M6.5: the migration guide, from the three lists above. Mention that medspaCy's same-offset values collide (and ours don't), that medspaCy's component can't use `n_process`, and that the component needs spaCy 3.8.13 (so Python 3.12 or later for pipelines that keep medspaCy's other components).
- Ents mode needs only each group's first entry, but the bindings build every entry as a Python object. A private "first entry only" flag would cut ents-mode memory and write time on dense output.
- A public helper to register the span attributes in a process that reads saved `Doc`s (`DocBin`) without creating the component.
- The proposal's TODOs after M6: `CCONJ`, stopping at sentence boundaries, threads inside a batch, an all-concepts attribute if users ask, reload reaching workers.
- Rerun P6 and P7 on real UMLS and real notes in M10, where the match density, and so p, will be lower.
