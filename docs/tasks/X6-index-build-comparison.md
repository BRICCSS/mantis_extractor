# X6: Index build time, memory and size against QuickUMLS on full English UMLS

**Status:** Reduced to a first pass on 2026-12-21: one pair of builds (see [Reduced scope](#reduced-scope-for-the-first-pass)). Not part of the release plan.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's i9-12900K machine, which holds UMLS 2026AB).
**Notes:** write [notes/X6-index-build-comparison.md](../notes/X6-index-build-comparison.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R7.2, R12
- [decisions.md](../decisions.md): D4, D5
- [tools/retrieval-eval/README.md](../../tools/retrieval-eval/README.md#real-umls-m10a): how M10a built both indexes, and [measure_command.py](../../tools/retrieval-eval/measure_command.py)
- [tools/retrieval-eval/results/m11.md](../../tools/retrieval-eval/results/m11.md#building-the-umls-index) and [umls-2026AB.md](../../tools/retrieval-eval/results/umls-2026AB.md#build): the builds measured so far
- [tasks/X4-benchmark-reruns.md](X4-benchmark-reruns.md): its rules for timed runs, which this task follows

## Reduced scope for the first pass

Decided by the maintainer on 2026-12-21. Where this section and the rest of the file differ, this section applies.

- **One pair of builds:** Q1 (QuickUMLS), then M1 (Mantis Extractor), in place of three alternating pairs. "At least two builds per engine" counts M11's builds: the result puts the new pair beside M11's three Mantis Extractor builds and one QuickUMLS install from [m11.md](../../tools/retrieval-eval/results/m11.md#building-the-umls-index), and gives the time ratio for each night.
- **Checks:** as under "The builds". With one Mantis Extractor build, the byte-identical comparison of data files isn't possible, so compare the counts and size with M11's instead.
- **Why one pair is enough:**
  - Size on disk depends only on the data, so M11's sizes and ratio (75%) need only confirming.
  - The time ratio gains a second night, with peak working set and versions recorded.
  - QuickUMLS's install has to be built anyway, for [X5](X5-worker-memory.md)'s copies, so timing it costs little extra.
- **Night:** first in the timed phase, before X4's run 8 and X5, at `dd71e2f`. The night's two reference probes, at the start and end of the timed phase, serve all three tasks.
- **Keep both builds.** X5 copies the QuickUMLS install.

**Answers to the questions:**
1. Run now, at `dd71e2f`.
2. On the same night as X4's run 8 and X5, before them, and they reuse its install.
3. Keep the builds.
4. Name the file `tools/retrieval-eval/results/umls-2026AB-build.md`.
5. One pair.

## Goal

One result file that compares building the index for Mantis Extractor and for QuickUMLS on every English row of UMLS 2026AB: wall time, peak private memory, peak working set and size on disk, with term and concept counts, and with at least two builds per engine to show the spread. The README's two claims about building get checked against it.

This task is measurement only: no library, CLI or tool code changes, and no change to the README.

## Where the README's claims come from

[README.md](../../README.md) says: "Building indexes for concepts is also about 10x faster, using about three quarters of the size on disk." The sentence links to nothing. The committed results with build numbers:

| Result | Index | Mantis Extractor | QuickUMLS | Time ratio | Size ratio |
|---|---|---|---|---:|---:|
| [retrieval-eval/results/m11.md](../../tools/retrieval-eval/results/m11.md#building-the-umls-index), 2026-12-19 | all English, **with** the prefix filter | 140–148 s (3 builds), 3,486 MiB | 1,507 s (1 install), 4,640 MiB | 10.2–10.8× | 75% |
| the same | all English, without the filter | 123–130 s (2 builds), 1,988 MiB | the same install | 11.6–12.3× | 43% |
| [retrieval-eval/results/umls-2026AB.md](../../tools/retrieval-eval/results/umls-2026AB.md#build) (M10a), 0.0.1 | all English, before the filter existed | 100 s (1 build), 1,988 MiB | 1,036 s (1 install), 4,640 MiB | 10.4× | 43% |
| [accuracy/results/medmentions-umls-2026AB.md](../../tools/accuracy/results/medmentions-umls-2026AB.md) (M7), 0.0.1 | st21pv's 18 sources, before the filter | 56 s, 1.14 GB | 585 s, 2.8 GB | 10.4× | 41% |
| [retrieval-eval/results/build.md](../../tools/retrieval-eval/results/build.md) (M8) | synthetic, 1M and 10M terms | 8.9 s, 105.5 s | none | | |

**Both claims come from m11.md,** the only result for the full English index with the filter, which is the default. [M11's notes](../notes/M11-prefix-filter.md#part-d-measurements) give the same figures (10.2–10.8× and 75%). M10a and M7 support "about 10x" but give 43% and 41% for size, because they predate the filter. M8 has no QuickUMLS build.

So the claims are supported, but by a weak measurement:
- **One QuickUMLS install.** The only other one (M10a) took 1,036 s, against 1,507 s in M11. M11 says the machine was about 30% slower that night: the same Mantis Extractor builds took 112 s and 97 s that afternoon. Pairing M11's Mantis Extractor builds with M10a's install would give about 7×.
- **Uncommitted code.** M11's builds came from `dcd29df` plus Part C's uncommitted changes.
- **No peak working set** in M11 for either engine, and no input or software versions in the build section.

## What changed since the committed builds

- **Indexes built before the rename can't be opened.** Commit `0517a13` changed the index magic bytes, so every Mantis Extractor build here is new. QuickUMLS's installs are in QuickUMLS's own format and aren't affected, but this task builds them again anyway, since its install time is the point.
- **The version is still 0.0.3, but no tag names the current code** (the `v0.0.3` tag is at `4f0064b`, before the rename). See question 1.
- **Build code hasn't changed since M11** apart from the names, so Mantis Extractor's counts and sizes should equal M11's.

## Rules for every build

These follow X4's rules for timed runs.

- **Machine:** Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro. Both engines on the same night.
- **One build at a time on an idle machine.** Before the night, the maintainer closes other programs, pauses Windows Update, turns off sleep and keeps the same power plan as before. Before each build, check that the CPU is idle (as `measure.py run --wait-idle` in threshold-speed does) and record the check in the log. No other build, test or work runs during a timed build. Don't change Windows Defender's settings; record whether `target/` is excluded from real-time scanning.
- **The commands M10a used,** each wrapped in [measure_command.py](../../tools/retrieval-eval/measure_command.py):
  - Mantis Extractor: `<repo>\target\release\mantis-extractor.exe build --mrconso "$META\MRCONSO.RRF" --mrsty "$META\MRSTY.RRF" --output <dir>\umls-2026AB.mantis --lowercase --source-name umls`. Default settings, so with the prefix filter. No `--no-prefix-filter`.
  - QuickUMLS: `<env>\python.exe -m quickumls.install --lowercase "$META" <dir>`, in `mantis-compare`, with the installer's other defaults (record its database backend). This is the install every QuickUMLS comparison in the repo used.
- **Give executables by absolute path:** the release CLI itself, not `cargo run`, and the environment's own `python.exe`, not `conda run`. `measure_command.py` reads the peaks of the process it starts and doesn't count child processes, so a launcher would be measured instead of the builder.
- **A new, empty output folder for every build,** under `target/x6/` (git-ignored). QuickUMLS's installer asks before creating a missing folder, so create it first. Never build into a folder that holds an earlier build: old data files would add to the size.
- **Size on disk** is the sum of the sizes of every file in the build's output folder, in MiB, as `quickumls_timing.py` and M10a measured it (`st_size`, not Windows' allocated size). For Mantis Extractor, list the files by role (pointer, data file) in the notes.
- **The page cache.** Before the first build, read `MRCONSO.RRF` and `MRSTY.RRF` once, untimed, so that every build reads them from a warm cache. Record the file sizes.
- **Disk.** All output on one drive; record which drive, its type and its free space at the start. Three builds per engine need about 25 GB (4.6 GB per QuickUMLS install, 3.5 GB per Mantis Extractor index). Keep every build until all are measured. Afterwards keep the last of each (question 3) and delete the rest.
- **Time limits.** Write an alert to the log when a build passes 1.5 times its estimate. Stop a build at its limit and report it as incomplete, never extrapolated: 6 minutes for Mantis Extractor, 45 minutes for QuickUMLS. Stop only processes this task started.
- **Builder output** goes to log files under `target/x6/logs/`, never committed and never quoted, since it may hold vocabulary text. Only counts from it go into the result.
- **Aggregate numbers only** (D5, R12): times, memory, sizes and counts. Before staging the result file, run `tools/compare/check_no_umls.py --meta <META>` on it.

## Before the night (untimed)

1. **A clean, recorded build.** `git status` shows no changes under `crates/`, `python/`, `Cargo.toml`, `Cargo.lock`, `pyproject.toml` or `uv.lock`. `cargo build --release -p mantis-extractor-cli`, and record the executable's SHA-256 and `rustc --version`. If anything under those paths changes during the task, stop.
2. **The environment.** The `mantis-compare` environment from [tools/compare](../../tools/compare/README.md). Record Python, medspacy_quickumls (QuickUMLS) and pysimstring versions, and the backend package the installer uses. If X4's question 3 lets an older environment be reused, use the same one here and say so.
3. **Input counts,** from a short read-only script under `target/x6/` (quoted in the notes, not committed): the number of rows in MRCONSO, the number of English (`LAT = ENG`) rows, and the number of distinct CUIs among them. The English rows should be 10,906,659, the number QuickUMLS inserted in M10a. Record the SHA-256 of `MRCONSO.RRF` and `MRSTY.RRF`.
4. **Preflight, while the maintainer is still there.** Run each command once on a small input (the synthetic fixtures, or the first few thousand English rows written under `target/x6/preflight/`), so that missing files and permission prompts show up early. Then say that it's safe to leave.

## The builds

Order, one at a time:

1. **Reference probe:** `retrieval-eval profile-loop` on a Mantis Extractor UMLS index (50 abstracts, Jaccard 0.9, 30 s, pinned to logical CPU 2), as X4 plans. Record its time per abstract. It shows whether this night was slow, as M11's was. It needs an index built with the current code: run it after build M1 below, or use an index built the same day by X4 (question 2).
2. **Three pairs, alternating:** Q1, M1, Q2, M2, Q3, M3 (Q for QuickUMLS, M for Mantis Extractor). Alternating spreads any drift during the night over both engines, and each pair runs close together in time.
3. **Reference probe** again, at the end.

Two builds per engine is the minimum. If the night runs short, drop Q3 and M3 together.

- **Estimate: about 1.5 hours.** QuickUMLS took 17 minutes in M10a and 25 minutes in M11; Mantis Extractor 100–148 s. Three of each is about 60–85 minutes, plus the probes and the warm read.
- **Checks.** A failed check stops the night.
  - Every build exits with code 0.
  - Mantis Extractor: `mantis-extractor info` on each index reports `prefix_filter` on, 8,463,997 distinct terms and 3,549,700 concepts, as in M10a and M11, and the concepts equal the distinct CUIs from step 3. The three data files are byte-identical (compare SHA-256; R8.6).
  - QuickUMLS: each install reports the same number of rows inserted, equal to the English rows from step 3. The three installs have the same total size.
  - Sizes: Mantis Extractor about 3,486 MiB and QuickUMLS about 4,640 MiB, as in M11. A different size isn't a failure, but the notes explain it.

## The result file

`tools/retrieval-eval/results/umls-2026AB-build.md` (question 4), in this order:

1. **Setup:** commit (full hash) and tag, if any; the CLI's SHA-256; rustc; Python, medspacy_quickumls, pysimstring and the backend's version; UMLS 2026AB, English rows, with the SHA-256 of `MRCONSO.RRF` and `MRSTY.RRF`; the machine (CPU, RAM, Windows build, drive); the date; the Defender state.
2. **Commands,** as run, with the folders shortened to `$META`, `<repo>` and `<env>`.
3. **Counts:** input rows, English rows and distinct CUIs; Mantis Extractor's distinct terms and concepts; QuickUMLS's rows inserted. One line on what each count means: QuickUMLS's rows inserted aren't distinct terms.
4. **Every build:** engine, order, wall time (s), peak private (MiB), peak working set (MiB), size on disk (MiB).
5. **Summary:** for each engine, the median and range of each measure. Ratios: time (median and range over the three pairs), peak private memory, peak working set, size.
6. **The reference probes,** with M11's and X4's if known, to place the night.
7. **Earlier builds,** the table under "Where the README's claims come from", for comparison, with one line on why they differ.

Aggregate numbers only. The JSON lines from `measure_command.py` stay under `target/x6/`.

## The README

Don't edit the README. In the notes, compare both claims with the new result:
- "about 10x faster": does the median time ratio, and its range over the pairs, still round to about 10?
- "about three quarters of the size on disk": is the size ratio between 0.70 and 0.80?

If either doesn't hold, propose corrected wording in the notes, in the README's style, with a link to the new result file. If both hold, propose only adding that link to the sentence, which today links to nothing. Peak memory isn't in the README; if the maintainer might want it, give one sentence for it too.

## Out of scope

- Changing any library, CLI or tool code, the README, guides, `pyproject.toml`, the workspace `Cargo.toml` or CI.
- Builds without the prefix filter, Unicode normalization, other sources or other vocabularies (the [index lifecycle guide](../guides/index-lifecycle.md#choose-between-speed-and-size) keeps its numbers).
- Opening, memory after opening and matching speed: X4 and X5 cover those.
- Updating other results or notes that quote build numbers. List them in the notes for the maintainer: at least m11.md, umls-2026AB.md, M10a's and M11's notes, the index lifecycle guide, and the accuracy results.
- The paper, which lives in its own repository.

## Done when

- At least two builds per engine are measured, checked and written in the result file, with the record listed above.
- `check_no_umls.py` passes on the result file, and the commands in [AGENTS.md](../../AGENTS.md) pass (nothing under `crates/` or `python/` changed).
- The notes give the estimate and the actual time of each build, the reference probes, any deviation, the README comparison and proposed wording, the places that quote older build numbers, and the input-count script. They end with a draft commit message (plain description, no attribution).

## Questions for the maintainer

1. **Which version?** As in X4's question 1: the current code is 0.0.3 plus the rename, which no tag names, and M13 may change the index format before the release. Build time and size could change with M13. Run now at the current commit, or after M13 at a new tag?
2. **With X4 or separately?** X4's setup builds the same two indexes, untimed, and its night 1 needs them. Suggestion: run X6 on its own night before X4, at the same commit, and let X4 reuse X6's last Mantis Extractor index and QuickUMLS install. That saves X4 about 30 minutes and gives its probe an index from the same build. X6's reference probe then also serves as X4's baseline.
3. **What to keep.** Keep the last of each build under `target/x6/` for X4 (about 8 GB), or delete them all?
4. **File name.** `tools/retrieval-eval/results/umls-2026AB-build.md` sits beside M10a's results and keeps `build.md` (the synthetic M8 builds) as it is. Or would you rather have it under an X6 name?
5. **Three or two pairs?** Three pairs take about 25 minutes more than two and show the spread better. Two is the minimum you asked for.
