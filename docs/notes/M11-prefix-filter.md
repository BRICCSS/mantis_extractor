# M11: the prefix and signature filter in the library

Task: [docs/tasks/M11-prefix-filter.md](../tasks/M11-prefix-filter.md). Evidence behind it: [X3-prefix-signature.md](X3-prefix-signature.md).

## Summary

**Part A is done (2026-12-19): the weak gain on the 100,000-term synthetic vocabulary isn't a fault in the filter.** The filter speeds up retrieval there by 4.1×. But a few terms in that vocabulary belong to hundreds of concepts each, and most of the time goes to building a result for every one of them, which the filter doesn't touch. The filter's design doesn't need to change before Part B.

**Part B is done (2026-12-19): the filter is in the core library, and every limit on UMLS is met.** It is as fast as X3's experimental build (within 3%) and gives identical results. The index grows from 1,988 to 3,486 MiB, and building it takes 15 s longer. An index built without the filter matches as fast as before. The main cost to know about: a fully validated open now takes 6.4 s instead of 1.4 s.

**Part C is done (2026-12-19): the option is in Python, the CLI, TOML and the spaCy component,** on by default, with the guides updated.

**Part D is done (2026-12-20): everything was measured again, and every result equals the published one.** All 2,653,149 MIMIC-IV notes now take 25.6 minutes instead of 51.1. At the default threshold, matching is 22× as fast as QuickUMLS on abstracts, 27× on radiology reports and 66× on discharge summaries. Whole spaCy pipelines on abstracts gain only 2.7–2.8×. The README has the new numbers.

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

## Part C: interfaces and documentation

**The option is in every interface that builds an index,** on by default, with the same matches either way:

| Interface | To leave the filter out |
|---|---|
| Python: `build_index`, `build_index_from_mapping`, and `from_rrf` and `from_mapping` on `Matcher` and `Vocabulary` | `prefix_filter=False` |
| CLI: `build`, and `match` when it builds in memory | `--no-prefix-filter` |
| TOML config: `rrf` and `mapping` sources | `prefix_filter = false` |
| spaCy component: sources given as RRF files | `"prefix_filter": False` |
| Rust (Part B) | `IndexOptions { prefix_filter: false }` |

- **One default.** The core's `DEFAULT_PREFIX_FILTER` sets it. The Python signatures repeat the value, and a test fails if one of them differs. The other interfaces read the constant.
- **It can't be combined with an opened index.** `--index`, `--config`, a TOML `index` source and a spaCy `index` source reject it, like the other build settings.
- **Sharing.** Two sources share one vocabulary only if this setting is the same too.
- **Documentation.** The index lifecycle guide has the costs and how to switch. The threshold, similarity and migration guides, `architecture.md`, the docstrings, the CLI help and the README cover the rest. Four line links in the docs that pointed at the wrong line are fixed, and so is a fifth that Part B shifted by one.

## Part D: measurements

Run unattended in the night of 2026-12-19, one timed run at a time on an idle machine, about 7.8 hours in all, with the index builds. Both engines ran on the same night.

**What was measured.** Commit `dcd29df` plus Part C's changes, not committed yet:
- SHA-256 of the diff of `crates/`, `python/` and the Cargo files against that commit, without carriage returns: `4fcb56ebbf2e285e77af67c6f666e70500bdc70e39fff228d815ee3a668730bd`. It was the same after the runs.
- SHA-256 of the release wheel (0.0.3): `aa0ea56f301ecd6f88f6f10d63b4d1defb37ba50f4ea20e166c4d064d8095a9c`.

**Results are unchanged everywhere:**
- MIMIC: the full run and the scaling sample at 1 to 24 workers give X1's hashes, with no errors.
- MedMentions: all 40 runs (both engines) have the same match groups as the saved ones in all 4,392 documents.
- Agreement with QuickUMLS: the same report as M10b's.
- Threshold series: the same results as X3's filter build in all 21 cells.

| What | Before | With the filter | Details |
|---|---:|---:|---|
| All MIMIC notes, 24 workers | 51.1 min | **25.6 min** | [mimic/results/m11.md](../../tools/mimic/results/m11.md) |
| MIMIC sample against QuickUMLS, 1 worker and 24 workers | 13.1×, 10.8× | **27.5×, 14.7×** | the same |
| MedMentions at Jaccard 1.0: spaCy tokens, own tokenizer | 5.3×, 3.3× | **17.4×, 13.8×** | [accuracy/results](../../tools/accuracy/results/medmentions-umls-2026AB.md#speed-with-the-prefix-filter-m11) |
| spaCy component over medspaCy's on UMLS, P7 and P6 | 5.06×, 4.77× | **23.7×, 25.2×** | [compare/results/spacy-m11.md](../../tools/compare/results/spacy-m11.md) |
| The whole pipelines, P7 and P6 | 2.15×, 2.02× | **2.80×, 2.67×** | the same |
| Matcher against QuickUMLS on UMLS, Jaccard 0.9 | 2.9–4.3× | **14–28×** | [retrieval-eval/results/m11.md](../../tools/retrieval-eval/results/m11.md) |
| Index build against QuickUMLS's | 10.4× | **10.2–10.8×** | the same |
| Index size against QuickUMLS's | 43% | **75%** | the same |

Over QuickUMLS by threshold, one pinned core ([threshold-speed/results/m11](../../tools/threshold-speed/results/m11/summary.md)):

| Jaccard | Abstracts | Radiology reports | Discharge summaries |
|---:|---:|---:|---:|
| 0.7 | 39× | 45× | 57× |
| 0.8 | 34× | 36× | 64× |
| 0.9 | 22× | 27× | 66× |
| 1.0 | 16× | 25× | 75× |

**Unexpected findings:**
- **The machine was slower than in earlier measurements.** Index builds took about 30% longer than in the afternoon, and spaCy's own steps 25–45% longer than in M10b. Part B's program was equally slow at building, so the code isn't the cause. The comparisons with QuickUMLS are from the same night; the "before" times above are not.
- **`retrieval-eval threads` and `large` always used CPMerge,** so they first measured the old method. They now report CPMerge and the automatic choice, and were run again.
- **An index that isn't in the file cache is slow at first.** One run on the 1,000,000-term vocabulary reached 110 documents/s instead of about 1,000. The two repeats are reported.
- **Overlap gains nothing,** as expected: it never uses the filter.

## Deviations

Part A:


- **The first round on the 10,000-term vocabulary was replaced.** Both builds ran about 30% slower in it than later. The table uses three later rounds. The CPMerge runs among them still differ by 8.7%; the filter runs differ by 0.1%.
- **Counted per query:** postings read, full checks, terms returned and results built. The step between the prefix and the signature wasn't counted separately, because the postings read are the prefix's candidates.

Part B:

- **Positions above 65,535 are stored as 65,535.** This keeps positions at two bytes and accepts very long terms. Results stay exact: a capped position can only send extra terms to the full check.
- **Nine sections, not eight.** The floor has its own section, beside the overlap per term size.
- **The UMLS indexes were built with a git-ignored copy of `tools/retrieval-eval`,** not the CLI, which has no option to leave the filter out until Part C.
- **The index without the filter was also compared with the committed code,** because X3's `base` build is older than X3's faster trigram lookup.

Part C:

- **Two small additions for the tests.** `Vocabulary::prefix_filter()` in Rust says whether the current index has the filter's data, and a private `_prefix_filter()` in Python wraps it. Without them, no test could tell whether an index built in memory obeyed the option.

Part D:

- **No stop for approval before the long runs, and one commit for Parts C and D.** The maintainer agreed to both before leaving (2026-12-19). So the measured code wasn't committed yet; the checksums above identify it.
- **GeoNames wasn't run again.** Its data isn't on this machine. Its numbers are labeled as measured without the filter.
- **The Rust measurements used a git-ignored copy of `tools/retrieval-eval`,** as in Part B.
- **Two tools changed.** `retrieval-eval` as described above, and `threshold-speed/collect.py`, which wrote a broken table when given a single build.
- **The threshold results were written with `--force`,** as in X2 and X3. Mention counts differ from QuickUMLS's by 1.1–3.1% at 0.70–0.80, the known effect of the default options. Two repeats on abstracts differ by 3.6% and 3.8%, over the tool's 2% limit but within the task's 5%.
- **One worker on the MIMIC scaling sample** was run twice, because 2 workers were more than twice as fast. The runs differ by 5.6%, and the reason is probably that a single process isn't kept on a fast core.
- **`docs/decisions.md` still gives X2's speed gain from 0.7 to 0.9** in D12 item 6 (6.6–9.6×). It is 2.5–4.0× now. That item is outside this task's allowed edits.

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

Parts C and D, one commit:

```
Add the prefix filter option and update the benchmarks (M11 C, D)

The prefix filter can now be left out of an index from Python, the CLI, TOML and spaCy.
It stays on by default. Benchmarks on UMLS, MedMentions and MIMIC-IV were repeated with
identical results: all 2.65 million MIMIC notes take 25.6 minutes instead of 51.1, and
matching is 22-66x as fast as QuickUMLS at Jaccard 0.9. Updates the README's speed and
size claims and the guides.
```
