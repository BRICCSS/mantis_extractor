# X4b: GeoNames matching, pinned and repeated, with Jaccard 0.9

**Status:** Proposed 2026-12-22; questions answered the same day. Ready to assign. Not part of the release plan. Replaces run 8 in X4's later full rerun, so that run doesn't repeat it.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's i9-12900K machine, the one that ran X4 run 8). Part A is a tool change, then the maintainer commits it. Part B is the run, on an idle machine, after Part A is committed.
**Notes:** write [notes/X4b-geonames-pinned-repeats.md](../notes/X4b-geonames-pinned-repeats.md) when done (both parts, one file; Part A writes its sections first).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [decisions.md](../decisions.md): D5 (aggregates only), D7
- [tools/geonames/README.md](../../tools/geonames/README.md), [tools/geonames/bench.py](../../tools/geonames/bench.py) and [tools/geonames/tests/test_bench.py](../../tools/geonames/tests/test_bench.py)
- [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md) and `benchmark.json`, as committed in `2b5e9be`: X4 run 8, the run this task repeats
- [notes/X4-benchmark-reruns.md](../notes/X4-benchmark-reruns.md): Setup, The night, Reference probes, Deviations
- [notes/X5-worker-memory.md](../notes/X5-worker-memory.md): "The one alert" (an unpinned single worker on an efficiency core)
- [notes/X6-index-build-comparison.md](../notes/X6-index-build-comparison.md): Reference probes (the command and how it is pinned)
- [tasks/X4a-geonames-doc-numbers.md](X4a-geonames-doc-numbers.md): it quotes this task's results in the docs, and its cities500 check is now Part B step 3 here

## Goal

Find out whether the irregular throughput in X4 run 8 is noise.

In run 8, throughput falls steadily with vocabulary size on GeoVirus and the synthetic text, but not on MedMentions:
- At 1.0, cities500 matched 1,837 MedMentions documents/s against 1,501 for cities15000, although it found about 6 times as many entries. allCountries (1,357) beat allCountries-PA (1,037).
- At 0.8, cities500 got 1,285 against 911 for cities15000.
- M9's laptop run fell steadily in every row.

Each run 8 cell is one timed pass of 0.1 to 3.1 s after one untimed pass, and `bench.py` doesn't pin. So a single process can run partly on an efficiency core (the i9-12900K has 8 performance and 8 efficiency cores). The p50 per document moves with the throughput (0.63 against 0.54 ms), so the whole pass ran at a different speed, not a few outlier documents. The reference probes and the threshold-speed runs were pinned; this benchmark wasn't.

This task repeats run 8 with the same inputs, binaries and settings, and changes only three things: matching pinned to one performance core, several timed passes per cell in an order that drift can't line up with, and Jaccard 0.9 added.

## Settled for this task

- **Which core:** logical CPU 2 (`/affinity 4`), a performance core. It is the core the reference probes, the threshold-speed runs and X4's one-core runs already use, so the probes describe the core the benchmark runs on. Matching in `bench.py` is one Python thread calling into Rust, which starts no threads of its own, so one logical CPU is enough. Part A confirms this from the code, and nothing found there argues for another core.
- **Pin the whole process, builds included.** Nothing in `crates/core/src` or `crates/cli/src` starts a thread outside the tests (at the time of writing). `build` is therefore single-threaded, and pinning it to a performance core can't starve it. A process started with `start /affinity 4` passes its affinity to the child processes it starts (`measure_command.py` and the CLI build). So no pinning code is needed, only code that records the affinity. Part A checks the claim (see A1). The builds' times are then pinned measurements too; say so in the results header.
- **Thresholds 1.0, 0.9 and 0.8**, given on the command line. The tool's default stays 1.0 and 0.8. 0.9 is the library's default and the paper's; 1.0 is what the GeoNames example recommends for place names.
- **Five timed passes per cell.** With 0.9 added, one pass over all 36 cells is about 33 s of matching, so a warm-up and five timed passes take about 3.5 minutes. Five is odd, so the median is one pass's value.
- **Results replace** `tools/geonames/results/benchmark.md` and `benchmark.json`. Run 8 stays in git history (`2b5e9be`).

## Part A: the tool change

All in `tools/geonames/`: `bench.py`, `tests/test_bench.py` and `README.md`. No library code.

**A1. Check the threading claim.** Search `crates/core/src`, `crates/cli/src` and their dependencies in `Cargo.lock` for threads that `build` or matching could start (`std::thread`, `thread::scope`, `rayon` and similar). If `build` can use more than one thread, stop and write it in the notes: then only the matching phase may be pinned, which needs `bench.py` to set its own affinity after the builds, and the maintainer decides first.

**A2. Record the affinity.** Add `environment.affinity` to the JSON: the process affinity mask as a hex string and the list of logical CPUs it allows. On Windows, read it with `GetProcessAffinityMask` through `ctypes` (`bench.py` already uses `ctypes`); elsewhere use `os.sched_getaffinity(0)`. Show it in the results header as `- **Affinity:** logical CPUs 2 (mask 0x4)`, or "not pinned" when the mask allows every logical CPU. No option sets the affinity; the run sets it with `start /affinity 4`.

**A3. `--repeats N`** (default 1) and **`--seed S`** (default 0, used only when N > 1).
- **N = 1 keeps today's behavior and order:** for each vocabulary, open it, then for each text and threshold one untimed pass and one timed pass. The report's tables don't change.
- **N > 1:**
  - Open every vocabulary first, in today's order, each first in its process, and record `open_ms` as today.
  - Make every cell's extractor, then run one untimed pass of every cell, in today's order.
  - Then run N rounds. Each round times every cell once, in an order shuffled with `random.Random(S + round)`, where `round` counts from 1. Record each round's order.
  - The shuffle keeps drift over the run from lining up with vocabulary size, and the untimed passes all come before any timed one.
- **Tally the matches in every timed pass,** as today, outside the timed interval. Every pass of a cell must give the same tally. If one doesn't, record it and report it at the end of the run. Don't stop: the run's other numbers are still worth seeing. Matching is deterministic (R8.6), so a difference would be a bug.
- **`--budget`** still limits each timing loop. A cell is `stopped_by_budget` if any of its passes was stopped.

**A4. The JSON.** Keep every key `benchmark.json` has now, with the same meaning where it can stay the same. The paper's figure script reads:
- `builds[...].measured.returncode` and `builds[...].measured.seconds`;
- `builds[...].info.term_count` and `builds[...].info.concept_count`;
- `counts[...].concepts`;
- per cell: `text`, `vocabulary`, `threshold`, `docs_per_second`, `documents`, `timed_documents` and `stopped_by_budget`.

Per cell, with N passes:
- `docs_per_second`, `mb_per_second` and `seconds` are the median over the passes. With N odd and every pass complete, these are all the same pass's values.
- `p50_ms` and `p99_ms` are taken over every timed document of every pass, pooled.
- `timed_documents` is the smallest count over the passes, so a figure that checks `timed_documents == documents` notices any incomplete pass.
- `tally` is the first pass's tally.
- New keys: `repeats` (N), `docs_per_second_min` and `docs_per_second_max`, and `passes`. `passes` is a list with one entry per pass, holding `round`, `position` (its place in that round's order), `seconds`, `docs_per_second`, `mb_per_second`, `p50_ms`, `p99_ms`, `timed_documents`, `stopped_by_budget` and `tally_equal` (whether its tally equals the first pass's).

At the top level, add `repeats`, `seed` and `rounds` (each round's cell order as a list of `[vocabulary, text, threshold]`). Don't remove or rename anything.

**A5. The Markdown.** Keep the current structure and columns. With N > 1:
- **Matching tables:** after `Docs/s`, add a `Range` column (min–max over the passes), and say in the section's text that `Docs/s`, `s` and `MB/s` are medians of N passes and that p50 and p99 are taken over all of them.
- **Header:** add the repeat count and seed, and add the affinity line (A2) in every case.

**A6. `--previous PATH`:** an earlier `benchmark.json` to compare with. When it is given, add a section **Compared with the previous run** at the end. It has one table per text, with a row for each vocabulary and threshold that both runs have:
- **Columns:** previous docs/s, this run's median, the ratio, and whether groups, entries, the largest group and both after-exclude counts are equal.
- **Order:** rows ordered by term count. Under each table, one generated line per threshold says whether this run's median docs/s falls steadily as the term count grows: yes, or which neighbouring pair breaks the order.

The text in that section is generated, so the results file stays the tool's output.

**A7. Tests** in `tests/test_bench.py`, offline, on the synthetic fixture `crates/core/tests/fixtures/synthetic/geonames.txt`, or on a fake matcher where an index isn't needed. They don't need GeoNames, GeoVirus or MedMentions. Each test says in a comment which step of this task it checks.
- `--repeats 1` gives today's cell order, and one pass per cell.
- With N > 1, every cell is timed N times, the untimed passes all come first, and the round orders follow from the seed (the same seed gives the same orders, and a different one gives different orders).
- Medians, min and max, and pooled p50 and p99 on a fake matcher with known times.
- A pass with a different tally is reported, not hidden.
- The JSON keeps every key listed in A4, and the new keys are present.
- `--previous` on two small JSON files written by the test: ratios, equal and unequal tallies, and both answers of the "falls steadily" line.
- The affinity is read and written in both forms. On Windows, also compare it with what `os.sched_getaffinity` would give where available; skip that part where it isn't.

**A8. README.** In `tools/geonames/README.md`, document `--repeats`, `--seed` and `--previous`. Also give the pinned command from Part B, and the fact that the affinity is recorded, not set.

**Part A is done when** A1 to A8 are done, `uv run pytest tools/geonames` passes, and the nine AGENTS.md commands pass. Write the notes' Part A sections. The maintainer commits Part A before Part B starts.

## Part B: the run

Expected time: about 12 minutes on the machine, 20 at most. Run 8 took 6 minutes (359 s): 4.5 minutes of builds (270 s), about 45 s for the data and count checks, and about 45 s of matching (a warm-up and one timed pass, 22 s each). Record the estimate against the actual time for each step, as the X4 notes did:

| Step | Estimate |
|---|---:|
| B1, input checks (hashing about 5 GB of data and index files) | 1 min |
| Reference probe 1 | 35 s |
| Cities500 check, three builds | 15 s |
| Benchmark: builds | 4.5 min |
| Benchmark: data and count checks | 45 s |
| Benchmark: matching, a warm-up and five timed passes over 36 cells (about 33 s a pass, since 0.9 should fall between 1.0 and 0.8), plus tallying every pass | 3.5–4 min |
| Reference probe 2 | 35 s |
| Idle checks between steps | under 1 min |
| **Timed part, in all** | **about 12 min** |

The AGENTS.md commands afterwards take a few more minutes. They aren't timed and don't need an idle machine.

### B1. Before the run: check the inputs

Record every value in the notes. If a check fails, stop and write it in the notes. Don't download, regenerate or rebuild anything in that case: the maintainer decides.
- **Commit:** Part A's commit. `git diff --stat dd71e2f HEAD -- crates python Cargo.toml Cargo.lock pyproject.toml uv.lock` must be empty.
- **CLI:** `target/release/mantis-extractor.exe` with SHA-256 `c9d84f33e6e7bbe4fc62596cb53af24c275421081bfd4f5838a08bababfe5638`, built at `dd71e2f`. Don't rebuild it: run `bench.py` with `--no-cargo`.
- **Extension:** `python/mantis_extractor/_core.pyd`, the file the `.venv` editable install loads, with SHA-256 `7bb729f05788c37be5ed3089318595796e98959a6326c95dbd1a05c805b9ef63`. Part A's `uv sync` may have built it again from the same source. If the hash differs, record the new one and go on: the code is unchanged (the `git diff` above), and B5's output check shows whether the results are too.
- **GeoNames files, downloaded 2026-12-22:**
  - `bench.py` already checks the data against `tools/geonames/data/manifest.json`.
  - Also check that the manifest's SHA-256 values are the ones run 8 recorded. They begin `d4b77ce6108b` (`allCountries.txt`), `348432600721` (`cities15000.txt`) and `36b83a4ee85f` (`cities500.txt`), as in run 8's `benchmark.md`.
  - `benchmark.json` holds no input hashes: the full values are in the manifest. (The X4 notes say otherwise; that is a slip in the notes.)
  - If the files are gone or differ, stop.
- **GeoVirus** at commit `6947d464` (the manifest's entry).
- **MedMentions** at the commit `tools/medmentions/fetch.py` pins, in `tools/medmentions/data/full/data/corpus_pubtator.txt`.
- **Synthetic text:** `tools/geonames/data/synthetic/cities500-1/manifest.json` with SHA-256 `046dc513ea23dfcd4f5e5fd3199b9b94f44d57a182dea336c29d4db11e1c94f4`.
- **Run 8's indexes:** record the SHA-256 of the four data files that `tools/geonames/data/indexes/*.mantis` point to now, before step 4 rebuilds them.
- **Run 8's results:** `git show 2b5e9be:tools/geonames/results/benchmark.json > target/x4b/run8.json`.

### B2. Protocol

One timed step at a time. Before each one, check that the whole machine's CPU load is 5% or less over one second, as on the X4 night, for example with `(Get-Counter '\Processor(_Total)\% Processor Time' -SampleInterval 1 -MaxSamples 1).CounterSamples.CookedValue`. If the load is higher, wait and check again. Record each load and time. Nothing else heavy runs during the run. Work files go in `target/x4b/` (git-ignored).

### B3. The steps, in this order

1. **Reference probe 1**, as in X6's notes. Record its passes, seconds and ms per abstract:

   ```
   cmd /c start "" /b /wait /affinity 4 tools\retrieval-eval\target\release\retrieval-eval.exe profile-loop --index target/m10a/mantis/umls-2026AB.mantis --medmentions tools/medmentions/data/full/data/corpus_pubtator.txt --stopwords target/m10a/stopwords.json --docs 50 --threshold 0.9 --seconds 30
   ```

   Check that the binary, the UMLS index and `stopwords.json` (180 words) are the ones the X4 night used. The binary was built 2026-12-21; its SHA-256 was `7c067218ccd1b613…` when this task was written. If it differs, say so. Don't rebuild it.
2. **The cities500 check for X4a,** moved here from X4a's former Part A. It confirms that the example's own mapping builds exactly the cities500 index the benchmark builds, and it must run before step 3 rebuilds the indexes.
   - Copy `docs/examples/geonames/geonames.toml` to `target/x4b/geonames.toml`, changing only `path`, to `"../../tools/geonames/data/cities500.txt"`. Show the one-line difference with `git diff --no-index`.
   - Build it three times, each to its own output and each after an idle check, pinned like the benchmark:

     ```
     cmd /c start "" /b /wait /affinity 4 .venv\Scripts\python.exe tools/retrieval-eval/measure_command.py --label cities500-example-1 --out target/x4b/example-1.json --stdout target/x4b/example-1.log -- target/release/mantis-extractor.exe build --mapping target/x4b/geonames.toml --output target/x4b/example-1/cities500.mantis --source-name geonames
     ```

     Do the same with `-2` and `-3`.
   - For each build, record `info`'s `concept_count`, `term_count` and `prefix_filter`, its data file's SHA-256, and its seconds and peak memory.
   - **Same index** means 237,873 concepts, 244,681 terms, the prefix filter, and a data file byte for byte the same as run 8's cities500 data file (B1). Write the result in the notes, for X4a.
3. **The benchmark,** pinned:

   ```
   cmd /c start "" /b /wait /affinity 4 .venv\Scripts\python.exe tools/geonames/bench.py --no-cargo --thresholds 1.0,0.9,0.8 --repeats 5 --seed 20261222 --previous target/x4b/run8.json
   ```

   With every other default: all four vocabularies, all three texts, `--budget 600`. It rebuilds the four indexes, as run 8 did. The figure script needs `builds[...].measured`, which `--skip-build` leaves empty.
4. **Reference probe 2,** as probe 1.

### B4. One hand-written line in the results

As in X4 (deviation 5), add one line to `benchmark.md`'s header under **Builds and run**. It names task X4b, says the CLI and extension were built at `dd71e2f` (with their hashes), and says the run was started with `cmd /c start "" /b /wait /affinity 4`, so builds and matching both ran on logical CPU 2. Everything else in the file is the tool's output. Keep the GeoNames attribution (CC BY 4.0) and the raw-pass paragraph as the tool writes them.

### B5. Checks

- **Concept counts:** every index's concept count equals the independent count (34,301; 237,873; 13,485,520; 5,779,691).
- **Same indexes:** every rebuilt index's data file is byte for byte the same as run 8's (B1). If one isn't, record it; it isn't an error in itself, but say so plainly.
- **Same matches:** at 1.0 and 0.8, every cell's groups, entries, largest group and both after-exclude counts equal run 8's exactly, as the comparison section shows. Matching output doesn't depend on timing. Every pass of every cell has `tally_equal` true. If any of these fails, the timings stand but the run is flagged in the notes' Summary.
- **0.9:** no earlier result to compare with. Check only that its groups and entries fall between those at 1.0 and 0.8 for each cell, and record any that don't.
- **Machine speed:** the two probes within 3% of each other, and both within 3% of the X4 night's 1.653–1.654 ms per abstract. Otherwise, say how far apart they are.
- **No UMLS content:** `uv run python tools/compare/check_no_umls.py --meta 'D:\temp_umls\2026AB\META' tools/geonames/results/benchmark.md docs/notes/X4b-geonames-pinned-repeats.md` passes. GeoNames isn't from UMLS, but run it anyway, as X4 did.
- **The nine AGENTS.md commands pass,** run after the benchmark so that `uv sync` and `cargo` can't change what it ran.

### B6. What the notes say about the result

- **Is it noise?** For each text and threshold, compare the medians and ranges with run 8's single pass. Give the "falls steadily" line from the comparison section.
- **If throughput still doesn't fall steadily** with vocabulary size somewhere, record where and by how much, with the ranges, as an open question for later. Don't investigate it in this task: no profiling, no extra runs, no code change.
- **If the ranges are wide** (max more than 10% above min) in some cells, say which ones.

## Out of scope

- Library code: `crates/`, `python/`, `Cargo.toml`, `Cargo.lock`, `pyproject.toml`, `uv.lock`.
- `fetch.py`, `synthtext.py`, the mappings, `exclude.txt`, and new downloads or regenerated text.
- Pinning code in `bench.py` (unless A1 finds `build` multithreaded and the maintainer agrees).
- The docs that quote GeoNames numbers (README.md, the worked example, M9's notes): that is X4a, after this task.
- Investigating any irregularity this run finds.
- Other X4 runs, X5, X6 and X7.
- `docs/plan.md`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `AGENTS.md` and CI.
- Committing anything from `target/` or `tools/geonames/data/`.
- Any git commit, push or branch.

## Done when

- **Part A:** done as above, and committed by the maintainer.
- **Part B:** B1 to B5 are done; `benchmark.md` and `benchmark.json` hold the new run, with the commit, commands, input hashes, machine, affinity, repeats, seed and date; and the cities500 check's result is in the notes for X4a.
- The notes are written.

## Notes file

Write `docs/notes/X4b-geonames-pinned-repeats.md` with these sections:
- **Summary:** whether run 8's irregularity was noise, in two or three lines; the output and probe checks; and the cities500 check's result for X4a.
- **Part A:** what changed in the tool, and A1's threading finding with the files and lines it rests on.
- **Setup:** commit, binaries and their hashes, inputs and their hashes, machine, affinity.
- **The run:** a table of every step with its estimate, its actual time and the idle load before it.
- **Reference probes**
- **The cities500 check** (B3 step 2)
- **Results:** the comparison with run 8 (B6), with a link to the results file.
- **Deviations:** check `git diff` against this file.
- **Questions**
- **Draft commit message** for each part: a plain description only.

Then stop.

## Questions answered

Maintainer, 2026-12-22:

1. **Pinned builds.** Keep them: the whole process is pinned, builds included. X4a quotes the pinned build times. (If A1 finds `build` multithreaded, that still stops the task for a decision.)
2. **Five passes.** Keep five.
