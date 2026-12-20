# Similarity measures

Speed Metal Oxide supports the four similarity measures that QuickUMLS supports. Pick one for each source, together with its threshold.

| Measure | Config name |
|---|---|
| Jaccard (default) | `jaccard` |
| Dice | `dice` |
| Cosine | `cosine` |
| Overlap | `overlap` |

## Choosing a measure

- Python: `similarity_name="dice"` on `match`.
- Command line: `--similarity dice`.
- Config file: `similarity = "dice"` in a source.

An unknown name is an error.

## Formulas

Each formula compares the character trigrams of a span of text (X) with those of a vocabulary term (Y). |X∩Y| is the number of trigrams they share.

| Measure | Similarity |
|---|---|
| Jaccard | \|X∩Y\| / (\|X\| + \|Y\| − \|X∩Y\|) |
| Dice | 2\|X∩Y\| / (\|X\| + \|Y\|) |
| Cosine | \|X∩Y\| / √(\|X\|·\|Y\|) |
| Overlap | \|X∩Y\| / min(\|X\|, \|Y\|) |

## Two scores for each match

Like QuickUMLS, Speed Metal Oxide computes each similarity in two ways:

1. **Finding candidates**, as SimString does. Each string is padded on the right to at least three characters, and its trigrams are a multiset: a trigram that repeats counts every time. Only terms that reach the threshold by this score are found.
2. **The score you see** on each match, as QuickUMLS computes it. The trigrams are a set with no padding, and a string shorter than three characters is its own single trigram. If either string is empty, the score is 0.

So the two scores can differ. For example, "aaaaab" and "aaaab" score 0.75 Jaccard when candidates are found, but report 1.0.

**Overlap reports a count.** For Overlap, the score you see is the raw number of shared trigrams, |X∩Y|, not divided by anything, so it can be greater than 1. QuickUMLS does the same, and Speed Metal Oxide keeps it for compatibility. The threshold still applies to the score used to find candidates, which is never greater than 1.

## Speed

The [prefix filter](choosing-a-threshold.md#thresholds-the-prefix-filter-serves) speeds up Jaccard, Dice and Cosine at high thresholds. It can't serve Overlap, which is slower at every threshold.

## More detail

- [QuickUMLS behavior reference](../reference/quickumls-behavior.md), sections 2 and 3: exactly how SimString and QuickUMLS compute each score.
- [Choosing a threshold](choosing-a-threshold.md): why the default is Jaccard 0.9.
- Code: `Measure` in [crates/core/src/similarity.rs](../../crates/core/src/similarity.rs).
