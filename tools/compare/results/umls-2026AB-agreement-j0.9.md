# Agreement with QuickUMLS on UMLS 2026AB at Jaccard 0.9 (M10b)

The M10a agreement run in [umls-2026AB-agreement.md](umls-2026AB-agreement.md), repeated at Jaccard **0.9**, the default since M10b, with QuickUMLS also at 0.9. Same vocabulary, indexes, documents (the first 1,000 MedMentions documents, parsed once by `en_core_web_sm`) and settings; only the threshold changed.

Produced by [agreement_umls.py](../agreement_umls.py) `--threshold 0.9` on 2026-12-13, Speed Metal Oxide built from the M10b Part B change on top of `44074be` (release wheel). Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro. QuickUMLS took 82 s for the 1,000 documents (both modes), Speed Metal Oxide 22 s; at 0.7 they took 591 s and 247 s, with older code for Speed Metal Oxide. Aggregate numbers only.

**Labels.** As in M10a (*ordering*, *normalization*, *duplicate*, *group-order*, *unexplained*), plus one new label:

- *threshold* (D12 item 4): every candidate that differs around the span is one Speed Metal Oxide keeps and QuickUMLS's SimString drops. The candidate's retrieval Jaccard (trigrams without begin or end marks, repeats counted, the span's text without determiners as in reference §5a) is exactly 0.9, and SimString's bound, `ceil(a × (|X| + |Y|) / (1 + a))` computed in floating point, asks for one more shared trigram. The reported similarity is rescored on trigram sets, so it isn't always 0.9: a term with two more trigrams than the span's 18 retrieves at 18/20 = 0.9 and can report 17/19 = 0.895 when both repeat a trigram, and a term that only repeats a trigram retrieves at 9/10 and reports 1.0.

*Unexplained*: **none.** Re-labelling the saved 0.7 runs with the new label gives M10a's totals exactly: no candidate there is exactly at 0.7.

**What changes at 0.9.** More documents have identical output (47.0% against 6.7% with best match; 39.0% against 3.9% without), because far fewer tied entries are left to order differently. Far fewer have the same spans and concepts (50.7% against 97.5% with best match), because D12 item 4 affects about half the documents at 0.9 and none at 0.7. With best match off, Speed Metal Oxide keeps 377 spans that QuickUMLS doesn't find and 820 shared spans with extra concepts, all at the threshold, and QuickUMLS finds no span or concept that Speed Metal Oxide misses. With best match on, 44 of the 47 spans found by QuickUMLS alone lost, in Speed Metal Oxide's best-match selection, to one of those extra candidates; the other 3 are normalization (2) and ordering (1), as at 0.7.

## Best match on

- Documents: 1000; identical output: 470 (47.0%); same spans and concepts: 507 (50.7%)
- Groups: QuickUMLS 102131, Speed Metal Oxide 102380; with the same concept set at the same span: 101428
- Spans found by both: 102084; QuickUMLS only: 47; Speed Metal Oxide only: 296; shared spans with different concept sets: 656
- Concept pairs compared: 226872; similarity difference mean 3.1484084165772515e-06, max 0.3571428571428571

| Difference | Label | Count |
|---|---|---:|
| cui-set | threshold | 656 |
| entry-fields | normalization | 2 |
| entry-fields | ordering | 53 |
| entry-order | ordering | 100 |
| group-order | group-order | 76 |
| quick-only | normalization | 2 |
| quick-only | ordering | 1 |
| quick-only | threshold | 44 |
| rust-only | normalization | 1 |
| rust-only | threshold | 295 |

Totals by label: group-order 76, normalization 5, ordering 154, threshold 995

## Best match off

- Documents: 1000; identical output: 390 (39.0%); same spans and concepts: 425 (42.5%)
- Groups: QuickUMLS 132670, Speed Metal Oxide 133043; with the same concept set at the same span: 131846
- Spans found by both: 132666; QuickUMLS only: 0; Speed Metal Oxide only: 377; shared spans with different concept sets: 820
- Concept pairs compared: 306025; similarity difference mean 4.866549184823836e-06, max 0.4

| Difference | Label | Count |
|---|---|---:|
| cui-set | threshold | 820 |
| entry-fields | normalization | 4 |
| entry-fields | ordering | 74 |
| entry-order | ordering | 143 |
| group-count | duplicate | 4 |
| rust-only | threshold | 377 |

Totals by label: duplicate 4, normalization 4, ordering 217, threshold 1197
