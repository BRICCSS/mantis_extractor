# Agreement with QuickUMLS on UMLS 2026AB (M10a)

Produced by [agreement_umls.py](../agreement_umls.py) on 2026-12-10, Speed Metal Oxide at commit `ac615f9` (release wheel). Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro. Aggregate numbers only; the per-document outputs hold UMLS strings and stay in the git-ignored work folder.

**Vocabulary.** UMLS release **2026AB**, every English row of MRCONSO, every semantic type, lowercase on, Unicode normalization off, one index per engine (the M10a indexes; see [docs/notes/M10a-umls-benchmarks.md](../../../docs/notes/M10a-umls-benchmarks.md)).

**Text and settings.** The first 1,000 MedMentions documents (title and abstract), parsed once by `en_core_web_sm` (spaCy 3.8.7, NER excluded); both engines match the same tokens. Jaccard 0.7, window 5, minimum length 3, score overlap criteria, syntax rules, every category, QuickUMLS's stopwords, `stop_at_invalid_middle = false`. QuickUMLS: medspacy_quickumls 3.2 `_match`; Speed Metal Oxide: the spaCy component's token-array path. Each engine ran in its own process with `PYTHONHASHSEED=0`, once with best match on and once off. QuickUMLS took 591 s for the 1,000 documents (both modes), Speed Metal Oxide 247 s.

**Labels.** Differences are counted by the M3 comparison ([compare.py](../compare.py) `compare_document`) and labelled:

- *ordering* (D12 item 1): only which tied synonym leads a concept (term and preferred flag), the order of entries whose ranks are sorted on both sides, or, with best match, which overlapping span wins although both engines found exactly the same candidates (concept IDs and similarities) around it.
- *normalization* (D12 item 3): the matched text changes under Unicode NFKD. This covers every similarity difference: the largest (0.36 with best match, 0.4 without) are all in this class.
- *duplicate*: with best match off, QuickUMLS returns the same group twice at one span and Speed Metal Oxide once. All 5 are the last token of a document matched on its own: QuickUMLS's last-token shortcut (reference §5a) and its window loop both emit it, as recorded in [M1's notes](../../../docs/notes/M1-core-matcher.md).
- *group-order*: the same groups in a different order.
- *unexplained*: anything else. **None.**

"Identical output" requires every field of every entry, in order, to be equal; "same spans and concepts" ignores order and tied synonyms.

## Best match on

- Documents: 1000; identical output: 67 (6.7%); same spans and concepts: 975 (97.5%)
- Groups: QuickUMLS 114168, Speed Metal Oxide 114174; with the same concept set at the same span: 114115
- Spans found by both: 114115; QuickUMLS only: 53; Speed Metal Oxide only: 59; shared spans with different concept sets: 0
- Concept pairs compared: 454924; similarity difference mean 2.512193559489371e-06, max 0.3571428571428571

| Difference | Label | Count |
|---|---|---:|
| entry-fields | normalization | 5 |
| entry-fields | ordering | 8294 |
| entry-order | ordering | 4729 |
| group-order | group-order | 65 |
| quick-only | normalization | 1 |
| quick-only | ordering | 52 |
| rust-only | normalization | 1 |
| rust-only | ordering | 58 |

Totals by label: group-order 65, normalization 7, ordering 13133

## Best match off

- Documents: 1000; identical output: 39 (3.9%); same spans and concepts: 995 (99.5%)
- Groups: QuickUMLS 165108, Speed Metal Oxide 165103; with the same concept set at the same span: 165103
- Spans found by both: 165103; QuickUMLS only: 0; Speed Metal Oxide only: 0; shared spans with different concept sets: 0
- Concept pairs compared: 659513; similarity difference mean 5.412351026850784e-06, max 0.4

| Difference | Label | Count |
|---|---|---:|
| entry-fields | normalization | 24 |
| entry-fields | ordering | 13476 |
| entry-order | normalization | 1 |
| entry-order | ordering | 7400 |
| group-count | duplicate | 5 |

Totals by label: duplicate 5, normalization 25, ordering 20876
