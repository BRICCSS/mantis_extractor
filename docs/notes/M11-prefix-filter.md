# M11: the prefix and signature filter in the library

Task: [docs/tasks/M11-prefix-filter.md](../tasks/M11-prefix-filter.md). Evidence behind it: [X3-prefix-signature.md](X3-prefix-signature.md).

## Summary

**Part A is done (2026-12-19): the weak gain on the 100,000-term synthetic vocabulary isn't a fault in the filter.** The filter speeds up retrieval there by 4.1×. But a few terms in that vocabulary belong to hundreds of concepts each, and most of the time goes to building a result for every one of them, which the filter doesn't touch. The filter's design doesn't need to change before Part B.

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

## Deviations

- **The first round on the 10,000-term vocabulary was replaced.** Both builds ran about 30% slower in it than later. The table uses three later rounds. The CPMerge runs among them still differ by 8.7%; the filter runs differ by 0.1%.
- **Counted per query:** postings read, full checks, terms returned and results built. The step between the prefix and the signature wasn't counted separately, because the postings read are the prefix's candidates.

## Questions

None that block Part B.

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
