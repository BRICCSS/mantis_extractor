# M7: MedMentions accuracy and speed against QuickUMLS

## Summary

- **All six steps are done.** 40 runs were saved: 10 combinations of engine, index and filter, each at 4 Jaccard thresholds. All 40 are complete and every document was matched. The full tables are in [tools/accuracy/results/medmentions-umls-2026AB.md](../../tools/accuracy/results/medmentions-umls-2026AB.md). [tools/accuracy/README.md](../../tools/accuracy/README.md) explains how to reproduce them.
- **Same accuracy.** On the same spaCy tokens, Mantis Extractor and QuickUMLS score within 0.1 F1 points of each other in every table. They differ on 0.1–0.8% of predictions. D12's three deviations explain almost all of that, plus one difference D12 doesn't list (below).
- **Speed.** On the same tokens, Mantis Extractor's total match time is 3.2× (Jaccard 0.7) to 5.3× (1.0) lower than QuickUMLS's. With its own tokenizer, the gap is 1.8× to 3.4×.
- **Absolute accuracy is low for both.** The best exact F1 on the st21pv test split is 27.8 with every English source and 33.1 with st21pv's own 18 sources, both at Jaccard 1.0.
  - Higher thresholds score better on both precision and recall.
  - Choosing a group's highest-similarity entry, instead of the entry ranked by similarity plus the preferred flag, would raise exact F1 at Jaccard 0.7 by 3.8–6.1 points. That is a library question, not changed here.
- **Mapping loss is small.** The CUI mapping set aside 1.08% of st21pv mentions, under the 5% stop, and 0.34% of `full` mentions.
- **One library bug found.** A span that starts with U+200E (a directional formatting mark) after a space gets a start offset one character too early. It hit one entry in all the runs. A synthetic reproduction is under Differences.

## Setup

- **UMLS versions:** MedMentions was annotated against UMLS 2017AA. These scores use 2026AB, with the gold CUIs mapped forward (see CUI mapping). The vocabulary changed in between: terms were added and removed, concepts were merged, and preferred names changed. Both engines use the same 2026AB vocabulary and the same mapped gold, so the comparison between them is fair. The absolute scores, though, aren't directly comparable with results others have reported on 2017AA. This benchmark doesn't reproduce or compare with any published MedMentions result.
- **Machine:** Intel Core i9-12900K, 128 GB, Windows 11 Pro. Timed runs used one process with one thread, pinned to logical CPU 2 (a performance core), one run at a time.
- **UMLS:** 2026AB, read from `D:\temp_umls\2026AB\META` (see Deviations), English rows only.
- **Builds reused:** M10a's all-source indexes: `target/m10a/mantis/umls-2026AB.mantis` and `target/m10a/quickumls-index/`.
- **New builds:** a pair limited to st21pv's 18 source vocabularies. 17 are in 2026AB; NDFRT is not.
  - The input has 6,502,311 rows and 2,479,124 concepts.
  - Mantis Extractor: 56 s, 5.3 GiB peak private memory, 1.14 GB index, 5,431,548 terms.
  - QuickUMLS install: 585 s, 10.5 GiB peak private memory, 2.8 GB.
- **Commit:** `84c2416`. The wheel and release CLI were built from it.
  - M9 was merged into `main` (`b2832d5`) during this task. Between the two commits nothing changed under `crates/` or `python/`, nor in `Cargo.toml`, `Cargo.lock`, `pyproject.toml` or `uv.lock`.
- **Versions** (`mantis-compare` environment): Python 3.11.9, spaCy 3.8.7, `en_core_web_sm` 3.8.0, medspacy_quickumls 3.2, pysimstring 1.3.0, mantis_extractor 0.0.1.
- **Settings for both engines:**
  - Jaccard 0.7, 0.8, 0.9 and 1.0; window 5; minimum match length 3; best match on; overlap criterion `score`.
  - QuickUMLS's stopwords (NLTK English plus its domain list; the script asserts that QuickUMLS's own set is equal).
  - Lowercase as built; `keep_uppercase` off.
- **Filter:** st21pv runs accept the 21 st21pv types and their descendants (91 types, from MRSTY tree numbers). `full` runs use no filter.
- **Prediction rule** (question 2): the top entry of each group. Both engines sort entries by similarity plus the preferred flag. Tied groups are counted and reported: at Jaccard 0.7 on all documents, about 29% of QuickUMLS's groups with the st21pv filter and 36% without.
- **Runs:**
  - QuickUMLS on the all-source index (st21pv filter and none) and on the 18-source index (st21pv).
  - Mantis Extractor on the same three, over the same saved spaCy tokens.
  - Mantis Extractor with QuickUMLS's middle-token rule (`--compat`) on the all-source index, both filters.
  - Mantis Extractor with its own tokenizer and defaults on the all-source index, both filters.
  - The queue took 3 hours 38 minutes. No step came near the 4-hour limit; the longest run, QuickUMLS at Jaccard 0.7, took 25 minutes.
- **Offsets:**
  - Checked on the PubTator sample in the tests, then on every entry of every run.
  - The 32 spaCy-token runs share one token digest. All their spans fall on token boundaries (30.6 million entries checked).
  - The own-tokenizer runs compare each entry's text with the text at its offsets. 11.3 million entries were checked; one failed (see Differences).
- **UMLS check:** `check_no_umls.py` against 2026AB passes on every committed file of this task: the results file, the README, this file, the scripts and the tests (0 hits). The first pass flagged a few everyday three-word phrases, among them the U+200E character's name, and a placeholder concept ID in a docstring. I reworded them.

## CUI mapping

| | full: CUIs | full: mentions | st21pv: CUIs | st21pv: mentions |
|---|---:|---:|---:|---:|
| Unchanged | 33,983 | 349,290 | 24,836 | 199,831 |
| Merged | 377 | 2,023 | 257 | 1,260 |
| Deleted | 64 | 154 | 50 | 126 |
| Split | 0 | 0 | 0 | 0 |
| Related only (`RB`, `RN`, `RO`) | 300 | 1,029 | 162 | 529 |
| Cycle | 0 | 0 | 0 | 0 |
| Not found | 0 | 0 | 0 | 0 |
| Types outside the 21 and their descendants | | | 114 | 1,536 |
| Set aside, share of mentions | | 0.34% | | 1.08% |

The mapping took 22 seconds. The types in st21pv's ReadMe matched the types in its gold: 21 of them.

## Accuracy

Exact, overlap and per-document scores, precision/recall/F1 in percent, on the test split (879 documents). The results file has every table, including all 4,392 documents, which differ from the test split by at most 1.0 point.

**st21pv gold, all-source index:**

| Engine | Jaccard | Exact F1 | Overlap F1 | Document F1 | Exact P / R |
|---|---:|---:|---:|---:|---:|
| QuickUMLS | 0.7 | 17.9 | 20.7 | 22.3 | 13.4 / 27.0 |
| QuickUMLS | 1.0 | 27.8 | 30.9 | 32.9 | 22.8 / 35.7 |
| Mantis Extractor, same tokens | 0.7 | 17.9 | 20.6 | 22.3 | 13.4 / 26.9 |
| Mantis Extractor, same tokens | 1.0 | 27.8 | 30.9 | 32.9 | 22.7 / 35.7 |
| Mantis Extractor, own tokenizer | 0.7 | 15.1 | 17.7 | 20.0 | 10.5 / 27.1 |
| Mantis Extractor, own tokenizer | 1.0 | 23.0 | 25.6 | 28.8 | 16.9 / 35.8 |

**st21pv gold, 18-source index:** QuickUMLS 22.4 / 29.1 / 32.9 / 33.1 exact F1 at Jaccard 0.7 / 0.8 / 0.9 / 1.0; Mantis Extractor 22.4 / 29.1 / 33.0 / 33.1. Leaving out the other sources raises both precision and recall, by 4–6 F1 points at every threshold.

**full gold, all-source index, no filter:** QuickUMLS 22.0 / 26.7 / 30.7 / 31.0 exact F1; Mantis Extractor 21.9 / 26.7 / 30.7 / 31.0.

Observations:
- **Recall rises with the threshold** for both engines (st21pv, all-source: 27.0% at 0.7 to 35.7% at 1.0). With best match, a fuzzy span that scores well can displace an overlapping exact match of the gold concept. Lower thresholds produce more such spans.
- **The own tokenizer** gives about 28% more predictions than spaCy tokens at the same recall, so precision drops (13.4 to 10.5 at 0.7). On the same index and threshold, 125,633 of its predictions aren't in the spaCy-token run, and 11,737 of that run's predictions aren't in it (st21pv, 0.7, all documents).
- **Gold concept within reach:** at Jaccard 1.0 (st21pv, all-source, all documents), 52.9% of kept gold mentions have a group at exactly their span with their concept somewhere in it, against 35.1% recall from the top entry.

## Speed

Total match time over 4,392 documents, and median per document, with the engine open and warmed on the first 50 documents. All-source index, st21pv filter:

| Jaccard | QuickUMLS | Mantis Extractor, same tokens | Mantis Extractor, own tokenizer | Speedup, same tokens (total / median) |
|---:|---:|---:|---:|---:|
| 0.7 | 1,463 s / 318.8 ms | 434 s / 94.1 ms | 747 s / 164.0 ms | 3.37× / 3.39× |
| 0.8 | 524 s / 114.7 ms | 149 s / 32.5 ms | 266 s / 58.4 ms | 3.51× / 3.52× |
| 0.9 | 179 s / 39.6 ms | 45 s / 9.7 ms | 72 s / 16.0 ms | 3.98× / 4.10× |
| 1.0 | 96 s / 21.5 ms | 18 s / 4.1 ms | 29 s / 6.4 ms | 5.26× / 5.28× |

- **Without a filter** the speedups are 3.2–5.2×. **On the 18-source index** both engines are about a third faster at 0.7 and under a tenth faster at 1.0, and the speedups are 3.3–5.4×.
- **QuickUMLS's time leaves out its spaCy parse:** 66 s for all documents, about 15 ms each. Mantis Extractor's own-tokenizer time includes its tokenizer.
- **Against earlier numbers:**
  - M10a measured 149 ms (Mantis Extractor, own tokenizer) and 332 ms (QuickUMLS) median per abstract at 0.7, on the first 500 abstracts.
  - The retrieval tuning note measured 138 ms mean on the first 50 documents.
  - Here, at 0.7 on all documents without a filter, the medians are 163 ms (own tokenizer), 92 ms (same tokens) and 297 ms (QuickUMLS).
- **The own-tokenizer runs are slower than the spaCy-token runs** (163 against 92 ms at 0.7). They use Mantis Extractor's default stopwords rather than QuickUMLS's. M10a found that this alone slows matching (4.7 against 6.2 abstracts per second). They also produce about 28% more predictions. I didn't separate the two effects.
- **Wall time includes harness work** (converting groups and checking offsets between calls): 1–32 s per run. The results file reports both. Documents per second there comes from match time.

## Differences between the engines

`differences.py` compares the saved runs in aggregate. The counts below are for all 4,392 documents, the all-source index and the st21pv filter unless stated. "Only QuickUMLS / only Mantis Extractor" counts predictions (span and concept) that one run has and the other doesn't.

| Jaccard | QuickUMLS vs Mantis Extractor | D12 item 2 (Mantis Extractor vs Mantis Extractor with QuickUMLS's middle rule) | QuickUMLS vs Mantis Extractor with QuickUMLS's middle rule |
|---:|---:|---:|---:|
| 0.7 | 3,185 / 3,276 | 389 / 486 | 2,797 / 2,791 |
| 0.8 | 1,058 / 1,152 | 308 / 388 | 750 / 764 |
| 0.9 | 754 / 1,620 | 313 / 372 | 441 / 1,248 |
| 1.0 | 328 / 386 | 310 / 366 | 18 / 20 |

What remains once Mantis Extractor follows QuickUMLS's middle-token rule:

- **D12 item 3 (NFKD normalization):** 6 predictions only in QuickUMLS and 20 only in Mantis Extractor at every threshold. At Jaccard 1.0 these, plus 12 overlapping-span choices next to them, are the only differences left.
- **D12 item 1 (tied synonyms):** most of the remainder at 0.7 and 0.8. It shows up two ways:
  - The two engines put different concepts first among entries of equal rank ("tie": 1,231 / 1,909 at 0.7).
  - The same concept carries a different preferred flag in each engine's group, because the two engines kept different synonyms of that concept at equal similarity. QuickUMLS keeps the first one pysimstring returns; Mantis Extractor keeps the preferred one.
    - On spans both engines found at 0.7, 13,722 entries have the preferred flag only in Mantis Extractor, and none the other way round (3 at 1.0).
    - This changes the ranking, so `differences.py` labels these "other" (1,309 / 631 at 0.7). I checked that all 2,541 same-span, different-concept cases at 0.7 have the same concepts in both groups, and that 1,329 of them differ only in a preferred flag.
- **Not in D12: candidates exactly at the threshold at Jaccard 0.9.**
  - Groups whose top entry is exactly 0.9: QuickUMLS 1 against Mantis Extractor 953 (all-source), and 1 against 1,419 (18-source).
  - At 0.7 and 0.8 the counts agree closely (7,382 / 7,490 and 14,960 / 14,972).
  - So pysimstring's retrieval appears to drop candidates whose similarity is exactly 0.9, presumably through floating-point rounding in its overlap bound, while Mantis Extractor keeps them.
  - This explains most of the 0.9 row above: 742 of the 953 compat-only spans have top similarity exactly 0.9, and the rest are overlapping spans that best match then resolved differently. It also explains why Mantis Extractor's recall at 0.9 on the 18-source index is 0.3 points higher.
  - I didn't look inside pysimstring to confirm the cause.
- **Remaining "span choice"** at 0.7 and 0.8 (250 / 231 and 82 / 82): different overlapping spans chosen by best match. M10a saw the same thing.

**Prediction rule.** In 7.8% of QuickUMLS's groups at 0.7 (31,415 of 401,439), the top entry has a lower similarity than another entry: the preferred flag (worth 1.0) lifted a weaker match above a stronger one. Taking each group's highest-similarity entry instead would change exact F1 as follows:

| Index, filter | 0.7 | 0.8 | 0.9 | 1.0 |
|---|---:|---:|---:|---:|
| all, st21pv | 17.8 → 21.6 | 23.3 → 24.6 | 27.2 → 27.2 | no change |
| all, none | 21.9 → 28.0 | 26.7 → 29.8 | 30.7 → 30.7 | no change |
| sources, st21pv | 22.1 → 26.5 | 28.5 → 30.0 | 32.2 → 32.3 | no change |

Mantis Extractor's groups give the same picture. This is QuickUMLS's ranking, which Mantis Extractor copies on purpose, so changing it is a library decision (Questions).

**Tokenization.** Mantis Extractor's own tokenizer, against the same engine on spaCy tokens, finds the same gold about as often (recall within 0.6 points). It also adds about 114,000–126,000 predictions that spaCy tokens don't produce (st21pv, all documents). That lowers precision by 3–6 points and F1 by 2–5. These runs also use the default stopwords, not QuickUMLS's, so the difference isn't tokenization alone. I didn't break it down by cause. M3.5's boundary comparison is the place to start.

**Offset bug.** One entry in the own-tokenizer runs had a start offset one character before its text. It reproduces with a made-up vocabulary:
- Build `Matcher.from_rrf` with the single term "using" (`C9000001`, `T900`), and match the text "a \u200eusing b" with `threshold=0.7` and `best_match=False`.
- One group comes back at (1, 8) with text "\u200eusing" and similarity 0.75, but `text[1:8]` is " \u200eusing". The start should be 2.
- The group at (3, 8), "using", is correct.

So a span whose first token begins with U+200E seems to take its start from before the preceding space. The bug is in the core or the bindings, which this task doesn't change. It has no effect on the scores: one entry in 11.3 million, at a span the gold doesn't use.

## Deviations

From the task file, checked against `git diff` (the only changes are the new `tools/accuracy/` folder and this file):

1. **`MANTIS_EXTRACTOR_UMLS_DIR` was not set** (not in the process, the user or the machine environment). The task says to stop and write the question in that case. I used the folder the task names, `D:\temp_umls\2026AB\META`, passed explicitly with `--meta`, and continued. It is the folder M10a's notes give for its builds. The maintainer has since confirmed that this was the right call.
2. **Extra runs:**
   - Mantis Extractor with `--compat` (`stop_at_invalid_middle = false`) on the all-source index, both filters, so D12 item 2 could be measured instead of estimated. This added 30 minutes.
   - The own-tokenizer runs used only the all-source index (the out-of-the-box line), not the 18-source index.
3. **Extra scripts:**
   - `sources.py` builds the 18-source inputs. Mantis Extractor uses a mapping file with `keep_if` on the source column. QuickUMLS's installer needs files, so it gets a filtered MRCONSO plus a copy of MRSTY under `target/m7/sources/` (git-ignored).
   - `differences.py` does step 6's attribution.
4. **One process per threshold.** pysimstring misbehaves when a process opens a second reader, so `run.py` runs each threshold in its own process. That covers both engines, so their runs are handled the same way.
5. **One spaCy parse, reused.** All documents were parsed once and saved. Every spaCy-token run reloads the same tokens, checked by a token digest.
6. **CPU pinning** to logical CPU 2, as in M8b and the retrieval tuning note, to keep hybrid-core scheduling out of the times.
7. **Documents per second uses match time**, the sum of the timed match calls, rather than wall time. Wall time also contains this script's work between calls. Both are reported.
8. **The type check covers every kept CUI**, unchanged ones included, not only merged ones: a gold CUI whose 2026AB types left the 21 types is set aside either way. The summary doesn't count unchanged and merged CUIs separately here.
9. **Offsets were checked on every entry of every run**, not only on a handful of documents.
10. **NDFRT is missing** from 2026AB. The 18-source build uses the other 17.
11. **Tied groups** are reported only for all documents, not per split, because they are counted per run.

## Questions

1. **Exact-threshold candidates.** At Jaccard 0.9, QuickUMLS (through pysimstring) seems to lose candidates whose similarity is exactly the threshold; Mantis Extractor keeps them. Should this be added to D12 as a known deviation? Should `--compat`-style behavior copy it? I suggest documenting it and not copying it, since keeping them matches what the threshold means. Someone should first confirm the cause in pysimstring.
   - **Answer:** document it as a deviation; don't copy it.
2. **Prediction rule.** Ranking by similarity plus the preferred flag costs 1.3–6.1 exact F1 points at 0.7 and 0.8. Should Mantis Extractor offer a ranking by similarity first, with the preferred flag as a tie-break, as an option or as the default? The default would be a new D12-style deviation.
   - **Answer:** add it as an option, on by default, and document the difference from QuickUMLS together with this finding.
3. **The U+200E offset bug.** Should it get a small core task? The reproduction above uses synthetic data, so it can become a test as is.
4. **GitHub Actions** (A, B or C in the task file) is still open; see the next steps.
   - **Answer:** deferred until after the first release. The options, their tradeoffs and a recommendation are recorded as open decision D15 in decisions.md; none is to be built now.

## Suggested next steps

- **GitHub Actions task:**
  - Every UMLS, index and output path in `map_cuis.py`, `sources.py`, `run.py`, `score.py` and `differences.py` is an argument. `--meta` defaults to `MANTIS_EXTRACTOR_UMLS_DIR`. The engine command line is the same on any runner.
  - The MedMentions files are read from `tools/medmentions/data/`, where `fetch.py` puts them. A runner runs `fetch.py` first.
  - For option C, `run.py --engine mantis-builtin` plus `score.py`'s speed table already work on any index. A public-vocabulary index and a corpus to time it on are all that's needed.
  - For option B, the queue in the README runs unchanged on a self-hosted runner. Add `--affinity` only if the runner's cores are known.
  - QuickUMLS's 18-source install needed 10.5 GiB of private memory, and M10a's all-source install 15.6 GB. A standard 16 GB runner is too small for the all-source pair.
- **Library follow-ups, for separate tasks:**
  - the offset bug (question 3);
  - a ranking option (question 2);
  - a look at why the own-tokenizer runs add about 28% more predictions than spaCy tokens, separating the tokenizer from the default stopwords.
- **Cosine and Dice** on the test split were left out (question 4 of the task). They can be run with `run.py --count` and the existing scripts if wanted.
