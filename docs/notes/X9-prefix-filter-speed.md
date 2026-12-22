# X9 notes: how much of the one-core speed is the prefix filter

Task: [tasks/X9-prefix-filter-speed.md](../tasks/X9-prefix-filter-speed.md). Results: [tools/retrieval-eval/results/x9-prefix-filter.md](../../tools/retrieval-eval/results/x9-prefix-filter.md) and `x9-prefix-filter.csv`.

## Summary

- **The prefix filter makes one-core matching 6.48× as fast** on UMLS 2026AB English at Jaccard 0.9: a median of 484.0 documents/s (2.07 ms each) against 74.7 (13.39 ms) for CPMerge alone, on all 4,392 MedMentions abstracts, on the same index. The run-to-run bounds are 6.23–7.10×.
- **Same matches:** all ten runs give the same digest, so both variants return the same matches on every document.
- **Repeats:** within 10% for both variants (Automatic 4.8%, CPMerge 8.0%).
- **Part B ran on Part A's code before it was committed,** at the maintainer's request to proceed (deviation 1).

## Part A

All in `tools/retrieval-eval/`; no library code.
- **`threads --retrieval cpmerge|automatic`** (A1) runs one retriever; without it, both, as before. Parsed with the existing `retrieval()`.
- **An `x9` line per row** (A2), after the table: `x9 retriever=… threads=… documents=… seconds=… docs_per_second=… digest=…`, through `write_out`, so it is in the `--out` file too. The table is unchanged.
- **The retrievers' digests are compared** (A3) when both run. A difference stops the command with `<first> and <other> give different results`, naming only the retrievers.
- **Tests** (A4): retrieval-eval's first two. `retrievers_give_the_same_digest` builds the synthetic fixture (`crates/core/tests/fixtures/synthetic/`) in memory with `prefix_filter: true` and checks that `digest` is equal for `CpMerge` and `Auto` at 0.9 and 0.7, on three made-up sentences with exact and misspelled fixture terms. At least one sentence matches at each threshold. `different_digests_are_reported_by_name` checks A3's error. `cargo test` in `tools/retrieval-eval`: 2 passed.
- **README** (A5): the option, the line and the check in the M10b list, and an X9 section with the pinned command.
- **Checks:** `cargo clippy --all-targets -- -D warnings` and `cargo test` pass in `tools/retrieval-eval`. `cargo fmt --check` there doesn't, but only on lines that were already there (deviation 2).

## Setup

- **Commit:** `db2a05c` (HEAD at run time) plus Part A's uncommitted changes, SHA-256 of `git diff -- tools/retrieval-eval/README.md tools/retrieval-eval/src`: `fabe1df241133d3a4ac75d02c037d800d3500918a66fe62f1bea2962ab55f0de`, the same before and after the run. `parallel.rs`: `d41a573726f844332d8c1f2acb09fe653138a4f08b818a07e9c2f678d91947a4`. `git diff --stat b5c2c11 HEAD -- crates Cargo.toml Cargo.lock` is empty.
- **Binary:** `tools/retrieval-eval/target/release/retrieval-eval.exe`, built from that code with `cargo build --release`, SHA-256 `3894300a4ea52080f537e2cc229f7b883758ac574dd335809bada33b81fe4ad6`. rustc 1.100.1 (20ddd0171 2026-11-25). No wheel or Python.
- **Index:** `target/m10a/mantis/umls-2026AB.mantis` (pointer 116 bytes) and `umls-2026AB.mantis.18f373d20a7b6554.mantisdata` (3,655,193,724 bytes), SHA-256 `77452413327c658e4cb799680986080dec2d3b439205a5657f8ad4c5b72e84c2`, as the task expects. `info`: version 0.0.3, ENG, lowercase, `prefix_filter` true, 8,463,997 terms, 3,549,700 concepts. UMLS 2026AB.
- **MedMentions:** `tools/medmentions/data/full/data/corpus_pubtator.txt`, commit `14578232bb6cdf290fea9dd7fee60a3e01ee6fd5` (`sources.json`), SHA-256 `94edc44763e191ac04fd3f62a115d2eda5d089f10b6e93ca43ad0247f377b8fe`.
- **Machine:** Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro, build 26300.10251, power plan "Audio Workstation" (`0665351b-…`). Affinity logical CPU 2 (mask 0x4) for every run.

## The run

Driven by `target/x9/run.py` (not committed): an idle check before each run (CPU load 5% or less over one second, through `Get-Counter`, checking again every 10 s), then the B3 command, with the run's stderr kept in `target/x9/run-n-v.log`. Times are UTC, 2026-12-22. "Load" lists every check, the last one the passing one.

| Run | Variant | Load before, % | Start | End | Timed s | Documents/s |
|---:|---|---|---|---|---:|---:|
| 1 | automatic | 7.76, 2.49 | 19:42:48 | 19:43:06 | 8.89 | 493.9 |
| 2 | automatic | 2.27 | 19:43:08 | 19:43:27 | 9.33 | 470.6 |
| 3 | cpmerge | 6.47, 3.64 | 19:43:40 | 19:45:37 | 58.12 | 75.6 |
| 4 | cpmerge | 13.59, 2.66 | 19:45:50 | 19:47:47 | 58.79 | 74.7 |
| 5 | automatic | 6.13, 8.85, 10.91, 3.88 | 19:48:23 | 19:48:42 | 8.96 | 490.3 |
| 6 | cpmerge | 4.53 | 19:48:44 | 19:50:46 | 60.47 | 72.6 |
| 7 | automatic | 13.93, 10.13, 1.56 | 19:51:10 | 19:51:29 | 9.10 | 482.6 |
| 8 | automatic | 2.28 | 19:51:31 | 19:51:49 | 9.07 | 484.0 |
| 9 | cpmerge | 2.00 | 19:51:51 | 19:53:55 | 63.11 | 69.6 |
| 10 | cpmerge | 7.84, 17.8, 4.60 | 19:54:19 | 19:56:19 | 58.23 | 75.4 |

- **Estimate against actual:** 18 minutes estimated, 13.5 minutes actual (19:42:48–19:56:19). Both variants were faster than m11.md's unpinned rates, on which the estimate rested.
- **The slowest CPMerge run** is run 9 (69.6 documents/s, 6.8% under the median). Its idle check passed at 2.0% on the first try, so nothing points to a cause; it stays in.

## Results

See the [results file](../../tools/retrieval-eval/results/x9-prefix-filter.md).

- **Against m11.md's "Threads"** (one thread, 50 abstracts, not pinned): CPMerge 74.7 against 59 documents/s (+27%), Automatic 484.0 against 292 (+66%), and a gain of 6.48× against 4.9×. The task didn't expect agreement. Pinning to a performance core, and 4,392 documents instead of 50, are the likeliest reasons; this task doesn't test which.
- **How the CSV and medians were made:** `.venv/Scripts/python.exe target/x9/collect.py` (not committed). It reads `target/x9/runs.json` and each run's single `x9` line, checks the retriever and thread count, writes `x9-prefix-filter.csv`, and prints the medians, ranges, ratio, bounds and digest check. The results file's numbers are copied from its output.

## Checks

- **Same matches:** all ten digests are `10628546538909602629`.
- **Repeats:** Automatic 470.6–493.9 (4.8% of the median), CPMerge 69.6–75.6 (8.0%). Both are within 10%.
- **`check_no_umls.py`** on the results file, the CSV and these notes: 0 hits against 5,556,470 terms. Run on the task file as well, it finds one: "more than one" (task line 55), an ordinary English phrase that happens to be an MRCONSO term, not UMLS content.
- **The nine AGENTS.md commands pass,** run after the ten runs: `cargo fmt --all --check`, `cargo clippy` (workspace), `cargo test` (every suite ok), `uv sync`, `ruff format --check` (239 files), `ruff check`, `pyright` (0 errors), `pytest` (144 passed, 1 skipped) and `stubtest`.

## Deviations

1. **Part B ran before the maintainer committed Part A.** The maintainer asked for the task to run while they were away. The code is identified by its diff hash (Setup), as X4b did.
2. **`cargo fmt --check` fails in `tools/retrieval-eval`** on 13 places that were already there (`main.rs`, `mem.rs`, `parallel.rs`, `texts.rs`). The crate isn't in the workspace, so `cargo fmt --all` has never formatted it. The new code is formatted. A first `cargo fmt` reformatted the old code too; I undid that, to keep the change to the task. The maintainer later had the whole tool formatted (Questions, item 1).
3. **The `x9` lines come after the whole table,** not after each retriever's rows (A2), so the Markdown table stays one table.
4. **The first start of the run failed.** The driver passed the command to `cmd` as a list, so Python escaped `start`'s empty title `""` as `\"\"`. `start` then tried to open `\\`. Windows showed the maintainer a "cannot find '\\'" dialog, and runs 1–3 exited with "Access is denied" before matching anything. I stopped the driver and passed the command as one string. The driver now also stops at the first failed run. A check on 20 abstracts ran all ten runs cleanly (equal digests, results under `target/x9/smoke/`, not used), then the full run started from run 1.
5. **A smoke run before B1,** unpinned, both retrievers in one process on 20 abstracts, to check A2 and A3 on the real index. Not a result.

## Questions

1. **Format the whole tool?** Answered (maintainer, 2026-12-22): yes. `cargo fmt` was run once in `tools/retrieval-eval`, and the result was committed with X9 in `e55bc77`; `cargo fmt --check` now passes there.

## Draft commit messages

Part A:

```
retrieval-eval: one retriever per threads run, with a result digest

threads takes --retrieval cpmerge|automatic, prints a machine-readable
line per row with a digest of every result, and stops if the
retrievers' digests differ when both run. Adds the tool's first tests
and documents the X9 command.
```

Part B:

```
Record X9: the prefix filter's share of one-core speed

All 4,392 MedMentions abstracts at Jaccard 0.9 on UMLS 2026AB, one
thread pinned to logical CPU 2, five runs per retriever in a shuffled
order: 484.0 against 74.7 documents/s for CPMerge alone (6.48x), with
the same matches on every document.
```
