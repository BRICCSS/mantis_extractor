# M10a notes: Benchmarks on real UMLS

Status: steps 1–7 done. Measured on 2026-12-09 and 2026-12-10. The matcher grid (step 3) ran with a 600 s limit per cell after a first attempt without one took too long (see [Deviations](#deviations)).

Results:
- [tools/retrieval-eval/results/umls-2026AB.md](../../tools/retrieval-eval/results/umls-2026AB.md): build, open, matcher grid, threads.
- [tools/compare/results/umls-2026AB-agreement.md](../../tools/compare/results/umls-2026AB-agreement.md): agreement.
- [tools/compare/results/umls-2026AB-spacy.md](../../tools/compare/results/umls-2026AB-spacy.md): P6, P7, P9 and batch sizes.

## Summary

- **Mantis Extractor is about 2× faster than QuickUMLS on full UMLS at the default settings, not 10–50×.**
  - At Jaccard 0.7 with one thread, a MedMentions abstract takes 149 ms against QuickUMLS's 332 ms (median).
  - The gap grows as the threshold rises: 3.9× at Jaccard 1.0 on abstracts, up to 6.9× on long documents.
  - Cosine and Dice at 0.7 give 2.7–3.7×.
  - On synthetic data (M8) it was about 4×. P3 is wrong.
- **Starting up is where it wins clearly.**
  - Build: 100 s against QuickUMLS's 17-minute install.
  - Size on disk: 2.0 GB against 4.6 GB.
  - Open (trusted): 0.3 ms adding 4 MiB, against 0.65 s and 714 MiB for QuickUMLS.
  - Threads: one index shared by threads scales to 7.3× at 8 threads and 15× at 24 (P4 held).
- **spaCy pipelines are 2.4–2.6× faster** (P6 2.40×, P7 2.56×). On full UMLS, matching takes 92% of the medspaCy pipeline's time even with `en_core_web_sm`, so the pipeline speedup is close to the component's (2.7–3.0×).
- **The two engines agree closely.**
  - With best match, 97.5% of 1,000 documents have the same spans and concepts.
  - Without best match, 99.5% do.
  - Every difference is explained (ordering, Unicode normalization, or QuickUMLS's duplicate last-token group); none is unexplained.
- **Overlap 0.7 isn't practical on full UMLS for either engine.**
  - QuickUMLS took about 2 minutes per abstract and Mantis Extractor about 30 s.
  - Cosine and Dice at 0.7 are 4.3× (Mantis Extractor) and 5.5× (QuickUMLS) slower per abstract than Jaccard 0.7.
- **The 32-note cap** makes no measurable difference on real text. Peak memory is flat across batch sizes 1–1,000, and time varies by under 4%.
- **Handing data to and from spaCy (P9)** costs 0.7–1.3 ms per document, under 1% of matching.

## Setup

- **Machine:** Intel Core i9-12900K (8 performance and 8 efficiency cores, 24 threads), 128 GB RAM, Windows 11 Pro. Nothing else heavy ran during the measurements.
- **UMLS:** release 2026AB, at `D:\temp_umls\2026AB\META` (`MANTIS_EXTRACTOR_UMLS_DIR`), read in place.
- **Vocabulary and options (decision 5):** every English (`LAT=ENG`) row of MRCONSO and every semantic type, with no SAB, TTY or SUPPRESS filter. Lowercase on and Unicode normalization off on both engines. One build per engine.
- **Mantis Extractor:**
  - Release build at `ac615f9`. The library is unchanged by this task.
  - Built with the CLI: `build --lowercase --source-name umls`.
  - The index holds 8,463,997 distinct terms and 3,549,700 concepts in a 2,085,026,844-byte data file.
  - The Python runs used the release wheel installed in both comparison environments.
- **QuickUMLS:**
  - medspacy_quickumls 3.2 in `mantis-compare` (Python 3.11.9, spaCy 3.8.7), installed with `python -m quickumls.install --lowercase`.
  - It inserted 10,906,659 English rows into a 4,640 MiB index.
  - P6 used `mantis-compare-p6` (Python 3.12, spaCy 3.8.18, medspaCy 1.3.1) with the same index.
- **Text:** MedMentions (decision 2):
  - the first 500 titles
  - the first 500 abstracts (title and abstract)
  - 20 long documents of 15 abstracts each
  - 1,000 abstracts for agreement and 2,000 for the batch sizes
- **Where the indexes live (for M7):** everything is under `target/m10a/` in the repository, which git ignores:
  - `quickumls-index/`: the QuickUMLS install.
  - `mantis/umls-2026AB.mantis`: the Mantis Extractor pointer, plus its `.mantisdata` data file.
  - `logs/`, `out/` and the `*.json` files: raw outputs.
  - `agreement-*.json.gz`: per-document groups. These hold UMLS strings; don't copy them out.

  M7 can reuse both indexes and limit results to MedMentions' semantic types with `accepted_semtypes` at match time.
- **Leftover folders from tool tests on synthetic data:** `target/m10a-smoke`, `target/m10a-probe` and `target/m10a-agreement-test*`. They hold no UMLS content, except `target/m10a-probe`, which holds QuickUMLS's stopword list and a timing table from the full-UMLS probe. All can be deleted.

## Build and open

| | Mantis Extractor | QuickUMLS |
|---|---:|---:|
| Build or install | 100 s | 1,036 s |
| Peak private memory while building | 9,726 MiB | 15,644 MiB |
| Size on disk | 1,988 MiB | 4,640 MiB |
| Open (Python) | 3.7 ms, +4 MiB private | 0.65 s, +714 MiB private |
| Open (Rust, trusted / validated) | 0.3 ms / 1.47 s | n/a |

- A validated open reads the whole file (1.47 s, about 2 GB resident). A trusted open maps it and adds 3.9 MiB private.
- After matching 50 abstracts from a trusted open, resident memory is 576 MiB (pages of the index that were touched) and private memory is 10 MiB.
- After the whole matcher grid, QuickUMLS's process held 11.7 GB resident and 11.1 GB private, against Mantis Extractor's 2.0 GB resident and 195 MiB private. The QuickUMLS process constructed one matcher per option set (7 in all), so not all of that is one matcher's.
- Peak memory for both builds was read with [measure_command.py](../../tools/retrieval-eval/measure_command.py).

## Matcher against QuickUMLS

One thread, Python API for both, median time per document. The full tables are in the [results](../../tools/retrieval-eval/results/umls-2026AB.md).

| Setting | Titles | Abstracts | Long documents |
|---|---|---|---|
| Jaccard 0.7 | 13.5 / 27.1 ms (2.0×) | 149 / 332 ms (2.2×) | 2.16 / 4.80 s (2.2×) |
| Jaccard 0.8 | 2.1× | 2.2× | 2.5× |
| Jaccard 0.9 | 3.0× | 2.6× | 3.3× |
| Jaccard 1.0 | 4.0× | 3.9× | 6.9× |
| Cosine 0.7 | 3.2× | 2.8× | 2.7× |
| Dice 0.7 | 3.3× | 3.4× | 3.7× |
| Overlap 0.7 | 4.9× (57 against 260 titles) | 3.8× (5 against 17) | QuickUMLS finished none in 600 s; Mantis Extractor finished 1, in 376 s |

Each cell shows Mantis Extractor / QuickUMLS, then the speedup.

- **Not counted for QuickUMLS:** its spaCy parse, 26 ms per abstract. Counting it gives 2.4× on abstracts at Jaccard 0.7. Mantis Extractor's time includes its own tokenizer.
- **Cells cut short by the 600 s limit:** for Cosine, Dice and Overlap, QuickUMLS finished only part of some cells. Those speedups compare medians over different numbers of documents (the shorter run's documents are the first of the longer run's) and are approximate.
- **Why the speedup is small:** it rises as candidates thin out (higher thresholds). Mantis Extractor's time grows faster than QuickUMLS's as the threshold drops: from Jaccard 1.0 to 0.7, its time per abstract rises 25× (6.0 to 149 ms), against QuickUMLS's 14× (23.7 to 332 ms). This suggests that on real UMLS, Mantis Extractor's cost per candidate (retrieval and scoring) is the main cost, and that it doesn't beat QuickUMLS's compiled SimString by much there. P3 expected the gain to come from removing QuickUMLS's per-span Python work instead. I didn't profile this; it's a suggested next step.
- **Groups per abstract:** 115.7 for Mantis Extractor against 112.5 for QuickUMLS. The engines tokenize differently in this comparison (Mantis Extractor's built-in tokenizer against spaCy's). Agreement, below, uses the same tokens for both.
- **Stopwords affect speed.** The Rust tools (`large`, `threads`) use the matcher's default stopwords and give 4.7–4.8 abstracts/s on the first 50 abstracts. The Python timing uses QuickUMLS's stopword list and gives 6.2/s on the same 50 (6.6/s over 500). With the default stopwords, Python also gives 4.6/s, so the API makes no difference.
- **Threads** (Rust, one shared `Matcher`, 50 abstracts):

  | Threads | 1 | 2 | 4 | 8 | 16 | 24 |
  |---|---|---|---|---|---|---|
  | Speed-up | 1.00× | 1.99× | 3.88× | 7.27× | 11.73× | 14.96× |

  Efficiency is 91% at 8 threads. Every thread's results equal the single-thread results.

## Agreement

1,000 MedMentions abstracts, the same `en_core_web_sm` tokens for both engines, Jaccard 0.7, QuickUMLS's stopwords, `stop_at_invalid_middle = false`. The full tables and labels are in the [results](../../tools/compare/results/umls-2026AB-agreement.md).

| | Best match on | Best match off |
|---|---:|---:|
| Identical output (every field, in order) | 67 (6.7%) | 39 (3.9%) |
| Same spans and concepts | 975 (97.5%) | 995 (99.5%) |
| Groups (QuickUMLS / Mantis Extractor) | 114,168 / 114,174 | 165,108 / 165,103 |
| Spans only one engine found | 53 / 59 | 0 / 0 |
| Shared spans with different concept sets | 0 | 0 |
| Ordering differences (D12 item 1) | 13,133 | 20,876 |
| Normalization differences (D12 item 3) | 7 | 25 |
| QuickUMLS duplicate groups | 0 | 5 |
| Group order only | 65 | 0 |
| **Unexplained** | **0** | **0** |

- **Ordering** (D12 item 1) is almost all of it: which tied synonym leads a concept, and the order of entries with tied ranks. On full UMLS most concepts have several synonyms at the same similarity, so few documents are identical field by field.
- **The 112 spans found by only one engine** (with best match) are all cases where both engines had exactly the same candidates around the span, and best match chose differently between tied overlapping candidates. One on each side is in normalized text.
- **Every similarity difference** (5 pairs with best match, 21 without, up to 0.4) is in the normalization class.
- **The 5 duplicates** are documents whose last token matches on its own. QuickUMLS emits it twice, once from its last-token shortcut (reference §5a) and again from its window loop, as [M1's notes](M1-core-matcher.md) record. Mantis Extractor emits it once. The first comparison counted these as unexplained; I added the label after checking the tokens and QuickUMLS's code.

## spaCy pipelines

500 MedMentions abstracts. The full tables are in the [results](../../tools/compare/results/umls-2026AB-spacy.md).

- **P7** (`en_core_web_sm`, spaCy 3.8.7):
  - medspaCy's component takes 417 ms per document and this one 141 ms (2.95×).
  - The rest of the pipeline takes 36 ms, NER included.
  - QuickUMLS's share p is 92%. The pipeline speedup is 2.56×.
  - Entities: 59,691 against 59,671.
- **P6** (blank pipeline with PyRuSH and context, Python 3.12, spaCy 3.8.18):
  - medspaCy's component takes 540 ms and this one 197 ms (2.73×). PyRuSH takes 43 ms.
  - p is 92%. The pipeline speedup is 2.40×.
  - Both components are slower than in P7, probably because without part-of-speech tags the syntax rules reject fewer spans (not checked).
- **P9** (median 274 tokens):
  - Reading the `Doc` takes 0.18 ms.
  - Writing takes 0.55 ms in ents mode (116 entities) and 1.08 ms in group mode (432 spans).
  - Matching takes about 180 ms.
- **Batch sizes and the 32-note cap** (2,000 abstracts, `nlp.pipe` at batch sizes 1, 32, 128 and 1,000):
  - Ents mode takes 296–305 s and group mode 387–401 s. Batch size 1 is fastest in group mode, by under 4%.
  - Peak private memory is 983–984 MiB in every run, the same before and after `nlp.pipe`. Matching added nothing above the peak reached while loading (index open, corpus, warm-up).
  - On real text at this density, the cap neither costs time nor shows a memory effect. Its purpose, bounding memory on very dense notes (M6), isn't tested by MedMentions.
  - Group mode is about 30% slower than ents mode: about 45 ms more per document. It writes 4 times as many spans (923,214 against 232,115), but P9 measured only 0.5 ms more per document for writing them, so that doesn't explain the gap. I didn't investigate further.

## Predictions

Each prediction has a new 2026-12-10 row in [performance-predictions.md](performance-predictions.md#what-happened):

- **P1:** not tested directly. `cdb1031` was superseded; QuickUMLS takes 332 ms per abstract on full UMLS.
- **P3:** **wrong**. About 2× at the default settings, below the 5× floor.
- **P4:** **held**. 7.3× at 8 threads and 15× at 24.
- **P5:** not tested as stated (superseded by M4). The full-UMLS build and open numbers are recorded.
- **P6:** held by its test (p = 92%, 2.40×), but below the predicted 3–10×.
- **P7:** **held**. 2.56× is within 1.5–3×, though p was 92%, not 40–70%.
- **P9:** **held**. 0.7–1.3 ms per document, about 1.3–2.3 ms scaled to 500 tokens.

## Deviations

- **The matcher grid ran with a time limit, and the first attempt without one was stopped.**
  - The first run of step 3 had no time limit and no progress output. QuickUMLS's half ran for 13 hours before I stopped it. Its Overlap 0.7 cells alone would have taken more than a day.
  - The maintainer approved a 600 s limit per (option set, length) cell, plus progress output (`--budget` in [quickumls_timing.py](../../tools/retrieval-eval/quickumls_timing.py)).
  - Before restarting, a probe with 60 s per cell gave each setting's speed.
  - The Mantis Extractor half had the same problem: it ran for 2 hours without a limit (Overlap 0.7 again) before I stopped it and reran it with the limit.
  - Cells that hit the limit are listed in the results.
  - [agreement_umls.py](../../tools/compare/agreement_umls.py) got a `--budget` too, as a safeguard. It didn't trigger: QuickUMLS matched all 1,000 documents in 591 s.
- **Threads were measured through the Rust API** (`retrieval-eval threads`: 1, 2, 4, 8, 16 and 24 threads), not Python. M8 showed the two scale alike.
- **The spaCy runs (step 5) used abstracts only**, not titles and long documents as in step 3. Agreement also used abstracts only.
- **`time_spacy.py` keeps `--size`**, as a label (`--size 0`), next to the new `--quickumls-index`, `--mantis-index` and `--text` options. It isn't replaced.
- **P7's `en_core_web_sm` includes NER**, as M6's did, because the component runs in ents mode alongside it. Agreement excludes NER, because it doesn't use entities.
- **[check_no_umls.py](../../tools/compare/check_no_umls.py) skips MRCONSO terms with no letter in them.** Its first run flagged a numeric term that matched three numbers in a speedup row.
- **[performance-predictions.md](performance-predictions.md)**: I changed one sentence in the "What happened" introduction, which said all vocabularies were synthetic, as well as adding the rows. The predictions are unchanged.
- **The UMLS-string check passes on every new results file.** On the notes, it flags ordinary English phrases that are also MRCONSO terms. I reworded two such phrases in this file. A third is in a sentence of `performance-predictions.md` written on 2026-12-07 (line 36, the caveat under its Measurement table), which I left unchanged.
- No library, binding, CLI or spaCy component code changed. `git diff` touches only `tools/`, this notes file and the predictions file.

## Questions

1. **Is the 2× speedup acceptable for now, or should finding out where the time goes come before M6.5?** M6.5's migration guide will quote these numbers. If a profiling and tuning pass could raise them, it may be worth doing first.
2. **Should the default-settings story in the docs warn against Overlap, Cosine and Dice at 0.7 on full UMLS?** Overlap 0.7 took 30 s per abstract here, and Cosine and Dice took 0.6 s.

## Decisions after review

- **Question 1 (2026-12-10, maintainer):** yes. A profiling pass on full UMLS comes before the migration guide. M6.5 should come late in the plan, so the guide quotes numbers after any tuning that follows. The profiling task is [M8b](../tasks/M8b-umls-profiling.md).
- **Question 2 (2026-12-10, maintainer):** deferred. Whether the docs warn against Overlap, Cosine and Dice at 0.7 on full UMLS is decided at a later stage, closer to the migration guide.
- **Question 2 (2026-12-14, maintainer):** no warning. The docs don't need to warn against Overlap, Cosine or Dice on full UMLS. Evidence at the time: Overlap at 0.9 still took about 20 s per abstract ([M10b notes](M10b-default-threshold.md), Part C).

## Suggested next steps

- **Performance investigation completed in M8b.** Merging and probing posting lists accounted for most of the time at Jaccard 0.7. The [tuning follow-up](cpmerge-retrieval-tuning.md) records the subsequent matcher timings.
- **M6.5 (migration guide)** has these pre-tuning M10a measurements available:
  - Matching is about 2× faster per document on one thread at Jaccard 0.7.
  - The spaCy pipeline is 2.4–2.6× faster.
  - The index builds 10× faster and takes 2.0 GB on disk against QuickUMLS's 4.6 GB.
  - It opens in milliseconds without loading the index into memory (0.65 s and 714 MiB for QuickUMLS).
  - Threads share one index, 15× faster at 24 threads, where QuickUMLS needs a process and its memory for each.
  - Agreement: the same spans and concepts in 97.5% of abstracts, with every difference explained.
- **Group mode investigated in M8b.** The 45 ms gap seen here did not reproduce in either the 200-abstract or the 2,000-abstract comparison.
- **M7** can reuse `target/m10a/quickumls-index` and `target/m10a/mantis/umls-2026AB.mantis` as they are, with `accepted_semtypes` for MedMentions' types.
- **The 32-note cap:** keep it. Real text shows no cost at any batch size. A test on dense clinical notes, if those are added as a second text set, would show whether it matters.
- **Benchmark tools:** every long-running timing loop should have a time limit and progress output from the start. Both stalls in this task came from loops without them.
