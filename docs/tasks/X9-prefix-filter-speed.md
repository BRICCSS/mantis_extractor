# X9: How much of the one-core speed is the prefix filter

**Status:** Done (2026-12-22), in reduced scope; committed in `e55bc77`. Notes in [notes/X9-prefix-filter-speed.md](../notes/X9-prefix-filter-speed.md). Proposed 2026-12-22. Not part of the release plan. Requested for the paper.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's i9-12900K machine, which holds the UMLS index and MedMentions that M11, X4b and X6 used). Part A is a small tool change, then the maintainer commits it. Part B is the run, on an idle machine, after Part A is committed.
**Notes:** write [notes/X9-prefix-filter-speed.md](../notes/X9-prefix-filter-speed.md) when done (both parts, one file; Part A writes its sections first).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [decisions.md](../decisions.md): D5 (aggregates only), D13 (retrieval)
- [tasks/M11-prefix-filter.md](M11-prefix-filter.md) and [notes/M11-prefix-filter.md](../notes/M11-prefix-filter.md): what the filter is, and that it gives the same results
- [tools/retrieval-eval/README.md](../../tools/retrieval-eval/README.md), and in `tools/retrieval-eval/src/`: `parallel.rs` (`cmd_threads`, `digest`), `main.rs` (`RETRIEVERS`, `retrieval`, `options`, `write_out`) and `texts.rs` (`medmentions`)
- [tools/retrieval-eval/results/m11.md](../../tools/retrieval-eval/results/m11.md), section "Threads": the only same-build comparison so far
- [notes/X6-index-build-comparison.md](../notes/X6-index-build-comparison.md): the UMLS index this task uses, and how a run is pinned

## Reduced scope

This is a short first pass. The maintainer chose it on 2026-12-22 to keep the whole task under about 30 minutes of agent and machine time, apart from the untimed checks. The full measurement is in [Later: the full run](#later-the-full-run) below and isn't part of this task.

- **One corpus:** all 4,392 MedMentions abstracts. No MIMIC-IV.
- **One threshold:** Jaccard 0.9, the library's default (D12 item 6). Every other option is the default.
- **Mantis Extractor only.** No QuickUMLS.
- **Rust API,** through `retrieval-eval threads` at one thread, not threshold-speed's Python protocol (see "Settled for this task").

## Goal

Measure how much faster Mantis Extractor matches on one core with the prefix filter (the default) than with CPMerge alone, on UMLS 2026AB English, from a pinned and repeated run, and check that both give the same matches. The paper can then cite the ratio from a result file.

Today the only same-build comparison is m11.md's "Threads" table: 59 against 292 documents/s at one thread (4.9×), on 50 abstracts, with threads not pinned. Its notes say the one-thread rates varied by up to 34% between runs. This task measures the same thing on all 4,392 abstracts, pinned to one performance core, five times per variant in a shuffled order. It also checks that the two variants' matches are identical, which m11.md didn't.

## Settled for this task

These follow from reading the code when the task was written (at `b5c2c11`). Say in the notes if something found during the work argues against one, and stop before going against it.

- **The "without" side is the same index with the filter not used,** not an index built with `prefix_filter=False`. The core's public API has `Matcher::with_retrieval(RetrievalAlgorithm::CpMerge)` (`crates/core/src/matcher.rs`), and retrieval-eval already uses it: `RETRIEVERS` in `main.rs` pairs `CpMerge` ("CPMerge") with `Auto` ("Automatic", the default). The two variants therefore read the same data file, with the same layout and the same file cache. The filter's extra data (1,498 MiB of the 3,486 MiB file, by M11's sizes) is mapped but not read by CPMerge. No index is built in this task.
- **Why retrieval-eval and not threshold-speed:** the Python bindings don't expose the retrieval choice. `crates/python/src` and `python/mantis_extractor` have no `retrieval` or `cpmerge` option, so threshold-speed couldn't turn the filter off without a change to the Python API, which is out of scope. The cost: these times come from the Rust API on MedMentions, so they aren't directly comparable with threshold-speed's per-document times (X2, M11). The ratio between the two variants is the result. Say so in the results file.
- **The command:** `retrieval-eval threads --max 1 --threshold 0.9 --abstracts 4392`. With `--max 1` it times one thread only. `--abstracts` takes the first N MedMentions documents in file order, each the title and abstract joined by a space; 4,392 is the whole corpus, and `texts::medmentions` stops with an error if the file has fewer. Match options are `MatchOptions::default()` with Jaccard 0.9 (`options` in `main.rs`): the library's defaults, built-in tokenizer and span rules.
- **What is timed:** after one untimed pass over every abstract (the `expected` digest, which also warms the file cache), one thread matches every abstract once. The timed pass includes hashing each result into the digest (`format!("{groups:?}")`), for both variants, as in m11.md. That cost is the same for both, so the ratio slightly understates the filter's gain. Say so in the results file; don't change it.
- **The UMLS index:** `target/m10a/mantis/umls-2026AB.mantis`, built at `dd71e2f` with the defaults, so with the filter. Its data file is byte-identical to X6's M1 (SHA-256 beginning `77452413327c658e`). No source file under `crates/` changed between `dd71e2f` and `b5c2c11`: only Cargo manifests, a LICENSE and a README.
- **Which core:** logical CPU 2 (`/affinity 4`), a performance core, as in X2, X4b and X6. `threads` starts one worker thread, which inherits the process's affinity.
- **Five runs per variant, one variant per process, in this order:**

  | Run | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
  |---|---|---|---|---|---|---|---|---|---|---|
  | Variant | automatic | automatic | cpmerge | cpmerge | automatic | cpmerge | automatic | automatic | cpmerge | cpmerge |

  The order was drawn with Python's `random.Random("20261222-x9").shuffle` on five `cpmerge` and five `automatic`. Each run is a new process, so neither variant gets the other's warm-up, and drift over the run can't line up with the variant. Five is odd, so each variant's median is one run's value.
- **Results:** `tools/retrieval-eval/results/x9-prefix-filter.md` and `x9-prefix-filter.csv`, next to `m11.md` and `x3.md`. Aggregate numbers only.

## Part A: the tool change

All in `tools/retrieval-eval/`: `src/parallel.rs`, `src/main.rs` if needed, and `README.md`. No library code. Expected: about 15 minutes.

**A1. `--retrieval` for `threads`.** An optional `--retrieval cpmerge|automatic`, parsed with the existing `retrieval()`. With it, `threads` runs that one retriever. Without it, it runs both, as today, so the committed results' commands still work.

**A2. Print the digest.**
- After each retriever's table rows, print one machine-readable line to stdout, in the form `x9 retriever=<cpmerge|automatic> threads=1 documents=<n> seconds=<s> docs_per_second=<rate> digest=<expected>`. Use one line per thread count if `--max` allows more than one. Print `seconds` with at least 3 decimals, and the digest as a decimal `u64`, as `processes` does.
- The line goes through `write_out`, so it lands in the `--out` file as well.
- Keep the table as it is.

**A3. Compare the retrievers when both run.** When `threads` runs both retrievers, check that their digests are equal, and stop with an error naming both retrievers (no text, no digest of text beyond the hash) if they differ. The filter is meant to be exact (M11), so a difference would be a bug.

**A4. A test.** retrieval-eval has no tests yet. Add one `#[test]` in `parallel.rs` (or a `tests/` file if that suits the crate better). It builds a small index in memory from the synthetic fixture under `crates/core/tests/fixtures/synthetic/`, with the prefix filter on. It then checks that `digest` gives the same value for `CpMerge` and `Auto` at Jaccard 0.9 and 0.7, on a few made-up sentences that match fixture terms, exactly and with a one-character typo. Say in a comment that the expected equality comes from M11's requirement that every retrieval algorithm gives the same results (the `RetrievalAlgorithm` docs). If the fixture can't give a match at 0.9, use 0.8 and say so.

**A5. README.** In the M10b section's list of options, add `threads --retrieval`, the digest line, and the check of A3. Add a short X9 section with the pinned command from Part B.

**Part A is done when:** A1 to A5 are done; `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings` and `cargo test` pass in `tools/retrieval-eval`; and `cargo build --release` there has built the binary Part B runs. Also run the nine AGENTS.md commands from the repository root. Nothing they check changed, so they may run while Part A waits for review; they aren't counted in the 15 minutes. Write the notes' Part A sections. The maintainer commits Part A before Part B starts.

## Part B: the run

Expected: about 18 minutes on the machine. CPMerge matched about 59 abstracts/s on one thread in m11.md (about 17 ms each), so one pass over 4,392 abstracts takes about 75 s, and a CPMerge run (untimed pass plus timed pass) about 2.5 minutes. The default matched about 292/s (3.4 ms), about 15 s a pass and 30 s a run. Five runs of each come to about 15 minutes, plus index opens and idle checks. Record the estimate against the actual time.

### B1. Before the run: check the inputs

Record every value in the notes. If a check fails, stop and write it in the notes. Don't rebuild the index, download anything or change code: the maintainer decides.
- **Commit:** Part A's commit. `git diff --stat b5c2c11 HEAD -- crates Cargo.toml Cargo.lock` must be empty.
- **Binary:** `tools/retrieval-eval/target/release/retrieval-eval.exe`, built from Part A's commit. Record its SHA-256 and `rustc --version`. Don't rebuild it during Part B. There is no wheel or Python in this task.
- **Index:** `mantis-extractor info target/m10a/mantis/umls-2026AB.mantis` (the CLI in `target/release/`) shows `prefix_filter` true and 8,463,997 terms. Record the concept count, the pointer's and data file's sizes in bytes, and the data file's SHA-256, which must begin `77452413327c658e`.
- **UMLS release:** 2026AB, English, lowercased, as the index was built (X6).
- **MedMentions:** `tools/medmentions/data/full/data/corpus_pubtator.txt`, at the commit `tools/medmentions/fetch.py` pins. Record its SHA-256.
- **Machine:** Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro; record the Windows build and the power plan.

### B2. Protocol

One run at a time. Before each run, check that the whole machine's CPU load is 5% or less over one second, as in X4b, for example with `(Get-Counter '\Processor(_Total)\% Processor Time' -SampleInterval 1 -MaxSamples 1).CounterSamples.CookedValue`. If it is higher, wait and check again. Record each load and the start and end time of each run (UTC). Nothing else heavy runs during the run. Work files go in `target/x9/` (git-ignored).

### B3. The runs

From the repository root, in PowerShell, the ten runs in the order of "Settled for this task", each with its own output file. Run `n` with variant `v` is:

```
cmd /c start "" /b /wait /affinity 4 tools\retrieval-eval\target\release\retrieval-eval.exe threads --index target/m10a/mantis/umls-2026AB.mantis --medmentions tools/medmentions/data/full/data/corpus_pubtator.txt --label "UMLS 2026AB English" --max 1 --threshold 0.9 --abstracts 4392 --retrieval v --out target/x9/run-n-v.md
```

Keep each run's stderr in `target/x9/run-n-v.log`. If a run fails, record it, and run it again once after the other nine. If it fails again, stop.

### B4. The results file and the CSV

**`x9-prefix-filter.csv`:** one row per run, with columns `run,variant,threads,documents,seconds,docs_per_second,ms_per_document,digest_equal,cpu_load_before,start_utc`. `ms_per_document` is `1000 * seconds / documents`, and `digest_equal` says whether that run's digest equals run 1's. Every value comes from the run's `x9` line or the B2 record. Make the CSV and the medians with a short script under `target/x9/` (not committed), and give its commands in the notes. Don't type numbers by hand.

**`x9-prefix-filter.md`**, in the style of `m11.md`:
- **Header:** task X9 and the notes' link; the commit and the binary's SHA-256; the index (path, `prefix_filter`, terms, concepts, data file size and SHA-256 prefix); UMLS 2026AB English; MedMentions with its commit; the machine; the affinity (logical CPU 2, mask 0x4); the date; the run order and how it was drawn; and the B3 command.
- **Main table**, one row per variant: median documents/s, median ms per document, the range of documents/s (min–max) and the range as a percentage of the median.
- **Under it:** the ratio, Automatic's median documents/s over CPMerge's, to two decimals, and the ratio of the slowest Automatic run to the fastest CPMerge run, and the other way round, as a bound.
- **Same matches:** all ten digests are equal, or which aren't. The digest covers every abstract in order, so equal digests mean every document's matches are equal (up to a 64-bit hash collision); say that.
- **Limits, in one short paragraph:** Rust API, MedMentions only, one threshold, hashing inside the timed pass, and not threshold-speed's protocol. Link to m11.md's "Threads" for the earlier unpinned figure.
- Aggregate numbers only: no UMLS strings, no text from the abstracts.

### B5. Checks

- **Same matches:** all ten digests are equal. If they aren't, the timings stand, but write it at the top of the notes' Summary and of the results file. Don't investigate further in this task.
- **Repeats:** for each variant, the range is 10% of the median or less. If it is wider, say which runs are outliers and what the idle checks before them showed.
- **Earlier figure:** compare each median with m11.md's one-thread figures (59 and 292 documents/s) and say how far apart they are. They were on 50 abstracts and not pinned, so they don't have to agree.
- **No UMLS content:** `uv run python tools/compare/check_no_umls.py --meta 'D:\temp_umls\2026AB\META' tools/retrieval-eval/results/x9-prefix-filter.md tools/retrieval-eval/results/x9-prefix-filter.csv docs/notes/X9-prefix-filter-speed.md` passes.
- **The nine AGENTS.md commands pass,** run after the ten runs so they can't change what was measured.

## Later: the full run

Not part of this task. Each step needs its own task, or a new version of this one, after the maintainer decides.

1. **MIMIC-IV:** a loader in retrieval-eval for threshold-speed's MIMIC samples (radiology reports and discharge summaries, `measure.py prepare`), so the same command times all three of threshold-speed's cells. It must keep clinical text out of output, logs and errors (R12.2, D5).
2. **Every threshold** threshold-speed covers, 0.70 to 1.00 in steps of 0.05, Jaccard. Below 0.7 the automatic choice is CPMerge (the `RetrievalAlgorithm` docs), so the ratio there is 1 by construction.
3. **QuickUMLS on the same night,** if the paper wants ratios to QuickUMLS from the same run as the with/without figures. That adds about 1.3 hours (X2).
4. **Optionally, threshold-speed's own protocol** for both variants, which first needs the retrieval choice in the Python API. That is a library change and needs a decision.

Results of the full run go in new files. They don't overwrite this task's.

## Out of scope

- Library code: `crates/`, `python/`, `Cargo.toml`, `Cargo.lock`, `pyproject.toml`, `uv.lock`.
- Building any index, or an index with `prefix_filter=False`.
- threshold-speed, QuickUMLS, MIMIC-IV, and thresholds other than 0.9.
- Changing what `threads` times, its table, or the other retrieval-eval commands, beyond A1 to A3.
- Investigating a difference in matches or a wide range: record it only.
- The README's or the paper's numbers: only the result file and the notes.
- `docs/plan.md`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `AGENTS.md` and CI.
- Committing anything from `target/`.
- Any git commit, push or branch.

## Done when

- **Part A:** done as above, and committed by the maintainer.
- **Part B:** B1 to B5 are done, and `x9-prefix-filter.md` and `x9-prefix-filter.csv` hold the run, with the commit, the command, the binary, the index settings and sizes, the UMLS release, the machine and the date.
- The notes are written.

## Notes file

Write `docs/notes/X9-prefix-filter-speed.md` with these sections:
- **Summary:** the ratio with both medians, in two or three lines; whether the matches were equal; whether the repeats were within 10%.
- **Part A:** what changed in the tool, and the test.
- **Setup:** commit, binary and its hash, rustc, index and its hash and sizes, MedMentions and its hash, machine, affinity.
- **The run:** a table of the ten runs with variant, idle load, start and end time, seconds and documents/s; the estimate against the actual time.
- **Results:** a link to the results file, the comparison with m11.md (B5), and the script commands that made the CSV.
- **Deviations:** check `git diff` against this file.
- **Questions**
- **Draft commit message** for each part: a plain description only.

Then stop.

## Questions for the maintainer

None open. Decided when the task was written (maintainer, 2026-12-22): MedMentions only, all 4,392 abstracts; Jaccard 0.9 only; no QuickUMLS; retrieval-eval's Rust API rather than threshold-speed; MIMIC-IV, the other thresholds and QuickUMLS are left for [the full run](#later-the-full-run).
