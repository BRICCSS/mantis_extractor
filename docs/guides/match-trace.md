# Why did this span win?

In the text `é AMBER spindlx`, the matcher finds both an exact one-word match and a plausible two-word match. With the default score-first overlap rule, only `AMBER` survives. Here is how to reproduce that decision from the repository root with `uv run pytest tests/python/test_match_trace.py`. The example uses the [synthetic vocabulary](../../crates/core/tests/fixtures/synthetic/MRCONSO.RRF).

## From text to candidate terms

```pycon
>>> from pathlib import Path
>>> from speed_metal_oxide import Matcher
>>> fixture = Path("crates/core/tests/fixtures/synthetic")
>>> matcher = Matcher.from_rrf(fixture / "MRCONSO.RRF", fixture / "MRSTY.RRF", lowercase=True)
>>> text = "é AMBER spindlx"
>>> def match(**options):
...     return matcher.match(text, window=2, threshold=0.8, **options)

```

The built-in tokenizer produces three tokens, `é`, `AMBER` and `spindlx`. With a two-token window and the default three-character minimum, the one-character `é` is too short on its own. The lowercase index and query normalizer give the following windows, in generation order. NFKD represents `é` as `e` followed by U+0301. [Tokens](../../crates/core/src/tokens.rs) · [Spans](../../crates/core/src/spans.rs) · [Normalization](../../crates/core/src/normalize.rs)

| Original span | Normalized query | Terms reaching Jaccard 0.8 |
| --- | --- | --- |
| `é AMBER` | `e` + U+0301 + ` amber` | None |
| `AMBER` | `amber` | `amber` (1) |
| `AMBER spindlx` | `amber spindlx` | `amber spindle` (10/12) |
| `spindlx` | `spindlx` | None. Against `spindle` it shares 4 of 6 trigrams in their union. |

For the two-word query, only the final trigram changes, from `dle` in the indexed term to `dlx` in the input. Each string has 11 trigrams. Ten are shared and the union contains 12, so the term clears the threshold. Rescoring also gives 10/12 because these strings have no repeated trigrams. [Retrieval and scoring in the architecture guide](../architecture.md#matching-a-document)

## From candidate terms to the returned interval

First ask for all groups with `best_match=False`. The exact term links to one concept. The two-word term links to two concepts at the same score. Its preferred entry ranks first.

```pycon
>>> groups = match(best_match=False)
>>> for group in groups:
...     print([(m.term, m.concept_id, m.preferred, round(m.similarity, 3)) for m in group])
[('amber', 'C9000011', True, 1.0)]
[('amber spindle', 'C9000002', True, 0.833), ('amber spindle', 'C9000001', False, 0.833)]

```

Both groups begin at the same position. The default `best_match=True` keeps the group with the highest top score first. Once it keeps `AMBER` at 1.0, the two-word group overlaps that interval and drops out. Change only the overlap priority to `length` and the longer interval wins, retaining both of its concepts.

```pycon
>>> def intervals(groups):
...     return [
...         (g[0].start, g[0].end, text[g[0].start : g[0].end], [m.concept_id for m in g])
...         for g in groups
...     ]
>>> intervals(match())
[(2, 7, 'AMBER', ['C9000011'])]

>>> intervals(match(overlapping_criteria="length"))
[(2, 15, 'AMBER spindlx', ['C9000002', 'C9000001'])]

```

The offsets select the **original spelling**. In Rust the same two intervals are byte ranges `3..8` and `3..16`, because the leading `é` occupies two UTF-8 bytes. In Python the start is character 2 and the end is exclusive. [Match entries and ranking](../../crates/core/src/matcher.rs) · [Overlap resolution](../../crates/core/src/extractor.rs) · [Python conversion](../../crates/python/src/lib.rs)
