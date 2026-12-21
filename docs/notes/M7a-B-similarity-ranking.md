# M7a Part B: Rank entries by similarity first

## Summary

- **New option `rank_by_similarity`, on by default.** A group's entries sort by similarity first; the preferred flag only breaks ties. With the option off, the order is QuickUMLS's, exactly as before.
- **Where it is:** `MatchOptions` and `SourceOptions` in the core; `Matcher.match` and `Source` in Python; each source table of the spaCy component's config. It is not in the CLI or its config file (maintainer, 2026-12-11); they use the default.
- **QuickUMLS reproductions turn it off, and their results are unchanged.** I checked this three ways, all identical:
  - M3's saved tokens through the `match_tokens` example, against M3's saved output: byte for byte;
  - the M10a agreement run's Mantis Extractor side (1,000 MedMentions documents), against M10a's saved groups: byte for byte;
  - an M7 `--compat` run (all index, st21pv, 0.7), against M7's: the same groups in all 4,392 documents.
- **Measured on MedMentions.** Exact F1 at Jaccard 0.7 over all documents rose from 17.8 to 24.5 (all index, st21pv), 21.9 to 30.4 (no filter) and 22.1 to 29.3 (sources index). That is more than M7's offline estimate. Speed didn't change.
- **D12 item 5** documents the deviation.

## Design

**The option.** `rank_by_similarity: bool` sits next to `keep_uppercase` in `MatchOptions` and `SourceOptions`, and is carried through the engine's `Settings`, so it is per source, like the other matching settings. `stop_at_invalid_middle` is an extractor-wide span rule (D1, "Extractor settings"), so the new option couldn't go exactly beside it. Python exposes it wherever a source's settings are given: `Matcher.match`, `Source`, and the spaCy source tables (added to `_SOURCE_KEYS`).

**The orders** (`crates/core/src/matcher.rs`):
- `similarity_order`, the default: similarity descending, then preferred before not preferred, then concept ID, then term.
- `entry_order`, unchanged, with the option off: similarity plus one for a preferred term, descending, then concept ID, then term.
- At equal similarity the two agree. So the per-concept choice of synonym, which compares only equal similarities, is the same under both, and is unchanged.

**The best-match effect.** Best match still ranks groups by the first entry's similarity (`by_criteria` in `extractor.rs`). With the default, that is the group's highest similarity. With the option off, it can be a weaker preferred term's. The option's doc comments, `OverlappingCriteria::Score` and `CrossSource` say so. The test `similarity_first_order_changes_the_surviving_span` shows the effect. In "amber spindle", the long span has a synonym at 1.0 and a preferred term below 1.0, and "spindle" has a match at 1.0:
- With the default, the long span's key is 1.0. It ties with "spindle", and the longer span wins.
- With the option off, "spindle" wins, as `overlap_key_is_the_first_entry_similarity` still checks.

**The CLI** constructs options with the core default and a comment. The `match_tokens` example reads an optional `rank_by_similarity` from its options file, absent meaning `false`, because it replays QuickUMLS runs and M3's saved option files predate the option.

**Tests:**
- **Core (`matcher.rs`):**
  - the default is on, for both option structs;
  - QuickUMLS order with the option off (the existing test, now explicit);
  - the default changes the surviving span;
  - an all-equal tie (preferred, then concept ID) gives the same order both ways.
- **Core (`core_matcher.rs`):** `synonym_selection_and_group_ranking_have_distinct_priorities` sets the option off for its QuickUMLS assertions, with a comment, and now also checks the default order.
- **Core (`extractor_tests.rs`):** the test-only oracle gained the similarity-first order, written independently. The random equivalence tests draw the option.
- **Python:**
  - `test_synonym_and_group_priorities` sets it off explicitly;
  - new tests for `Matcher.match`, `Source` and the spaCy source table cover the default and both values;
  - the one-source equivalence test (P1) and the spaCy hand-off test run both values.

**Reproduction tools** set it off:
- `agreement_umls.py` and `compare_spacy.py`, on their Source or source table;
- `run.py --compat`, which now means both of QuickUMLS's rules (D12 items 2 and 5). The run metadata records `rank_by_similarity`.
- `compare.py`, `run_quickumls.py` and `grid.json` build no Mantis Extractor options themselves. Their runs go through the `match_tokens` example, which defaults to off.

## Measurements

UMLS 2026AB, `mantis-compare` environment, with a wheel from `ee60e08` plus this change. The same saved spaCy parse as M7 (same token digest), pinned as in M7 (`--affinity 4`). The queue was `target/m7a-b/run_all.sh` (git-ignored) and took 45 minutes. Then:

```
python tools/accuracy/score.py --runs target/m7a-b/runs --out target/m7a-b/out
```

Aggregate results, compared with M7, are in [the results file](../../tools/accuracy/results/medmentions-umls-2026AB.md#similarity-first-entry-order-m7a). Exact F1, all documents:

| Index, filter | 0.7 | 0.8 | 0.9 | 1.0 |
|---|---|---|---|---|
| all, st21pv | 17.8 → 24.5 | 23.3 → 26.1 | 27.1 → 27.5 | unchanged |
| all, none | 21.9 → 30.4 | 26.7 → 30.8 | 30.7 → 31.0 | unchanged |
| sources, st21pv | 22.1 → 29.3 | 28.5 → 31.3 | 32.3 → 32.7 | unchanged |

- **Overlap and document F1 rose by similar amounts.** At 0.7 there were about 2% fewer predictions, because more long spans survive best match.
- **Speed:** match time is within 5% of M7's in every run.
- **The synthetic M3 runs** with the option on: 104 of 386 runs changed, and the first concept changed in 126 of 8,989 groups.

## Deviations

- **Extra runs.** I also ran the sources index (st21pv), which the task didn't list. It is about 10 minutes and gives the measured value for M7's third estimate. I also ran one `--compat` run to check that the option off reproduces M7. At the maintainer's request I reran the own-tokenizer (`Matcher.match`) runs on the all index too, about 40 minutes: exact F1 at 0.7 rose from 15.0 to 20.6 (st21pv) and 19.4 to 26.8 (no filter), with match time within 9% of M7's.
- **Not rerun:**
  - `compare_spacy.py` (medspaCy against the component on the M3 fixtures). The spaCy hand-off test checks the component against the `match_tokens` example with the option off and on, and the example reproduces M3's output byte for byte.
- **`differences.py` and `run.py`:** I updated their docstrings only, to say that `--compat` now also sets the entry order. `tied()` still counts true ties under the new order, because two entries have the same similarity plus preferred flag exactly when both are equal.
- **The `match_tokens` example** reads the option from the options file, so a reproduction can opt in. Without it, the M3 option files would have needed a new key.

## Questions

1. Should the CLI and its config file get both options? Yes. The maintainer approved independent controls in the [M7b follow-up](../tasks/M7b-cli-match-options.md).
2. ~~Rerun the own-tokenizer runs?~~ Done at the maintainer's request; the numbers are in the results file. The M7 tables above that section still show QuickUMLS's entry order, and the new section says so.
