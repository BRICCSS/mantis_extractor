# M7a Part A: Candidates exactly at the threshold

## Summary

- **Confirmed.** QuickUMLS's SimString (pysimstring 1.3.0) drops candidates whose Jaccard similarity equals the threshold, because of floating-point rounding in its overlap bound. Speed Metal Oxide keeps them.
- **Documented** as D12 item 4, as the maintainer decided: document it, don't copy it. No library code changed.
- **Covered by tests instead of a comparison-harness case**, which the maintainer chose (see Deviations):
  - a Rust test and a Python test that Speed Metal Oxide keeps the candidate;
  - a pysimstring test in `tools/compare` that SimString drops it.

## What was confirmed

**The bound.** For Jaccard, SimString computes the trigram overlap a candidate needs as `ceil(a × (|X| + |Y|) / (1 + a))` in double precision. When the exact value is a whole number, the floating-point product can land just above it, and `ceil` adds one. For example:
- a = 0.9 with 9 and 10 trigrams gives 9.000000000000002, so 10 instead of 9;
- a = 0.9 with 19 and 19 gives 18.000000000000004, so 19 instead of 18.

A candidate exactly at the threshold has exactly the true bound in overlap, so it is never retrieved.

**Experiment** (`smo-compare` environment, synthetic strings only):
- I built a SimString database as QuickUMLS builds its own: trigrams, no begin or end marks, unicode. It held 1,503 random strings with no repeated trigram, so their sets and multisets are equal.
- I queried every string at each threshold and compared the result with exact similarities computed with fractions.

| Threshold | Pairs exactly at it | Not returned | Above it, not returned | Below it, returned |
|---:|---:|---:|---:|---:|
| 0.7 | 102 | 0 | 0 | 0 |
| 0.8 | 84 | 0 | 0 | 0 |
| 0.9 | 24 | 24 | 0 | 0 |
| 1.0 | 1,304 | 0 | 0 | 0 |

All 24 dropped pairs had 9 and 10 trigrams with 9 shared.

**Which sizes are affected**, from the bound itself, checking every sum of the two trigram counts up to 400:
- **0.9:** most sums that are multiples of 19 overshoot: 19, 38, 57, 76 and others. Some don't: 95, 171, 190 and others. Short terms are affected often.
- **0.8:** a few sums overshoot: 63, 126, 189, 207 and others. That means terms of about 30 characters or more.
- **0.7:** none.
- **1.0:** none. The bound `(|X| + |Y|) / 2` is exact in floating point.

This matches M7. At Jaccard 0.9, QuickUMLS returned 1 MedMentions group whose top entry was exactly 0.9 and Speed Metal Oxide returned 953. At 0.7 and 0.8 the counts agreed within 1.5%.

**The synthetic case in the tests.** The query `amber (whorl) spindlx` against the fixture term `amber (whorl) spindle` (C9000018): 19 trigrams each, 18 shared, union 20, Jaccard exactly 0.9.
- pysimstring returns nothing at 0.9 and the term at 0.89999.
- Speed Metal Oxide returns C9000018 at similarity 0.9 with the threshold at 0.9, and nothing at 0.9 + 1e-9.
- The test uses `best_match = false` and the term's category. With best match on, `amber` at similarity 1.0 wins the overlap.

## Changes

- `docs/decisions.md`: D12 item 4, and the shared second-paragraph sentence from the task: "(items 1–3), and the M7 benchmark found two more (items 4 and 5)".
- `crates/core/tests/core_matcher.rs`: `candidates_exactly_at_the_threshold_are_kept`.
- `tests/python/test_matcher.py`: `test_candidates_exactly_at_the_threshold_are_kept`.
- `tools/compare/test_simstring_threshold.py`: two tests, run with `python -m pytest tools/compare/test_simstring_threshold.py` in the comparison environment. One checks the arithmetic of the pair; the other checks that SimString drops it at 0.9 and returns it at 0.89999. Both pass.
- `tools/compare/README.md`: one paragraph pointing to that test.

**Checks:** all nine AGENTS.md commands and `uv run pytest tools/accuracy` pass.

## Deviations

1. **Tests instead of a comparison-harness case** (task step 2). The harness grid runs only thresholds 0.6, 0.74 and 0.76, and `compare.py` would label the new difference "unexplained". A harness case would have meant code changes and regenerating M3's published report, so I stopped and asked as the task says. The maintainer chose tests, which D12 allows ("covered by a test or a comparison-harness case").
2. **This branch was made from `main` before Part C was merged** (`0978590`; Part C is in `d9a0e0b`). Part C appended its tests to the end of `core_matcher.rs` and `test_matcher.py`. To keep the merge clean, Part A's tests sit in the middle of those files, next to the related threshold tests, so the two changes touch different places.
3. **The experiment script isn't committed.** The pysimstring test keeps one dropped case under test. The table above records the experiment's results.

## Questions

None.
