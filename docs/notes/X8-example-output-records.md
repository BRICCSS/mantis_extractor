# X8 notes: recorded output of the GeoNames worked examples

**Status:** done (2026-12-26) and approved by the maintainer the same day. Run at `main` `64987e4`, on the maintainer's i9-12900K machine. Committed in `3d1d92a`.

## Summary

- **Four result files** in [tools/geonames/results/examples/](../../tools/geonames/results/examples/), written by `examples.py --write`: [geonames.md](../../tools/geonames/results/examples/geonames.md) and `geonames.jsonl`, [several-sources.md](../../tools/geonames/results/examples/several-sources.md) and `several-sources.jsonl`. Each holds the provenance, the inputs, the text, and every printed line of four runs. The CLI and `example.py` agree on every pair.
- **New script,** [tools/geonames/examples.py](../../tools/geonames/examples.py), standard library only: `--write` runs the eight runs and writes the files; with no option it reruns them and compares. Its check reports no differences (below).
- **New tests:** [tools/geonames/tests/test_examples.py](../../tools/geonames/tests/test_examples.py) (12 tests, offline, on the synthetic fixture; one runs all eight runs on it when the CLI is built) and [tests/python/test_example_results.py](../../tests/python/test_example_results.py) (6 tests, CI, steps 6.1 to 6.6).
- **READMEs:** one sentence in the GeoNames example's section 5, and the hash and a link in the several-sources example's section 4. The several-sources README's output equals the rerun line for line, so its blocks are unchanged. The tool's [README](../../tools/geonames/README.md) has an `examples.py` section and says `results/examples/` is the exception to "aggregates only" (question 2).
- **No library, CLI or Python package code changed,** and no example file.

## The input check (step 1)

`tools/geonames/data/cities500.txt`: 41,898,511 bytes, SHA-256 `36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16`, and `cities500.zip` SHA-256 `455541efa7c0eeb829a28f44a4068288f1e4aa67786aaf1091ca798a1f4efd10`: both equal the task's values and `manifest.json` (downloaded 2026-12-22). Passed. The work folder `target/x8/` links (or copies) this file into each run's folder; nothing went into `docs/`.

## The sentences (step 2)

One line, written for this task, synthetic:

> Nice weather greeted us in Reykjavik. The next flight went to Philadelphia. A postcard came from Thiruvananthapuramm.

| Point | Span | On `cities500.txt` |
|---|---|---|
| 1. An exact match | "Reykjavik" | One place, the capital of Iceland (`geonames:3413829`). GeoNames spells it "Reykjavík"; the text matches the second term, the ASCII form, so the CLI line has `"preferred":false`. |
| 2. A name shared by several places | "Philadelphia" | Five places in one group: four in the United States, one in South Africa. |
| 3. A near match below 1.0 | "Thiruvananthapuramm" | Thiruvananthapuram (`geonames:1254163`) at 0.9 only, **similarity 0.9411764705882353**. |
| 4. A common word that is also a place name | "Nice" (in "Nice weather") | Two places: the city in France and a place in the United States. |

**How they were chosen:** on a scratch index of the real table in `target/x8/explore/`, through the Python API. Points 1, 2 and 4 came at the first try ("Springfield", with 25 places, was too many for point 2). The near match was the hard one, as the task warned. One changed, dropped or swapped letter inside a name (for example "Thiruvanathapuram", "Albuquerqe", "Massachusets") stayed below 0.9 for every name tried; only a doubled last letter on a long name stayed above it ("Thiruvananthapuramm" 0.941, "Kanchanaburii" 0.909). The first reads as a key pressed twice, and has the larger margin.

**What 0.9 adds besides the near match:** nothing. The runs at 1.0 print 8 lines and the runs at 0.9 print 9; the ninth is the near match. Every run's output fits a listing well under 25 lines (3 to 10 lines).

## The runs (step 3)

All eight, in [geonames.md](../../tools/geonames/results/examples/geonames.md#runs) and [several-sources.md](../../tools/geonames/results/examples/several-sources.md#runs):

| Run | Lines |
|---|---:|
| `geonames-1.0-cli`, `geonames-1.0-python` | 8 |
| `geonames-0.9-cli`, `geonames-0.9-python` | 9 |
| `several-sources-default-cli`, `several-sources-default-python` | 10 |
| `several-sources-source-order-cli`, `several-sources-source-order-python` | 3 |

- **Builds:** the release CLI from `cargo build --release -p mantis-extractor-cli` (`mantis-extractor 0.1.0 (index format 0)`), and the extension `uv sync` installed (0.1.0), Python 3.13.5. Hashes are in the files.
- **Library code against `v0.1.0`** (question 4): `git diff --name-only v0.1.0 HEAD -- crates python Cargo.toml pyproject.toml` lists only M12's sample files under `python/mantis_extractor/samples/` and the synthetic `gmdnTerms.txt` fixture. No matching code changed. Each result file records the list.
- **Uncommitted changes at write time:** `tools/geonames/` yes (this task's new script and tests), `docs/examples/` yes (the two README sentences), `crates/` and `python/` no.
- **The two interfaces agree** on every pair, checked by the script before it writes anything, and again by `test_the_two_interfaces_agree_in_the_saved_files`.

## The several-sources README against the rerun

Equal, line for line: both `json` blocks (default and `source_order`) and the `text` block. So the software's output for this sentence is unchanged since X7's run at `dd71e2f`, and the README's blocks stay as they were. Step 6.1 now checks every line, including the GeoNames ones the X7 test could only shape-check.

## The checks and how to run them

On the maintainer's machine, with the 2026-12-22 `cities500.txt`, the release CLI and `uv sync`:

```console
uv run python tools/geonames/examples.py --write   # rewrite the result files
uv run python tools/geonames/examples.py           # check them against a rerun
```

The final check, after the result files and READMEs were final (step 8):

```text
geonames: no differences (4 runs)
several-sources: no differences (4 runs)
```

Exit status 0, 13.2 s.

Offline: `uv run pytest tools/geonames` (63 passed, the 12 new ones included) and `uv run pytest` (182 passed, 1 skipped: the existing slow test in `test_parallel.py`). Every AGENTS.md command passes.

## Deviations

- **Example files are hashed as text with LF line endings,** not as raw bytes. This checkout has `core.autocrlf = true`, so the files have CRLF here and LF in CI; a raw-bytes hash written here would fail in CI. The LF text is what the repository holds, so the hash is the same on every checkout. The result files say so.
- **The GeoNames README got one sentence, in section 5 only.** The task said "where the README describes `match`'s output (sections 5 and 7)". The sentence names both the CLI and `example.py` output, so section 7 needed nothing more.
- **Step 6.2** checks that the GeoNames README has no `json` or `text` block (question 1); its pointer and inputs are checked by 6.6 and 6.4.
- **Each run gets its own work folder,** `target/x8/<run>/`, with both example folders as needed and `cities500.txt` hard-linked (copied where links aren't possible), so a changed copy never affects another run.

## Times

- **Write:** 14.4 s; **check:** 13.2 s. The task estimated under a minute for either.
- **Agent time:** not timed exactly; roughly within the task's 1.5 to 2.5 hours, most of it, as expected, on the near match and the tests.

## Questions

None blocking. For the maintainer:
- The task file's Status and the plan's X8 row were marked done afterwards, at the maintainer's request.
- For the paper: the Markdown files' fenced blocks are the listings. The CLI's JSON lines are 240 to 270 characters long; `example.py`'s are under 60 (see the paper repo's `results-plan.md`, "When X8 lands", item 7).

## Draft commit message

```text
Record the GeoNames worked examples' output (X8)

Add tools/geonames/examples.py, which runs the GeoNames and several-sources
worked examples through match --config and example.py at two settings each
on the 2026-12-22 cities500.txt, writes the output with its provenance to
tools/geonames/results/examples/ as Markdown and JSON lines, and checks the
saved files against a rerun.

Add offline tests for the script, and a CI test that keeps both example
READMEs, the result files and the committed example files equal. Point both
READMEs to the result files and document the script in the tool's README.
```
