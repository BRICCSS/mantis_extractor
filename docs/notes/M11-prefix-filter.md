# M11: the prefix and signature filter in the library

Task: [docs/tasks/M11-prefix-filter.md](../tasks/M11-prefix-filter.md). Evidence behind it: [X3-prefix-signature.md](X3-prefix-signature.md).

## Summary

**Part A is done (2026-12-19): the weak gain on the 100,000-term synthetic vocabulary isn't a fault in the filter.** The filter speeds up retrieval there by 4.1×. But a few terms in that vocabulary belong to hundreds of concepts each, and most of the time goes to building a result for every one of them, which the filter doesn't touch. The filter's design doesn't need to change before Part B.

**Part B is done (2026-12-19): the filter is in the core library, and every limit on UMLS is met.** It is as fast as X3's experimental build (within 3%) and gives identical results. The index grows from 1,988 to 3,486 MiB, and building it takes 15 s longer. An index built without the filter matches as fast as before. The main cost to know about: a fully validated open now takes 6.4 s instead of 1.4 s.

## Part A: the weak gain on one synthetic vocabulary

**Method.** X3's `split` build, which times retrieval separately, with and without the filter data. Both sides include X3's faster trigram lookup. Jaccard 0.9, 200 notes per vocabulary, one process, not pinned, median of at least two processes of three passes each. A second build, used only for counting, gave the numbers per query. No library code changed.

| ms per note | Synthetic, 10,000 | Synthetic, 100,000 | UMLS abstracts |
|---|---:|---:|---:|
| Retrieval: CPMerge | 6.4 | 11.6 | 8.9 |
| Retrieval: filter | 2.0 | 2.8 | 0.94 |
| **Retrieval speedup** | **3.1×** | **4.1×** | **9.4×** |
| Rest of the Rust matcher, with the filter | 3.8 | 19.5 | 0.62 |
| Converting results to Python, with the filter | 0.4 | 5.3 | 0.03 |
| Whole call: CPMerge | 11.8 | 44.3 | 9.9 |
| Whole call: filter | 7.3 | 35.0 | 1.7 |
| **Whole call speedup** | **1.6×** | **1.3×** | **5.8×** |

The parts don't add up to the whole call. The rest (7 ms per note at 100,000 terms) wasn't timed separately.

| Per query, with the filter | Synthetic, 10,000 | Synthetic, 100,000 | UMLS abstracts |
|---|---:|---:|---:|
| Postings read | 0.9 | 5.5 | 195 |
| Full checks | 0.26 | 0.33 | 0.25 |
| Terms returned | 0.21 | 0.27 | 0.24 |
| **Results built, one per concept of each term** | 3.5 | **23.4** | 0.53 |

- **The filter is precise on all three.** It checks little more than it returns: 0.33 terms checked for 0.27 returned at 100,000 terms.
- **The cost is concepts per term.** A returned term brings about 87 concepts at 100,000 terms, 16 at 10,000 and 2.2 on UMLS. The vocabularies are alike on average (about 1.1 concepts per term). But the most shared term has 759 concepts at 100,000 terms and 93 at 10,000, and the synthetic notes mention such terms often.
- **No faster retrieval could help much there.** With retrieval at zero, the whole call would gain 1.4× instead of 1.3×.
- **X3's 1.7× was measured against the code before its faster lookup,** on other notes, so it isn't the same comparison as the 1.3× here.

**Could a real vocabulary behave this way?** Yes, if its text often names terms shared by very many concepts. Place names are the likely case, because many places share a name. It wasn't measured: the GeoNames data isn't on this machine. UMLS has terms with up to 636 concepts, but they hardly matter on these abstracts.

**For the guide text in Part C:** the filter speeds up finding terms. When matched terms have very many concepts, building the results dominates, and the gain is small.

## Part B: the core

**What changed.**
- **Format.** The index file has nine optional sections for the filter, and a header flag that says whether they are there. Without the filter the sections are left out, not empty: the file then has the same layout as before, and differs only in the version in its header.
- **Retrieval.** The library picks the filter or CPMerge for each query (`RetrievalAlgorithm::Auto`, the new default), with X3's exact check. `with_retrieval` can still force CPMerge.
- **Rust API.** `IndexOptions { prefix_filter }`, on by default; `build_index_with` and `Matcher::new_with` take it. `IndexInfo` and the CLI's `info`, `build` and `validate` output have a `prefix_filter` field. The option for Python, the CLI, TOML and spaCy is Part C, so until then those interfaces always build with the filter.
- **Damaged files.** Opening checks the flag, section table and lengths. `validate` recomputes every filter value from the rest of the index.
- **Version 0.0.3.** Indexes built by 0.0.2 must be rebuilt.

**Limits on UMLS 2026AB** (English, lowercased, 8,463,997 terms; i9-12900K, idle machine):

| | Limit | Measured | |
|---|---:|---:|---|
| Speed against X3's `filter` build | within 10% | 3% faster to 2% slower | met |
| Index with the filter | 3,550 MiB | 3,486 MiB | met |
| Index without it | 1,990 MiB | 1,988 MiB | met |
| Trusted open, with the filter | 25 ms, 15 MiB private | 5.2 ms, 10.8 MiB | met |
| Added build time | 20 s | 15 s | met |

**Matching,** ms per abstract: 50 MedMentions abstracts, one pinned performance core, two processes of four passes each. The figures are the mean of the two processes' medians, which differ by less than 5% everywhere except X3's build at 1.0 (7%). Results are identical in all the builds at every threshold.

| Jaccard | Library, with the filter | X3's `filter` build | Library, without the filter | Committed code before Part B |
|---|---:|---:|---:|---:|
| 0.7 | 8.01 | 8.00 | 126.3 | 125.4 |
| 0.8 | 3.42 | 3.40 | 42.8 | 42.3 |
| 0.9 | 1.64 | 1.60 | 10.0 | 10.0 |
| 1.0 | 1.05 | 1.08 | 2.32 | 2.29 |

The last two columns were measured together, after the first two.

**Building and opening:**

| | Without the filter | With the filter |
|---|---:|---:|
| Whole build, including reading the RRF files | 97 s | 112 s |
| Peak working set of the build | 7,714 MiB | 7,971 MiB |
| Peak private memory of the build | 9,758 MiB | 9,738 MiB |
| Trusted open | 5.1 ms, 7.9 MiB private | 5.2 ms, 10.8 MiB private |
| Open with full validation, file already in memory | 1.4 s | 6.4 s |

Each index was built twice, and both times gave the same bytes.

**Unexpected findings:**
- **Very long terms were quadratic in X3's version.** It checked a term again for every rare trigram shared with the query. A test with a term of over 65,536 trigrams ran for more than 10 minutes. Terms of 256 or more trigrams are now checked at most once per query.
- **Full validation is 4.5 times slower with the filter,** because it recomputes every signature. It runs after copying a data file, on `validate`, and when an open asks for it. Normal opens are unaffected.
- **The first UMLS run was thrown away.** Its indexes were built without lowercasing, unlike X3's, so the vocabularies differed. The differing result digests showed it.

**GIL tests.** Both now match text that is mostly near misses. They take matching time but give few results, and converting results holds the GIL. The longest gap in 20 runs fell from 0.29 and 0.32 of the call to 0.12 and 0.14. The limit is still 0.5.

## Deviations

Part A:


- **The first round on the 10,000-term vocabulary was replaced.** Both builds ran about 30% slower in it than later. The table uses three later rounds. The CPMerge runs among them still differ by 8.7%; the filter runs differ by 0.1%.
- **Counted per query:** postings read, full checks, terms returned and results built. The step between the prefix and the signature wasn't counted separately, because the postings read are the prefix's candidates.

Part B:

- **Positions above 65,535 are stored as 65,535.** This keeps positions at two bytes and accepts very long terms. Results stay exact: a capped position can only send extra terms to the full check.
- **Nine sections, not eight.** The floor has its own section, beside the overlap per term size.
- **The UMLS indexes were built with a git-ignored copy of `tools/retrieval-eval`,** not the CLI, which has no option to leave the filter out until Part C.
- **The index without the filter was also compared with the committed code,** because X3's `base` build is older than X3's faster trigram lookup.

## Questions

None.

## Suggested next steps

- **Build results more cheaply when a term has many concepts.** Every result copies the span text, the term, the concept ID and the categories before overlapping spans are dropped, so much of that work may be thrown away. This needs its own task, with the same results. On the 100,000-term vocabulary it has far more to save than the filter.

## Draft commit message

Part A:

```
Explain the X3 filter's weak gain on a synthetic vocabulary (M11 A)

The filter speeds up retrieval 4.1x on the 100,000-term synthetic vocabulary, but
returned terms average 87 concepts there (2.2 on UMLS), and building those results
takes most of the time. The filter's design doesn't need to change before it goes
into the library.
```

Part B:

```
Add the prefix and signature filter to the index and matcher (M11 B)

Index files can now hold X3's filter data, on by default, and matching uses it whenever
the threshold allows. On UMLS at Jaccard 0.9 an abstract takes 1.6 ms instead of 10 ms,
with identical results. The index grows from 1,988 to 3,486 MiB and takes 15 s longer to
build. Sets version 0.0.3, so existing indexes must be rebuilt.
```
