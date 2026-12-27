# X8: Recorded output of the GeoNames worked examples

**Status:** Done (2026-12-26) and approved by the maintainer the same day. Committed in `3d1d92a`. Notes in [notes/X8-example-output-records.md](../notes/X8-example-output-records.md). All four questions were answered by the maintainer (see [Questions for the maintainer](#questions-for-the-maintainer)). Proposed 2026-12-22. Not part of the release plan. Requested for the paper.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's i9-12900K machine, which holds the GeoNames download X4 run 8, X4b and X7 used).
**Notes:** write [notes/X8-example-output-records.md](../notes/X8-example-output-records.md) when done.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [decisions.md](../decisions.md): D5 (what may be committed), D7, D14
- [docs/examples/geonames/](../examples/geonames/README.md): `README.md`, `geonames.toml`, `extractor.toml`, `example.py`
- [docs/examples/several-sources/](../examples/several-sources/README.md): `README.md`, `extractor.toml`, `local_terms.csv`, `local_terms.toml`, `example.py`
- [tests/python/test_example.py](../../tests/python/test_example.py) and [tests/python/test_several_sources_example.py](../../tests/python/test_several_sources_example.py)
- [notes/X7-several-sources-example.md](../notes/X7-several-sources-example.md): the GeoNames download record and how the README's output was made
- [tools/geonames/README.md](../../tools/geonames/README.md), `tools/geonames/data/manifest.json` and `tools/geonames/results/`

## Goal

Commit result files that record what both GeoNames worked examples print on the real `cities500.txt`. A paper can then show the mapping or config, the input text and the output exactly as the software produces them, and cite a file in the repository for it.

What exists today:
- **The GeoNames example's output isn't saved anywhere.** Its README describes the output but doesn't show it.
- **The several-sources example's README shows output from one real run** (X7, at `dd71e2f`). Its test can check only the local-list lines exactly. The GeoNames lines are checked only for the shape `geonames:<digits>`, because CI has no real GeoNames data.
- **GeoNames changes every day,** so output pasted into a document can drift from what a reader gets, and nothing checks it against the software.

This task records the output once, from a pinned download, and adds two checks: one in CI that keeps the READMEs equal to the recorded files, and one on the maintainer's machine that keeps the recorded files equal to what the software prints.

## Settled for this task

These follow from the request and the repository's conventions. Say in the notes if something found during the work argues against one, and stop before going against it.

- **Input data:** `tools/geonames/data/cities500.txt`, downloaded 2026-12-22, 41,898,511 bytes, SHA-256 `36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16` (the file of X4 run 8, X4b and X7, from `cities500.zip` with SHA-256 `455541efa7c0eeb829a28f44a4068288f1e4aa67786aaf1091ca798a1f4efd10`). No other GeoNames table, and no new download.
- **Where:** `tools/geonames/results/examples/`. A paper repository that mirrors `tools/<tool>/results/` can copy the folder as it is. Both examples go there, the several-sources one included, because its output depends on the same GeoNames file.
- **One generator, one checker:** a script, `tools/geonames/examples.py`, both writes the result files and checks them. Nothing in the result files is pasted by hand, apart from the short explanation in each Markdown file (step 6).
- **The example files stay unchanged.** The runs at a second setting use copies with one line changed, made by the script in a work folder, and each result file shows that change as a diff. This keeps every listing a real run of a real file without adding options to the examples:
  - GeoNames at 0.9: `extractor.toml` with `threshold = 1.0` changed to `threshold = 0.9`; `example.py` with `threshold=1.0` changed to `threshold=0.9`. 0.9 is the library's default (D12 item 6).
  - several-sources with `cross_source = "source_order"`: `extractor.toml` with the line added at the top, as the README's section 7 does; `example.py` with `cross_source="source_order"` passed to `Extractor`, as section 7 says to do in Python.
- **Work folder:** `target/x8/` (git-ignored), with both example folders copied side by side and `cities500.txt` copied into the GeoNames one, as X7 did under `target/x7/real/`. No data file or index goes into `docs/`.
- **Output only.** No timing, memory or throughput in these files.

## Step 1: check the input first

1. Compute the SHA-256 of `tools/geonames/data/cities500.txt` and compare it with the value above and with `manifest.json`.
2. **If the file is gone or its hash differs, stop.** Write what you found in the notes and wait for the maintainer's decision. Don't download a new file, and don't use another copy without the maintainer's say (a copy under `target/x7/real/` may exist; record its hash in the notes if it does, and use nothing).

## Step 2: write the GeoNames example's sentences

Write three to five short sentences for this task. They must be synthetic: no clinical text, nothing from MedMentions, MIMIC, GeoVirus or any other corpus, and nothing copied from text under a restrictive license. Together they show:

1. **An exact match:** a place name that matches one place.
2. **A name shared by several places:** one span whose group holds several entries. Pick a name with a handful of places in `cities500.txt` (about three to six), not hundreds.
3. **A near match below 1.0:** a misspelled or variant place name that matches at 0.9 and not at 1.0. Jaccard on character trigrams needs a fairly long name for one changed character to stay at 0.9 or above; try candidates until one works, and keep the CLI's `similarity` for the notes.
4. **A common word that is also a place name,** matched because the text contains it, to show that no place names are disambiguated (as in the README's "What a match means"). Avoid "Center", which the several-sources example already shows.

Rules for the sentences:
- **All sentences go in one document,** on one line, so the CLI and `example.py` match the same text: `texts/places.txt` for `match --config`, and the same text as the one argument of `python example.py "..."`.
- **Keep each output short:** every run's output becomes a code listing of about 15 to 25 lines in the paper. Each run should print at most about 20 matches. If 0.9 adds matches besides the intended near match, choose sentences where it adds few, and say in the notes what they are.
- **Find them on the real table:** trying candidate sentences means running the example in `target/x8/`. Record only the final sentences in the result files; in the notes, say briefly how they were chosen (no list of every attempt is needed).

## Step 3: the runs

Eight runs, each from the example's own folder in `target/x8/`:

| Run | Example | Interface | Setting |
|---|---|---|---|
| `geonames-1.0-cli` | GeoNames | `mantis-extractor match --config extractor.toml --input texts` | `extractor.toml` as committed (threshold 1.0) |
| `geonames-0.9-cli` | GeoNames | the same | threshold 0.9 (one-line change) |
| `geonames-1.0-python` | GeoNames | `python example.py "<the sentences>"` | `example.py` as committed (threshold 1.0) |
| `geonames-0.9-python` | GeoNames | the same | threshold 0.9 (one-line change) |
| `several-sources-default-cli` | several-sources | `mantis-extractor match --config extractor.toml --input texts` | `extractor.toml` as committed |
| `several-sources-source-order-cli` | several-sources | the same | `cross_source = "source_order"` added |
| `several-sources-default-python` | several-sources | `python example.py` | `example.py` as committed (its default sentence) |
| `several-sources-source-order-python` | several-sources | the same | `cross_source="source_order"` passed to `Extractor` |

- **The several-sources sentence** is the README's: "The Lyon River Lights Festival opens tonight at the Copper Lane Training Center in Lyon." The CLI reads it from `texts/events.txt`, as the README says; `example.py` uses its default.
- **Record every output line in full,** exactly as printed: the CLI's JSON lines and the lines `example.py` prints. Run Python with `PYTHONIOENCODING=utf-8`, and compare and store output as a list of lines, so Windows line endings don't matter.
- **The CLI** is the release build at the commit the task runs at (`cargo build --release -p mantis-extractor-cli`); the extension is the one `uv sync` installs. `--cli` and `--python` options on the script may point elsewhere. Matching doesn't depend on the build profile, but the record names the build.
- **Check both interfaces against each other:** for each pair of runs at the same setting, the `example.py` lines must equal the CLI lines turned into the same format (`qualified_id text categories` for GeoNames, `source qualified_id text categories` for several-sources), in the same order. If they don't, stop and write it in the notes: that is a bug, not a result.

## Step 4: the result files

In `tools/geonames/results/examples/`:

- **`geonames.md`** and **`several-sources.md`,** one per example, each with:
  - a header: the date, the commit and whether `crates/`, `python/`, `docs/examples/` or `tools/geonames/` had uncommitted changes; the CLI's path, `--version` and SHA-256; the extension's path, version and SHA-256; the Python version; the `cities500.txt` download date, size and SHA-256 (and the zip's); the machine (CPU, RAM, OS); the command that wrote the file;
  - the inputs: for GeoNames, `geonames.toml`, `extractor.toml` and the sentences; for several-sources, `extractor.toml` and the sentence (the local list and its mapping are quoted in the example's README; give their SHA-256 here);
  - for each run: the exact command, the one-line diff of the changed file where there is one, and the output in a fenced block (`json` for the CLI, `text` for `example.py`);
  - a short explanation per example, a few sentences, saying which lines show which point (step 2's four points; for several-sources, the README's points);
  - a note that a newer GeoNames download can give other IDs and other places, so a reader's output can differ;
  - the attribution line, word for word: "Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0."
- **`geonames.jsonl`** and **`several-sources.jsonl`,** the same content in machine-readable form, one JSON object per line:
  - the first line is a `"record": "run_info"` object with every header field above, the inputs and the attribution;
  - then one `"record": "run"` object per run, with `run` (the name in the table above), `interface` (`cli` or `example.py`), `command` (a list of strings), `change` (the diff, or null), and `output` (the list of printed lines, as strings, exactly as printed).

## Step 5: the script

`tools/geonames/examples.py`, standard library only, run in the project's uv environment like `bench.py`:

```console
uv run python tools/geonames/examples.py --write   # run the examples and write tools/geonames/results/examples/
uv run python tools/geonames/examples.py           # run them again and compare with the saved files
```

- **Both modes** check the `cities500.txt` hash first (step 1) and stop with a message if it is missing or differs. Options: `--data` for another `cities500.txt` (the hash must still match), `--cli` and `--python`.
- **The check** reruns all eight runs and compares, exactly, each run's command, change and output, the sentences, and the hashes of the example files the runs used. It ignores the provenance fields that are expected to change (date, commit, binary hashes, machine). On any difference it prints a unified diff per run and exits with status 1.
- **The check also fails when an example file changed** since the files were written (for example a new threshold in `extractor.toml`), so the saved files can't silently describe an old config. The message says to run `--write` and review the diff.
- **Offline tests** in `tools/geonames/tests/test_examples.py`, on the synthetic fixture `crates/core/tests/fixtures/synthetic/geonames.txt` copied in as `cities500.txt`: the copies with one line changed (and a failure if the line to change isn't found), the JSONL and Markdown writers, the comparison (equal, a changed line, a changed example file), the cross-interface check, and the hash check refusing a wrong file. Tests pass the fixture's hash to the functions they call; the command line takes no hash option.
- **Document it** in `tools/geonames/README.md`: a section for `examples.py`, how to run the check, how long it takes, and that it needs the 2026-12-22 `cities500.txt`. That README says nothing from GeoNames is written to the results; add that `results/examples/` is the exception, holding the examples' output with GeoNames IDs, names and categories under CC BY 4.0 (question 2).

## Step 6: the checks in CI

New test file `tests/python/test_example_results.py`, offline (it runs in CI, which has no GeoNames data), with a comment for each test saying which step of this task it checks:

1. **The several-sources README equals the saved files:** its two `json` blocks equal the output of `several-sources-default-cli` and `several-sources-source-order-cli`, and its `text` block equals `several-sources-default-python`, line for line.
2. **The GeoNames README:** it has no output block today. What this test checks there depends on question 1. In both cases, step 6.4 applies to it.
3. **Each Markdown file equals its JSONL file:** every fenced output block equals the matching run's `output`, and the commands, changes, sentences and attribution agree.
4. **The saved inputs equal the example files:** the configs, mapping and sentences quoted in the result files equal the committed example files, and each recorded change applied to the committed file gives one line of difference. The README sentence test for several-sources already exists; don't duplicate it.
5. **The two interfaces agree in the saved files:** each `example.py` run's lines equal its CLI run's lines in the same format (step 3), so the saved files can't hold two different results.
6. **Both READMEs point to the result files** and name the download (2026-12-22 and the SHA-256, or its first 12 characters).

The existing tests, `test_example.py`, `test_several_sources_example.py`, `crates/cli/tests/example.rs` and `tools/geonames/tests/`, stay as they are and keep passing.

## Step 7: the READMEs

Only these changes:
- **`docs/examples/geonames/README.md`:** one or two sentences, where the README describes `match`'s output (sections 5 and 7), pointing to `tools/geonames/results/examples/geonames.md` and naming the `cities500.txt` download (2026-12-22, SHA-256). Plus whatever question 1 decides.
- **`docs/examples/several-sources/README.md`:** next to "The output on `cities500.txt` (downloaded on 2026-12-22)", point to `tools/geonames/results/examples/several-sources.md` and give the SHA-256.
- **If the several-sources README's output differs from the rerun,** replace its blocks with the saved output and say in the notes exactly what changed. The input file is the same, so any difference means the software's output changed since `dd71e2f`. If the notes can't name the change that caused it, stop before updating the README and ask the maintainer.

## Step 8: at the end

1. Run `uv run python tools/geonames/examples.py` (the check) once more after the result files and READMEs are final, and record its output (it should report no differences) and how long it took.
2. Run `uv run pytest tools/geonames` and the nine AGENTS.md commands. All must pass.

Expected time: about 1.5–2.5 hours of agent work, most of it choosing the sentences and writing the script and tests. Each run builds the GeoNames vocabulary from `cities500.txt` (about 1.5 s on this machine), so a full write or check should take under a minute. Record the actual times against these estimates in the notes.

## Out of scope

- Library, CLI and Python package code.
- The example files themselves: `geonames.toml`, `extractor.toml`, `example.py`, `keep_population.py`, `local_terms.csv`, `local_terms.toml`. The second settings use copies (Settled).
- README changes beyond step 7.
- `bench.py`, `benchmark.md` and `benchmark.json`, and every other tool.
- Timing, memory and throughput.
- Any GeoNames table other than `cities500.txt`, and any new download.
- Disambiguation of place names (decided for M9: raw matches).
- `plan.md`, `requirements.md`, `decisions.md` and the project README.
- The `.gitignore` question from X7's notes.

## Done when

- Step 1's hash check passed and is recorded in the notes.
- The four result files are in `tools/geonames/results/examples/`, written by `examples.py --write`, with the provenance and attribution of step 4, and each run's output fits a listing of about 15 to 25 lines.
- `examples.py`'s check reports no differences, run at the end (step 8).
- `tests/python/test_example_results.py` and `tools/geonames/tests/test_examples.py` pass, the existing example tests pass unchanged, and every AGENTS.md command passes.
- Both READMEs point to the result files and name the download, and nothing else in them changed (apart from what step 7 and question 1 allow).
- The notes give the sentences and how they were chosen, the near match's similarity, what 0.9 adds besides it, any difference from the several-sources README and its cause, the check's output, the actual times against the estimates, any deviation, and a draft commit message (plain description, no attribution).

## Notes file

`docs/notes/X8-example-output-records.md`, with: a summary; the input check; the sentences and what each shows; the runs, with links to the result files; the several-sources comparison with the README; the checks and how to run them; deviations; times; questions; the draft commit message.

## Questions for the maintainer

1. **An output block in the GeoNames README?** Today it shows no output, and the request says to change the READMEs only to point to the saved files. Proposed: no block; step 6.2 then checks only the pointer and the inputs (6.4, 6.6). The alternative is a short block, for example `example.py`'s output at 1.0 for the new sentences, checked exactly against the saved file like the several-sources blocks. It would show a reader what to expect, at the cost of a longer README.
   **Answered 2026-12-26: as proposed.** No output block in the GeoNames README; it gets only the pointer to the result file and the download (step 7), and step 6.2 checks only the pointer and the inputs (6.4, 6.6).
2. **GeoNames names and IDs in `tools/geonames/results/`.** The tool's README says nothing from GeoNames goes into its results, which hold aggregates only. These files hold place names, IDs and categories, as the several-sources README already does. GeoNames is CC BY 4.0, so this is allowed with the attribution line. Proposed: allow it in `results/examples/` and say so in the tool's README (step 5). Agreed?
   **Answered 2026-12-26: agreed.** GeoNames place names, IDs and categories may go in `results/examples/`, with the CC BY 4.0 attribution line in each file; say so in the tool's README (step 5).
3. **The machine-readable shape.** Proposed: one JSONL file per example, with each run's printed lines as strings (step 4), so a comparison is exact and the CLI lines can still be parsed as JSON. The alternative is one raw file per run (`<run>.jsonl` for the CLI, `<run>.txt` for `example.py`), byte for byte the program's output, which a paper can include as a listing without extracting it. Which does the paper prefer?
   **Answered 2026-12-26: as proposed.** One JSONL file per example, with each run's printed lines as strings. The paper takes its listings from the fenced output blocks in the Markdown files, which the CI test checks against the JSONL.
4. **Which commit.** This task file is added on `feature/m13-index-version`. M13 may change the index format, which shouldn't change any match but changes the CLI and extension that the files record. Proposed: run the task at whatever commit it is assigned at, build both fresh, and record them. Should it wait until M13 is merged, so the recorded build is the one that ships?
   **Answered 2026-12-26: run now, at current `main`.** M13 is merged (PR #2, index format 0) and 0.1.0 is released. Since `v0.1.0`, `crates/` and `python/` changed only by M12's sample files and a synthetic GMDN test fixture, with no matching code changed. Build the CLI and extension fresh, and record that the library code equals `v0.1.0` apart from those added files (check with `git diff --stat v0.1.0 HEAD -- crates python Cargo.toml pyproject.toml`), as X10 and X11 did.
