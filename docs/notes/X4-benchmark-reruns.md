# X4 notes: rerun the benchmarks on one version and one machine

**This was a reduced first pass** (the maintainer's decision, 2026-12-21, in the task's [Reduced scope](../tasks/X4-benchmark-reruns.md#reduced-scope-for-the-first-pass)): only run 8 (GeoNames) was measured, on one night with [X6](X6-index-build-comparison.md) (one pair of builds) and [X5](X5-worker-memory.md) (peaks only). What was dropped, and what is cited instead:

| Run | Decision |
|---|---|
| 1. Threshold-speed | Dropped. `pilot.py` reads saved M7 and X1 runs, which were deleted with the old `target/` folder. |
| 2. Accuracy | Dropped for now; may come back later. |
| 3. Agreement at 0.9 | Cite [umls-2026AB-agreement-j0.9.md](../../tools/compare/results/umls-2026AB-agreement-j0.9.md). M11 reproduced it line for line with the prefix filter ([spacy-m11.md](../../tools/compare/results/spacy-m11.md#agreement-with-quickumls)). |
| 4. spaCy component timing | Cite [spacy-m11.md](../../tools/compare/results/spacy-m11.md). |
| 5. Parallel scaling | Cite the threads tables in [retrieval-eval/results/m11.md](../../tools/retrieval-eval/results/m11.md#threads) (0.9, with the filter, median of three). `parallel.md` and `python-threads.md` (0.7, before the filter) are superseded and not cited. |
| 6. QuickUMLS on synthetic vocabularies | Dropped. |
| 7. MIMIC-IV-Note | Cite [mimic/results/m11.md](../../tools/mimic/results/m11.md) and [summary.md](../../tools/mimic/results/summary.md). |
| 8. GeoNames | **Measured:** [tools/geonames/results/benchmark.md](../../tools/geonames/results/benchmark.md) and `benchmark.json`, over M9's files. |

The cited M11 files say they were measured with "uncommitted changes". Those changes are commit `13fc6ac`; since then the library has changed only by the rename (`0517a13`).

**Status:** done for this pass (2026-12-21).

## Summary

- **Run 8 passed its check.** Every index's concept count equals the independent count: cities15000 34,301, cities500 237,873, allCountries 13,485,520 and allCountries-PA 5,779,691. Every index has the prefix filter.
- **It took 6 minutes,** against an estimate of 20 to 30. No timing loop came near its 600 s limit.
- **The numbers replace M9's,** which were measured with 0.0.1 on an i7-13620H laptop, before the prefix filter, on GeoNames files downloaded 2026-12-11. This run is the first on the i9-12900K and the first with the filter, on files downloaded 2026-12-22 (UTC), so group counts differ a little, as expected.
- **Matching is much faster than in M9.** For example, cities500 at Jaccard 1.0 on the synthetic text: 1,628 documents/s against 289; on MedMentions, 1,837 against 258; allCountries at 0.8 on GeoVirus, 413 against 72. Both the machine and the filter changed, so this run doesn't separate the two.
- **Builds are a little slower and larger,** because of the filter: allCountries 212.7 s and a 1,958 MiB data file (M9: 198 s, 1,339 MiB); cities500 1.5 s and 40.5 MiB (M9: 1.4 s, 27.3 MiB).

## Setup

- **Commit:** `9ca1bb12176a1bf477941f6dfaed0fa3d0ee0fb9`, no tag: `dd71e2f` plus task-file edits only. The CLI (SHA-256 `c9d84f33…`) and the Python extension in `.venv` (`_core.pyd`, SHA-256 `7bb729f0…`) were built at `dd71e2f` by the setup session. Nothing under `crates/`, `python/`, the Cargo files, `pyproject.toml` or `uv.lock` differs between the two commits, so they weren't rebuilt. `bench.py` records `9ca1bb1` and "no code changes"; I added one line to `benchmark.md` saying where the builds came from.
- **Data,** from the setup session: GeoNames downloaded 2026-12-22 (UTC): `allCountries.txt` SHA-256 `d4b77ce6…`, `cities15000.txt` `34843260…`, `cities500.txt` `36b83a4e…` (full values in `benchmark.json`). GeoVirus at its pinned commit `6947d464`. MedMentions at the commit `fetch.py` pins, `14578232`. Synthetic text from `synthtext.py` with its defaults: manifest SHA-256 `046dc513…`.
- **Machine:** Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro build 26300, power plan unchanged. Python 3.13.5 in `.venv`, rustc 1.100.1.

## The night

All times local, 2026-12-21. One timed step at a time, each after a check that the whole machine's CPU load was 5% or less over one second (as `measure.py --wait-idle`). Every check passed within 12 s, at loads of 0.0–4.7%. Log: `target/overnight/log.md`; driver: `target/overnight/driver.py` (not committed).

| Step | Task | Estimate | Actual |
|---|---|---:|---:|
| Q1, QuickUMLS install | X6 | 25 min | 17.7 min |
| Reference probe 1 | all | 45 s | 30 s |
| M1, Mantis Extractor build | X6 | 148 s | 113 s |
| **Run 8, GeoNames** (20:27) | **X4** | **20–30 min** | **6.0 min (359 s)** |
| Prepare, 24 copies, scale runs | X5 | about 30 min | 36 min |
| Reference probe 2 | all | 45 s | 32 s |

The timed phase ran from 20:07 to 21:10.

## Reference probes

`retrieval-eval profile-loop` on `target/m10a/mantis/umls-2026AB.mantis` (built at `dd71e2f`, with the filter), 50 MedMentions abstracts, Jaccard 0.9, 30 s, pinned to logical CPU 2 (`--affinity 4`), QuickUMLS's 180 stopwords:

| Probe | When | ms per abstract |
|---|---|---:|
| 1 | 20:25, after X6's QuickUMLS install | 1.654 |
| 2 | 21:10, at the end | 1.653 |

(364 and 363 passes of 50 abstracts in 30.1 and 30.0 s; the tool prints 1.7.) M11's figure at 0.9 with the filter is 1.64 ms. The machine's speed didn't change during the night.

## Command

```console
.venv\Scripts\python.exe tools/geonames/bench.py --no-cargo
```

With every default otherwise: all four vocabularies, all three texts, thresholds 1.0 and 0.8, `--budget 600`.

## Deviations

1. **Reduced scope:** only run 8, as above.
2. **NLTK stopwords restored to the 179-word list.** The setup session's NLTK download had 198 English stopwords; every committed result used 179. After setup, `stopwords.zip` and `stopwords/english` in both conda environments were replaced with the versions from nltk_data commit `3a8fde4` (`target/setup/setup.md`, last section). I checked both environments before the night: 179 words, and 180 from `quickumls_stopwords()`. Run 8 doesn't use stopwords; the reference probes do, through `target/m10a/stopwords.json` (180 words, written from X6's install).
3. **The first reference probe ran after X6's QuickUMLS install,** not at the very start: it needs `stopwords.json`, which is written from a loaded QuickUMLS install, and there was none before.
4. **`bench.py` ran with `.venv`'s Python directly, with `--no-cargo`,** not `uv run python tools/geonames/bench.py`. Executables are given by absolute path, and this keeps the night from syncing or rebuilding anything: the CLI and extension stay the ones built at `dd71e2f`.
5. **One hand-written line in `benchmark.md`** ("Builds and run"), since `bench.py` can't know the builds came from an earlier commit. The rest is the tool's output.
6. **No wheel SHA-256 in `benchmark.md`:** `bench.py` uses the extension `uv sync` installed in `.venv`, not the wheel. Its `_core.pyd` hash is given instead.

## Places that quote the replaced GeoNames numbers

Not updated (out of scope), for the maintainer:

- [README.md](../../README.md), the GeoNames paragraph: "237,769-row `cities500`" (now 237,873) and "240–289 documents per second".
- [docs/examples/geonames/README.md](../examples/geonames/README.md), step 5: the build table (1.4 s, 54 s, 3.3 minutes; 27 MiB, 495 MiB, 1.3 GiB), "240–289 documents per second" and "3.46 seconds", all from the laptop and 0.0.1.
- [docs/notes/M9-geonames.md](M9-geonames.md): the Summary and Measurements sections.
- [docs/tasks/M9b-worked-example.md](../tasks/M9b-worked-example.md) quotes the same figures, as a task file.

## Checks run

- Run 8's own count check, as above. `check_no_umls.py` doesn't apply (nothing from UMLS), but I ran it on `benchmark.md` anyway: it passes.
- Every command in [AGENTS.md](../../AGENTS.md) passes: `cargo test` 147 passed and 7 ignored, `pytest` 144 passed and 1 skipped.

## Draft commit message

```
Rerun the GeoNames benchmark with the prefix filter (X4, first pass)

Run 8 only, on the i9-12900K at 9ca1bb1, replacing M9's results from 0.0.1 on a laptop.
Every index's concept count equals the independent count. cities500 at Jaccard 1.0 now
matches 1,628 synthetic documents per second (289 in M9); the filter makes builds a
little slower and larger. The other runs are dropped or cite M11's results.
```
