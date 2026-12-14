# Performance predictions

**Recorded:** 2026-12-07, at commit `cdb1031` (after M2.6 and M3, before M4).
**Status:** Early predictions. Fill in [What happened](#what-happened) as later milestones produce measurements. Leave the predictions themselves unchanged, so they can be checked against what actually happened.

Question: will Speed Metal Oxide be faster than QuickUMLS, both as a matcher on its own and inside a medspaCy pipeline?

QuickUMLS was **not run** for these predictions; the comparison environment wasn't installed on the machine used. Every QuickUMLS number below is an estimate from reading its code ([reference](../reference/quickumls-behavior.md)). The Speed Metal Oxide numbers in [Measurement](#measurement) are measured.

## Predictions

| # | Prediction | Basis | Proven wrong if |
|---|---|---|---|
| P1 | At `cdb1031`, the matcher is **much slower than QuickUMLS on a UMLS-sized vocabulary**, likely minutes per note, compared with QuickUMLS's likely well under a few seconds. | `InvertedIndex::retrieve` reads every posting list in full for each query trigram and counts in a `BTreeMap`, with no length filter and no CPMerge pruning. Measured time per span grows linearly with vocabulary size (see [Measurement](#measurement)). SimString's CPMerge grows much more slowly than the vocabulary. | Real QuickUMLS on the same vocabulary and text is as slow as or slower than `cdb1031`. |
| P2 | At `cdb1031`, the matcher is **not clearly faster than QuickUMLS even on small vocabularies** (thousands of terms). | Measured 308 µs per span at 8.5k terms. Estimated QuickUMLS per-span cost: tens of µs of Python work plus a fast C++ SimString call. | Speed Metal Oxide is clearly faster per document on a vocabulary of a few thousand terms. |
| P3 | Once retrieval uses a length filter plus rarest-first or CPMerge-style pruning (M8), the matcher alone is **about 10–50× faster than QuickUMLS per document on one thread**. | Retrieval itself should roughly tie, because SimString is already C++ running the same algorithm; expect Rust to match it or beat it by about 1–3×. The main gain is removing QuickUMLS's per-span Python work: the span generator, `unidecode`, building trigram sets for rescoring, a database lookup plus deserialization for each candidate term, and a dict for each match. Estimated at tens of µs per span in Python against about 1–5 µs in Rust. | The single-thread speedup on full UMLS ends up below 5× or above 100×. |
| P4 | Releasing the GIL lets Speed Metal Oxide **scale close to linearly with threads** while sharing one index. QuickUMLS needs separate processes for that. | The Python binding already runs matching with the GIL released (R2.7). | The thread-scaling benchmarks (M8) show poor scaling caused by locking or memory bandwidth. |
| P5 | **Startup and memory are worse than QuickUMLS until M4.** At full UMLS scale, expect tens of seconds to build the index and several GB of RAM, against about a second for QuickUMLS to open its prebuilt index on disk. | The index is rebuilt in memory from RRF at every start. Building 696k terms took 4.3 s. Postings use `usize` IDs and `String` keys. | Full-UMLS loading at `cdb1031` takes under about 10 s and under about 2 GB. |
| P6 | In a medspaCy pipeline **without a statistical model** (rule-based tokenizer, PyRuSH, context), the speedup over the same pipeline with QuickUMLS is **3–10×**. | Amdahl's law: the speedup is at most 1 / (1 − p), where p is QuickUMLS's share of pipeline time. Estimated p is 70–95% here. | Profiling shows QuickUMLS takes under about 60% of this pipeline's time, or the measured speedup is outside 2–15×. |
| P7 | In a pipeline **with `en_core_web_sm` or scispaCy** (for POS and lemmas), the speedup is **1.5–3×**. | The statistical model takes a large share of the time. Estimated p is 40–70%. | The measured speedup is outside 1.2–4×. |
| P8 | In a pipeline with **transformer-based components**, the speedup is **barely noticeable**. | p is small. | The speedup exceeds about 1.3×. |
| P9 | Handing data to and from the spaCy component costs **a few ms for a 500-token note**. That's small, but it caps how much faster a pipeline can get on one thread. | The component reads about 8 token attributes from the spaCy `Doc` in Python and creates a spaCy `Span` for each match. | Measured handoff time is over about 20 ms or under about 0.5 ms per 500-token note. |

## Measurement

A scratch Rust program (see the [appendix](#appendix-scaling-benchmark)) built a synthetic vocabulary of made-up, medical-sounding words. Words are built from about 80 syllables chosen with a skewed (Zipf-like) frequency, with 1–5 words per term. It matched one fixed 250-word text with `MatchOptions::default()` and `SimpleTokenizer`. Times are the average of 3 runs after one warm-up run, on an Intel Xeon Gold 6240L (2.6 GHz), single thread, release build.

| Distinct terms | Index build | Time per document | Time per span | Groups |
|---:|---:|---:|---:|---:|
| 8,503 | <0.1 s | 0.37 s | 308 µs | 50 |
| 77,600 | 0.4 s | 3.9 s | 3.3 ms | 87 |
| 696,148 | 4.3 s | 43 s | 36 ms | 135 |

The text produced 1,189 candidate spans. "Index build" covers `ConceptStoreBuilder::build` plus `Matcher::new`.

Caveat: about 80 syllables give fewer distinct trigrams than real vocabulary text, so common trigrams appear more often than in real data. The absolute times are probably too high by a few times. The linear growth doesn't depend on that, because nothing in retrieval skips any part of a posting list.

## How to check

1. **P1, P2, P5:** run both engines on a real public vocabulary, such as RxNorm (same RRF format, no license issue), using the M3 harness setup. Record documents per second, time per span, load time and peak memory. Repeat on full UMLS when M7 runs.
2. **P3, P4:** repeat after the M8 retrieval work, single-threaded and with 1, 2, 4 and 8 threads.
3. **P6–P9:** after M6, profile a real medspaCy pipeline once with QuickUMLS and once with the new component. Measure QuickUMLS's share of time p directly, not only the total time.

## What happened

For each entry: the date, commit, prediction number, measurement, and whether the prediction held. Machine for every entry so far: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro, release builds. Vocabularies are synthetic, except in the 2026-12-10 rows and the UMLS measurements of the 2026-12-13 rows, which use UMLS 2026AB (every English row, M10a; see [its notes](M10a-umls-benchmarks.md)) and MedMentions text.

The default threshold changed from Jaccard 0.7 to 0.9 in M10b ([its notes](M10b-default-threshold.md), Part C). Rows up to 2026-12-10 measure at 0.7. The 2026-12-13 rows repeat the measurements that used 0.7 only because it was the default, now at 0.9. The code also changed between the two (retrieval tuning after M8b), so those rows compare speedups between engines measured in the same run, not one engine's times across dates.

| Date | Commit | # | Measurement | Held? |
|---|---|---|---|---|
| 2026-12-09 | `8d61d34` | P4 | One `Matcher` shared by Python threads through the Python API, synthetic 1M terms, 50 MedMentions abstracts: 6.6× at 8 threads (82% efficiency), 11.3× at 24; Rust threads 6.9× and 12.3×. Every thread's results equal the single-thread results, and the reload test found no failures ([M8 notes](M8-retrieval-and-performance.md), steps 6–7). | **Held.** Close to linear up to 8 threads; the flattening past 8 matches the machine's 8 performance cores, not locking. |
| 2026-12-08 | `bfaf65e` | P3 | Speed Metal Oxide `Matcher.match` against QuickUMLS's `_match`, one thread, same synthetic vocabulary, text, measure and threshold ([results](../../tools/retrieval-eval/results/quickumls.md)): 3.8× (abstracts) and 4.6× (long documents) at 100k terms; 4.2× and 4.3× at 1M terms. QuickUMLS's time excludes spaCy tokenization, which is reported separately; Speed Metal Oxide's includes its own tokenizer. | **Provisionally wrong:** about 4×, below the 5× floor. The criterion is stated for full UMLS, so the verdict is final only after the M10 run on real UMLS. |
| 2026-12-09 | n/a | P1 | Not rerun. Indirect evidence: at `cdb1031`, 43 s per document at 696k synthetic terms (Xeon Gold 6240L, see [Measurement](#measurement)); QuickUMLS took 28.5 ms per abstract at 1M synthetic terms (`bfaf65e`). Different machines, texts and vocabularies. | **Probably held** (a gap of about 1,000×), not measured on equal terms. Superseded: M8a replaced that retrieval with CPMerge. Real UMLS in M10. |
| 2026-12-09 | n/a | P2 | Not measured: no QuickUMLS timing on a vocabulary of a few thousand terms, and `cdb1031` was not rerun. | **Not tested.** Superseded by M8a; not planned to rerun. |
| 2026-12-09 | n/a | P5 | Not measured at `cdb1031`. Superseded by M4: an index file opens trusted in 0.3 ms at 10M synthetic terms, adding 4.8 MiB of private memory (M8 step 7). Building that index from scratch took 106 s and 9.6 GB peak. | **Not tested as stated.** The problem it predicted was removed by M4. Full-UMLS build and open times are measured in M10. |
| 2026-12-09 | uncommitted M6 work on `7368432` | P6 | `spacy.blank("en")` with PyRuSH, the component and context; medspaCy's QuickUMLS component against `speed_metal_oxide`, both in ents mode with the same settings, 200 synthetic notes of about 545 tokens, Python 3.12 and spaCy 3.8.18 ([results](../../tools/compare/results/spacy-timing.md)): pipeline speedup 2.4× at 10,000 terms (QuickUMLS share p = 71%) and 3.5× at 100,000 (p = 88%). The component alone is 5.3× and 5.4× faster. PyRuSH takes about 155 ms per note. (A first run on spaCy 3.7.5, now below the supported floor, gave 2.2× and 3.2×.) | **Held by its test** (p above 60%, speedup within 2–15×), but at the low end: 2.4× at 10,000 terms is below the predicted 3–10×, because PyRuSH costs more than estimated. Synthetic notes are far denser in matches than real ones, which raises p; real UMLS and notes in M10. |
| 2026-12-09 | uncommitted M6 work on `7368432` | P7 | The same with `en_core_web_sm` (spaCy 3.8.7): pipeline speedup 3.1× at 10,000 terms (p = 84%) and 4.0× at 100,000 (p = 94%); component alone 4.8× and 4.9×. | **Borderline.** Within the 1.2–4× test at 10,000 terms, just above it at 100,000 (4.04×). p was 84–94%, not the estimated 40–70%, because these synthetic notes have about 230 match groups each; on real notes QuickUMLS's share, and so the speedup, would be lower. Recheck in M10. |
| 2026-12-09 | n/a | P8 | Not measured, by maintainer decision (M6 proposal, Q17): no transformer pipelines in M6. | **Not tested.** |
| 2026-12-09 | uncommitted M6 work on `7368432` | P9 | Per note, reading the `Doc` (`to_array` plus the bindings' decode) takes 0.28–0.33 ms. Writing takes 0.9–1.0 ms in ents mode (about 240 entities) and 9.9 ms (4,705 spans) or 85 ms (27,983 spans) in group mode, about 2–4 µs per span. Matching itself takes as long as `Extractor.match` on the text. | **Held in ents mode** (1.2–1.4 ms in total). In group mode the cost grows with the number of concept spans and passed 20 ms on these dense notes; at a few hundred spans per note it is 1–2 ms. |
| 2026-12-10 | `ac615f9` | P1 | `cdb1031` not rerun. QuickUMLS on UMLS 2026AB, Jaccard 0.7, one thread: 332 ms per MedMentions abstract (median) and 4.8 s per long document of 15 abstracts, plus its spaCy parse ([results](../../tools/retrieval-eval/results/umls-2026AB.md)). | **Not tested directly.** QuickUMLS's side matches the prediction (well under a few seconds per abstract); `cdb1031`'s retrieval was replaced in M8a, so the gap it predicted can no longer be measured. |
| 2026-12-10 | `ac615f9` | P3 | Final run on UMLS 2026AB, one thread, Python API for both, same text and options ([results](../../tools/retrieval-eval/results/umls-2026AB.md)). Median time per document, Jaccard 0.7: 2.0× (titles), 2.2× (abstracts: 149 ms against 332 ms), 2.2× (long documents). Jaccard 0.8: 2.1–2.5×; 0.9: 2.6–3.3×; 1.0: 3.9–6.9×. Cosine and Dice 0.7: 2.7–3.7× (approximate: QuickUMLS finished only part of some cells in the 600 s limit). QuickUMLS's spaCy parse (26 ms per abstract) is not counted; counting it gives 2.4× on abstracts. | **Wrong.** About 2× at the default settings, below the 5× floor, and lower than the 4× on synthetic data. The speedup grows as the threshold rises and candidates thin out (from Jaccard 1.0 to 0.7, Speed Metal Oxide's time per abstract rises 25× and QuickUMLS's 14×), which suggests that Speed Metal Oxide's cost per candidate, not QuickUMLS's per-span Python work, decides the gap on real UMLS. Not profiled yet. |
| 2026-12-10 | `ac615f9` | P4 | Rust threads sharing one `Matcher` on the UMLS 2026AB index, 50 MedMentions abstracts, Jaccard 0.7 ([results](../../tools/retrieval-eval/results/umls-2026AB.md#threads)): 1.99× at 2 threads, 7.27× at 8 (91% efficiency), 11.7× at 16, 15.0× at 24. Every thread's results equal the single-thread results. | **Held** on real data, more linear than on synthetic 1M terms (6.9× at 8). |
| 2026-12-10 | `ac615f9` | P5 | Not measured at `cdb1031`. On UMLS 2026AB: Speed Metal Oxide builds in 100 s (peak private 9.7 GB), a 1,988 MiB file of 8,463,997 distinct terms; it opens trusted in 0.3 ms adding 3.9 MiB private, or validated in 1.47 s. QuickUMLS installs in 1,036 s (peak private 15.6 GB) to 4,640 MiB on disk, and constructing its matcher takes 0.65 s and adds 714 MiB. | **Not tested as stated** (superseded by M4). Final numbers: Speed Metal Oxide now starts faster, with less memory, and builds 10× faster than QuickUMLS installs. |
| 2026-12-10 | `ac615f9` | P6 | `spacy.blank("en")` with PyRuSH, the component and context, UMLS 2026AB, 500 MedMentions documents (Python 3.12, spaCy 3.8.18; [results](../../tools/compare/results/umls-2026AB-spacy.md)): medspaCy's component 540 ms per document, this one 197 ms (2.73×); QuickUMLS share p = 92%; pipeline speedup 2.40×. PyRuSH 43 ms. | **Held by its test** (p above 60%, speedup within 2–15×), but below the predicted 3–10×, because the component itself is only 2.7× faster on real UMLS. |
| 2026-12-10 | `ac615f9` | P7 | The same with `en_core_web_sm` (spaCy 3.8.7): medspaCy's component 417 ms, this one 141 ms (2.95×); rest of the pipeline 36 ms; p = 92%; pipeline speedup 2.56×. | **Held** (within the predicted 1.5–3× and the 1.2–4× test). p was 92%, not the estimated 40–70%: matching against full UMLS outweighs `en_core_web_sm`. |
| 2026-12-10 | `ac615f9` | P9 | MedMentions documents (median 274 tokens), UMLS 2026AB: reading the `Doc` 0.18 ms; writing 0.55 ms in ents mode (116 entities) and 1.08 ms in group mode (432 spans). Scaled to 500 tokens, about 1.3 ms and 2.3 ms. Matching takes about 180 ms per document. | **Held:** a few ms or less per 500-token note, under 1% of the component's time on real UMLS. |
| 2026-12-13 | `5574303` | P3 | At the new default, Jaccard 0.9, one thread. The spaCy component against medspaCy's on UMLS 2026AB, 500 MedMentions documents: 5.06× (P7 pipeline: 10.8 ms against 54.6 ms) and 4.77× (P6 pipeline) ([results](../../tools/compare/results/umls-2026AB-spacy-j0.9.md)). This component's time is almost all matching (P9 below). `Matcher.match` against `_match` on UMLS at 0.9: Cosine 2.9–3.2×, Dice 11.6–13.0×, Overlap 3.6–5.1× (Overlap within a 600 s limit per cell) ([results](../../tools/retrieval-eval/results/umls-2026AB-j0.9.md)). Synthetic 100k and 1M terms: 4.9–5.9× ([results](../../tools/retrieval-eval/results/synthetic-j0.9.md)). `Matcher.match` against `_match` at Jaccard 0.9, repeated on this code ([results](../../tools/retrieval-eval/results/umls-2026AB-j0.9.md#jaccard-09-on-the-current-code)): 2.9× (titles), 3.4× (abstracts: 11.9 ms against 41.0 ms), 4.3× (long documents), against 3.0×, 2.6× and 3.3× at `ac615f9`. QuickUMLS's spaCy parse is not counted. | **Wrong at the new default too:** the matcher alone is 2.9–4.3× faster at Jaccard 0.9, below the 5× floor. The spaCy component's 5× includes work medspaCy's component does outside `_match`, mostly rewriting `doc.ents` once for every entity it adds: about 30% of its time ([profile](../../tools/compare/results/umls-2026AB-spacy-j0.9.md#where-medspacys-component-spends-its-time)). Synthetic vocabularies (4.9–5.9×) overstate the gap on real UMLS, as at 0.7. Dice is the outlier, because QuickUMLS's Dice is four times slower than its Cosine at 0.9. |
| 2026-12-13 | `5574303` | P4 | Jaccard 0.9. Rust threads sharing one `Matcher` on the UMLS 2026AB index, 50 abstracts: 7.95× at 8 threads (99% efficiency), 15.93× at 24 ([results](../../tools/retrieval-eval/results/umls-2026AB-j0.9.md#threads)). Synthetic 1M terms: Rust threads 6.32× at 8 and 9.72× at 24; Python threads 6.01× and 10.92×; processes 6.37× and 13.07× ([results](../../tools/retrieval-eval/results/synthetic-j0.9.md)). Every thread's results equal the single-thread results. | **Held.** Close to linear up to 8 threads on UMLS. On synthetic 1M terms, 24 threads scale less than at 0.7 (12.3×): each match takes about half as long, so fixed per-document costs weigh more. |
| 2026-12-13 | `5574303` | P5 | Jaccard 0.9, UMLS 2026AB: the trusted open still takes 0.3 ms and adds 3.9 MiB private. After matching 50 abstracts, 302 MiB of the index is resident, against 576 MiB at 0.7 ([results](../../tools/retrieval-eval/results/umls-2026AB-j0.9.md#open-and-memory)). | **Not tested as stated** (superseded by M4). Opening doesn't depend on the threshold. Matching at 0.9 touches about half as much of the index. |
| 2026-12-13 | `5574303` | P6 | Jaccard 0.9. UMLS 2026AB, 500 MedMentions documents: medspaCy's component 63.7 ms per document, this one 13.3 ms (4.77×); p = 64%; pipeline speedup 2.02×. PyRuSH 33 ms ([results](../../tools/compare/results/umls-2026AB-spacy-j0.9.md)). Synthetic notes: 1.9× at 10,000 terms (p = 56%) and 2.7× at 100,000 (p = 74%) ([results](../../tools/compare/results/spacy-timing-j0.9.md)). | **Barely held on UMLS** (p 64% and 2.02×, just inside the test's 60% and 2×), and **wrong on synthetic notes at 10,000 terms** (p 56%, 1.9×). The predicted 3–10× misses everywhere at 0.9: matching got cheaper on both engines, so PyRuSH's share of each document grew. |
| 2026-12-13 | `5574303` | P7 | Jaccard 0.9, `en_core_web_sm`. UMLS 2026AB: medspaCy's component 54.6 ms, this one 10.8 ms (5.06×); rest of the pipeline 27 ms; p = 67%; pipeline speedup 2.15× ([results](../../tools/compare/results/umls-2026AB-spacy-j0.9.md)). Synthetic notes: 2.9× at 10,000 terms (p = 76%) and 3.8× at 100,000 (p = 88%) ([results](../../tools/compare/results/spacy-timing-j0.9.md)). | **Held** (within the predicted 1.5–3× on UMLS and within the 1.2–4× test everywhere). On UMLS, p fell to 67%, inside the estimated 40–70% for the first time. |
| 2026-12-13 | `5574303` | P9 | Jaccard 0.9, UMLS 2026AB, MedMentions documents (median 274 tokens): reading the `Doc` 0.14 ms; writing 0.39 ms in ents mode (104 entities) and 0.50 ms in group mode (228 spans). Scaled to 500 tokens, about 1.0 ms and 1.2 ms. Matching takes 11.8 ms per document ([results](../../tools/compare/results/umls-2026AB-spacy-j0.9.md#p9-this-components-own-time-per-document)). On dense synthetic notes at 100,000 terms, group mode writes 17,773 spans in 51 ms ([results](../../tools/compare/results/spacy-timing-j0.9.md)). | **Held** in ents mode and in group mode on real text. The handoff is now 4–5% of the component's time, not under 1%: it costs the same as at 0.7 while matching is about 15 times faster. |

## Appendix: scaling benchmark

Not part of the workspace. To reproduce, create these two files in a scratch folder (for example `target/scalebench/`), point the `path` dependency at `crates/core`, and run `cargo run --release -- 10000 100000 1000000`. The arguments are how many terms to generate; duplicates are merged, so the distinct count is lower.

`Cargo.toml`:

```toml
[package]
name = "scalebench"
version = "0.0.0"
edition = "2024"

[dependencies]
speed-metal-oxide = { path = "../../crates/core" }

# Keeps this scratch crate out of the repository workspace.
[workspace]
```

`src/main.rs`:

```rust
use speed_metal_oxide::*;
use std::time::Instant;

struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 { self.0 ^= self.0 << 13; self.0 ^= self.0 >> 7; self.0 ^= self.0 << 17; self.0 }
    // Zipf-ish: skewed toward low indexes, like real syllable/affix frequencies.
    fn zipf(&mut self, n: usize) -> usize { let u = (self.next() % 1_000_000) as f64 / 1_000_000.0; ((n as f64).powf(u) as usize).saturating_sub(1).min(n - 1) }
}

const SYL: &[&str] = &["ti","on","al","ar","er","in","ic","os","is","ca","ne","ro","pa","ma","la","de","co","re","ta","mi","di","to","no","li","ri","ve","se","ra","me","po","hy","per","ten","sion","car","dio","gas","tro","neu","bra","pul","mo","hep","at","ren","oste","my","derm","angi","cyt","emia","itis","osis","oma","ectomy","pathy","plasty","gen","lys","phag","chol","glyc","lip","nephr","path","sclero","thromb","vas","ul","cer","fib","ox","ph","qu","zy","kw","xa"];

fn word(r: &mut Rng) -> String { let n = 1 + (r.next() % 4) as usize; (0..n).map(|_| SYL[r.zipf(SYL.len())]).collect() }
fn phrase(r: &mut Rng) -> String { let n = 1 + r.zipf(5); (0..n).map(|_| word(r)).collect::<Vec<_>>().join(" ") }

fn main() {
    let sizes: Vec<usize> = std::env::args().skip(1).map(|s| s.parse().unwrap()).collect();
    let mut tr = Rng(0x9E3779B97F4A7C15);
    let text: String = (0..250).map(|_| if tr.next() % 4 == 0 { ["the","of","and","with","no","was"][(tr.next()%6) as usize].to_string() } else { word(&mut tr) }).collect::<Vec<_>>().join(" ");
    for n in sizes {
        let mut r = Rng(42);
        let mut b = ConceptStoreBuilder::new(BuildOptions { lowercase: true, ..Default::default() });
        for i in 0..n { b.add_term(&phrase(&mut r), &format!("C{:07}", 9000001 + i % 999999), i % 3 == 0); }
        let t = Instant::now();
        let store = b.build();
        let terms = store.terms().len();
        let m = Matcher::new(store);
        let build = t.elapsed();
        let opts = MatchOptions::default();
        let tokens = SimpleTokenizer.tokenize(&text);
        let mut spans = 0usize;
        opts.span_rules.visit_spans(&text, &tokens, opts.window, opts.min_match_length, opts.ignore_syntax, |_| spans += 1).unwrap();
        let _ = m.match_text(&text, &opts).unwrap(); // warm
        let reps = 3;
        let t = Instant::now();
        let mut groups = 0;
        for _ in 0..reps { groups = m.match_text(&text, &opts).unwrap().len(); }
        let per_doc = t.elapsed().as_secs_f64() / reps as f64;
        println!("terms={terms:>9} build={:>6.1}s  doc(250 words, {spans} spans)={:>8.1} ms  per-span={:>8.1} us  groups={groups}",
            build.as_secs_f64(), per_doc * 1e3, per_doc * 1e6 / spans as f64);
    }
}
```

The measured run used concept IDs starting at `C9000000`. The listing starts at `C9000001` to stay inside the synthetic range. Concept IDs don't affect timing.
