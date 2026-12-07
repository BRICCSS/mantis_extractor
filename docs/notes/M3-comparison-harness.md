# M3 comparison against QuickUMLS

## Summary

On 12 synthetic documents across 384 grid configurations and two diagnostic configurations, **8,635 groups agreed on character span and CUI set**. QuickUMLS produced 8,702 groups and Rust produced 8,989. Of 8,695 shared spans, 60 had different CUI sets. Seven spans appeared only in QuickUMLS and 294 only in Rust. The maximum and mean absolute score differences were both zero across 22,088 shared span/CUI pairs.

| Configuration family | Runs | QuickUMLS groups | Rust groups | Equal groups | Shared spans |
|---|---:|---:|---:|---:|---:|
| Jaccard | 96 | 1,566 | 1,618 | 1,564 | 1,564 |
| Dice | 96 | 1,955 | 2,023 | 1,953 | 1,953 |
| Cosine | 96 | 2,093 | 2,163 | 2,091 | 2,091 |
| Overlap | 96 | 3,042 | 3,138 | 2,982 | 3,042 |
| Exact comma probe, upstream behavior | 1 | 23 | 24 | 23 | 23 |
| Exact comma probe, strict Rust behavior | 1 | 23 | 23 | 22 | 22 |

The full table has one row per configuration. The raw JSON includes the saved spaCy tokens and both engines' ordered groups. Each configuration uses the same 12 documents, so the totals count repeated observations. [Per-configuration report](../../tools/compare/results/report.md) · [Raw JSON archive](../../tools/compare/results/raw.zip)

The runner calls the component's document-level entry point with both switches explicitly. On `shared`, turning off best-match increased QuickUMLS's group count from one to three (`r000` to `r016`). On `stopword`, ignoring syntax admitted the two full spans starting at offsets 0 and 13 (`r000` to `r008`).

A second conda environment and a clean copy of the source reproduced all four saved result files byte for byte. The built Windows wheel, source distribution and Rust core package file list exclude the harness. All nine repository checks passed, as did the two comparison tests for duplicate groups, disjoint CUI sets, changed ordering and a nonzero weighted score difference.

## Differences

Counts below are labeled events. A changed representative synonym and a resulting change in CUI order are separate events. Per-document records identify the actual spans, CUIs, values and reason. [Detailed comparison](../../tools/compare/results/report.json.gz)

| Label | Events | Example |
|---|---:|---|
| known-bug | 1 | At threshold 1, QuickUMLS matched `spindle, whorl` across the comma as C9000016 at [0, 14). Rust agreed with the invalid-middle check disabled. Its default strict rule stopped at the comma. |
| retrieval | 0 | Both engines retrieved `zzzzzy` for `zzzzy` at Jaccard 0.74 and excluded it at 0.76. The multiset retrieval score is 0.75. |
| scoring | 0 | Common span/CUI pairs had identical reported scores, including raw overlap counts as high as 19. |
| ordering | 1,179 | On `drovex` at Jaccard 0.6, QuickUMLS chose `droveb` for C9000012. Rust chose the equally similar preferred `drovec`, which moved this CUI ahead of the exact concept. In `r008`, the new leading score also changed which overlapping span survived. |
| normalization | 348 | For composed `éé`, QuickUMLS retrieved the decomposed term but rescored it against the composed query. A direct Jaccard probe returned 0 before query decomposition and 1 after. Rust reported C9000007. This also explains the extra CUI on the 60 shared spans. |
| unexplained | 0 | Every observed event has an attribution. |

## Unexplained

None in this corpus and grid.

## Reference corrections proposed

- Section 4 should distinguish the query passed to SimString from the string passed to QuickUMLS rescoring. Both database operations apply NFKD through `safe_unicode`. The rescoring call receives the pre-NFKD query and the candidate returned by the database. The minimal example is composed `éé` against its indexed form.
- The Windows run confirms the token-object versus integer-index mismatch described in §5a and §8.4. Both comma probes used identical spaCy annotations and QuickUMLS options.
- The published medspacy-quickumls 3.2 imports `pysimstring.simstring`. Record this backend when citing measurements against the 3.2 package. The separately installed medspacy-simstring 2.1 supplied the code used for the original reference.

## Deviations

The scripts batch the grid in one invocation. They store the common tokens once, and key both match files by configuration ID. This runs spaCy once per document and keeps the committed raw results small. The full machine-readable report uses gzip and the raw JSON uses ZIP. The reference-compatible grid and the strict diagnostic explicitly record the Rust-only invalid-middle setting. M3 required no changes to the product, package manifests or CI. The core and front-end offset edits in the working tree belong to M2.6.

## Dependencies and versions

Verified on Windows x64 with conda-forge Python 3.11.9, spaCy 3.8.7, en_core_web_sm 3.8.0, medspacy-quickumls 3.2, medspacy-simstring 2.1, pysimstring 1.3.0, medspacy-unqlite 0.9.8 and NLTK 3.10.4. The comparison used NLTK's English stopwords plus the upstream domain stopwords. The expanded options archive records every word. Rust used the CLI crate's existing dependencies. [Environment and reproduction commands](../../tools/compare/README.md)

## Questions

The maintainer can review whether the reference should document the pre-NFKD rescoring input and whether that upstream behavior is desirable for future matching. The fixture demonstrates the current effect independently of tokenization.

## Suggested next steps

Review the normalization example and the preferred-synonym tie before using aggregate agreement as a baseline for larger corpora.
