# M12 notes: UMLS sample data

Task: [docs/tasks/M12-umls-sample.md](../tasks/M12-umls-sample.md). Part A (the worked example) was committed as `f71ba11`. Part B (the bundled sample) is described under [Part B](#part-b-the-bundled-sample).

## Summary

Part A adds a worked example in [docs/examples/umls-sample/](../examples/umls-sample/README.md). It goes from NLM's training sample to a built index and a match, from the command line, from Python and in a spaCy pipeline, then explains how to move to the full UMLS. A standard-library script cleans the two downloaded files, since they don't build as downloaded. Nothing changed in `crates/`, the RRF reader or the index format. The README's "Using your own vocabulary" section and the migration guide's "Rebuild a UMLS index" section link to the example.

## The sample's contents

Downloaded on 2026-12-22 from `https://www.nlm.nih.gov/research/umls/new_users/online_learning/data-files/` (the server reports `Last-Modified: Fri, 26 Jul 2019`, content type `binary/octet-stream`, so a browser click downloads the file).

| File | Bytes | SHA-256 |
|---|---:|---|
| `MRCONSO.RRF`, as downloaded | 11,725 | `ecd99448fb41d79afe7b82c89f462c3d7a6bc2311e9ab0eef11787d68612fee4` |
| `MRSTY.RRF`, as downloaded | 6,568 | `ab8184a6d2835851d68364537cfdab7e1bd8c2cae8bbc903375c2e64d37991f0` |
| `MRCONSO.RRF`, cleaned by `prepare_sample.py` | 6,343 | `fc52b5649b8d720ebb4ae8a942d9791c44aa17f78dbf7da0bb8f55f2e35f7b4c` |
| `MRSTY.RRF`, cleaned by `prepare_sample.py` | 653 | `5cae60b40d726ad078115d253158c82617caffe3674ce33eace7801b04fd0283` |

What I found, with two corrections to the task file:

- **`MRCONSO.RRF` has 100 data rows, not 99.** Its last row has no line end, so `wc -l` counts 100 lines including the header. Each row has 18 columns (19 fields when split on `|`). The header names only 17 columns: it leaves out CVF.
- 54 rows are English (ENG). The other 46 are in 10 languages: RUS 8, GER 7, FRE 6, SPA 6, POR 5, JPN 4, CZE 3, FIN 3, ITA 2, SWE 2.
- All rows belong to the 5 concepts C0000005, C0000039, C0000052, C0000074 and C0000084. The English rows have 41 distinct lowercased terms, from MSH (34 rows), SNOMEDCT (7), LNC (4), SNMI (4), MTH (2), SNM (2) and NDFRT (1).
- **The non-UTF-8 bytes aren't all Latin-1.** Four non-English rows have them: two German rows have `0xE4` (ä in Latin-1), and the two Czech rows have `0xCC 0xCD 0xCD` and `0xC1`, which look like a Central European code page. Converting from Latin-1 would garble those rows, which is another reason to keep only the English rows. The English rows are plain ASCII.
- Both files use CRLF line ends. `MRSTY.RRF` ends with a line end; `MRCONSO.RRF` doesn't.
- `MRSTY.RRF` has 100 rows for 49 concepts. Cleaning keeps the 10 rows of the 5 concepts: semantic types T116, T119, T121, T123, T126 and T130.

## What Part A adds

| File | What it is |
|---|---|
| `docs/examples/umls-sample/prepare_sample.py` | Checks each file's header line, drops it, keeps English MRCONSO rows and the MRSTY rows of their concepts, writes UTF-8 with LF line ends. Standard library only. |
| `docs/examples/umls-sample/example.py` | `build_index` (lowercased, source name `umls_sample`), then `Matcher.open` and a match. |
| `docs/examples/umls-sample/spacy_example.py` | The same sentence through the spaCy component, with the index `example.py` built. See question 1. |
| `docs/examples/umls-sample/README.md` | The walkthrough, in the order the task gives. It quotes all three scripts in full. |
| `tests/python/test_umls_sample_example.py` | The tests below. |

How `prepare_sample.py` decides that a file isn't the sample:

- line 1 must be the sample's header line, compared column name by column name with spaces stripped, so real RRF files, already-cleaned files and the two files swapped all stop at line 1;
- every row must have the sample's field count (19 or 7);
- every kept row must be UTF-8;
- MRCONSO must have at least one English row.

Messages name the file and line, and the field count where that's the problem, never the row's text (R12.2). Both inputs are read and checked before the output folder is created, so a failed run writes nothing. The script also refuses to overwrite a downloaded file, if the output folder is the download folder. It reads line by line, so a large real MRCONSO stops after its first line.

**Index size, with the prefix filter (the default):** 48,544 bytes for the data file, plus a 111-byte pointer. The task's 33 KB was measured without the filter. Header: format 0, library 0.1.0, ENG, lowercased, 41 terms, 5 concepts.

## Following the README by hand with NLM's real files

On 2026-12-22, Windows 11, release CLI built from this tree, the repo's `.venv` Python. I copied the three scripts to an empty folder, put NLM's two downloads in `nlm/`, wrote the README's sentence to `texts/lung.txt`, and ran every command in the README's console blocks as written. All exited 0, and each output equals the README's block, except the data file's name in the header JSON, which changes with each build:

- `prepare_sample.py`: "54 English rows for 5 concepts", "10 rows".
- `build` and `info`: the header above.
- `match`: one line, C0000039, "dipalmitoyllecithin", similarity 1.0, categories T119 and T121.
- `example.py`: the same match. With "No branching enzyme or gamma-carboxyglutamic acid was found.", C0000084 and C0000052, both at 1.0.
- `spacy_example.py`: C0000039, 1.0.

Before cleaning, `build` on the downloaded files stops with "invalid or unreadable MRCONSO row at line 1", as the task says. "Patient had a heart attack." matches nothing.

## Tests

`tests/python/test_umls_sample_example.py`, on synthetic files built in the test in the sample's layout (header lines, CRLF line ends, Latin-1 bytes in a German and a French row, a last row with no line end, concept IDs C9000001–C9000004 and made-up terms). They are built in the test rather than committed, so git line-end conversion can't change them.

- `prepare_sample.py` writes exactly the English rows, in order, with LF line ends, and only the MRSTY rows of concepts that remain: a concept with only a French name, and one missing from MRCONSO, are dropped.
- `example.py` and `spacy_example.py` print the expected matches.
- Six wrong inputs: files swapped, no header (an already-cleaned file), a wrong field count in MRCONSO and in MRSTY, an English row that isn't UTF-8, no English rows. Each exits 1 with a message that names the file and line, never contains the row's text, and leaves no output folder.
- The README's console blocks run in order, with the CLI that `cargo test` builds; skipped if it isn't built, like the several-sources test. CI runs `cargo test` before `pytest` in the same job, so it runs there. In Part A it ran on the synthetic files and checked only the shape of the README's output blocks. Part B changed that (question 3): see [the README test on the bundled rows](#the-readme-test-on-the-bundled-rows).
- The README quotes each script in full.

## Checks

All nine AGENTS.md commands pass on Windows 11: `cargo fmt --all --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --workspace --exclude mantis-extractor-python`, `uv sync`, `uv run ruff format --check`, `uv run ruff check`, `uv run pyright`, `uv run pytest` (156 passed, 1 skipped: the existing slow test in `test_parallel.py`) and `uv run python -m mypy.stubtest mantis_extractor._core`.

## Questions

1. ~~**`spacy_example.py` is a fourth file.**~~ Settled 2026-12-22 (maintainer): keep it.
2. ~~**The README's header JSON shows `library_version` 0.1.0 and a Windows-style `data_file` path.**~~ Settled 2026-12-22 (maintainer): keep the block as real output, and keep `library_version` out of the README test, so a release doesn't fail it.
3. ~~**The README's outputs can't be checked against NLM's files in Part A.**~~ Settled 2026-12-22 (maintainer): the test now compares them exactly against the bundled files. See [the README test on the bundled rows](#the-readme-test-on-the-bundled-rows).

## Part B: the bundled sample

### Summary

The Python package now ships NLM's sample and an index built from it. `mantis_extractor.samples.umls_index()` returns the index's pointer file and `umls_rrf()` the two RRF files. The README's spaCy example uses the bundled index, and the migration guide no longer says there is none. `tools/release/sample_index.py` rebuilds the index and, with `--check`, finds a stale one. `release.py check` requires the sample's exact files in every wheel and the sdist. Nothing changed in `crates/`, CI workflows or `pyproject.toml`: maturin already puts every file in `python/mantis_extractor/` into the wheel and the sdist.

### What was shipped

In `python/mantis_extractor/samples/`:

- `__init__.py`: `umls_index()` and `umls_rrf()`, typed. `mantis_extractor/__init__.py` doesn't import it, and a test checks that importing the package leaves it unloaded.
- `README.md`: the source, the link, the download date (2026-12-22) and what was removed.
- The sample's data:

| File | Bytes | SHA-256 |
|---|---:|---|
| `MRCONSO.RRF` | 6,343 | `fc52b5649b8d720ebb4ae8a942d9791c44aa17f78dbf7da0bb8f55f2e35f7b4c` |
| `MRSTY.RRF` | 653 | `5cae60b40d726ad078115d253158c82617caffe3674ce33eace7801b04fd0283` |
| `umls_sample.mantis` | 87 | `9b042789e1e459807f44b75c1e3b6979b2de11c15adfe907e391855a9369520e` |
| `umls_sample.mantisdata` | 48,544 | `5fb0929fd987319d4934dee04873f78d37cce138b9ec78a60d6553d4dcfe3c92` |

The RRF files are `prepare_sample.py`'s output on NLM's downloads, the same bytes as in Part A. The index is lowercased, with the default settings (language ENG, no Unicode folding, prefix filter on) and source name `umls_sample`. It has index format 0, library version 0.1.0, 41 terms, 5 concepts and body CRC `e5ca82d4`, the same body as the CLI build in Part A. The pointer reads:

```text
mantis-extractor index pointer 1
data umls_sample.mantisdata
size 48544
crc32 e5ca82d4
```

Other files:

- `.gitattributes` (new) marks the sample's `*.RRF`, `*.mantis` and `*.mantisdata` files `-text`. This machine has `core.autocrlf=true`, so without it a checkout would give the RRF files and the pointer CRLF line ends.
- `tools/release/sample_index.py`: rebuild, or `--check`; `--samples FOLDER` points it at another copy, such as an installed package's. It imports `mantis_extractor`, so it runs with `uv run python`, unlike the standard-library `release.py`.
- `tools/release/release.py`: `SAMPLE_FILES` lists the 6 files by exact path. They are required in wheels (and so allowed there) and required in the sdist under `python/`. No pattern was added: another `.mantisdata`, `.mantis` or `.RRF` file in a wheel is still rejected.
- `docs/notes/release-setup.md`: new step 2, after the version bump and `uv sync`: when `INDEX_FORMAT_VERSION` changes, run `sample_index.py` and commit the result. The later steps are renumbered.
- `README.md`: the spaCy example opens `samples.umls_index()` and prints `dipalmitoyllecithin C0000039 1.0`. One sentence says it holds 5 concepts and how to build a real index.
- `docs/guides/migrating-from-medspacy-quickumls.md`: "There is no bundled sample index" became a sentence about the bundled index, its 5 concepts and that a source without an index is still an error. The "Rebuild a UMLS index" link from Part A now also names the two functions.
- `docs/examples/umls-sample/README.md`: a "Shortcut" paragraph on the bundled copy.

### How the staleness check works

`build_index` names the data file after the build time, so the script builds in a temporary folder, copies the `.mantisdata` to `umls_sample.mantisdata` and writes the pointer with `validate_index(data, pointer=...)`. Two regenerations gave identical bytes for both files, as the task found on 2026-12-20.

The pointer holds nothing that changes between runs, but it does hold the data file's size, and the size includes the header. A library version string of another length (0.1.0 to 0.1.10) can change the header's padding, and with it the size. So `--check` doesn't compare the pointer with a fresh build's. It compares it whole with the pointer that `validate_index` writes for the **committed** data file, in a temporary copy. A pointer that doesn't name the fixed data file, or whose size or CRC doesn't match it, fails.

For the data file, `--check` compares the committed file with a fresh build:

- The index format (byte 44) must equal `INDEX_FORMAT_VERSION`, reported on its own so the message says what to do.
- Everything else must be equal except the library version string and the three fields that follow from it: the header length (bytes 8–12), the version string's length (12–16) and the header CRC (28–32). That leaves bytes 16–28 and 32–64 of the fixed header (the language and source name lengths, the flags, the body length and CRC, the format and the two counts), the language code, the source name, and the whole body.
- The committed file must validate.

It reads the header with format 0's layout (`crates/core/src/index/layout.rs`). A new format that moves those fields would need the script updated, and its own test would fail until then.

### Tests

`tests/python/test_umls_sample.py` (14 tests). Each reaches the sample through `mantis_extractor.samples`, so in `release.yml`'s wheel jobs it tests that wheel's installed copy on its own platform. That is how R2.6 is covered: each platform's fresh build must equal the committed index, which was built on Windows.

- The functions return the six files, and the folder holds nothing else.
- `sample_index.py --check` passes on the installed sample, and its byte 44 equals `INDEX_FORMAT_VERSION`.
- A copy with another library version in the header (same length, header CRC resealed) still passes.
- Stale copies fail with the right message:
  - an RRF row removed, so the body differs from a fresh build;
  - the index format set to `INDEX_FORMAT_VERSION + 1` with the header CRC resealed. It stands in for an old format, which can't be made while the format is 0;
  - a pointer with CRLF line ends, as a checkout without `.gitattributes` would give.
- Exactly 5 concepts and 41 terms in the header, and the same 5 CUIs in both RRF files.
- The sentence finds only C0000039 at 1.0 through `Matcher.open` (validated) and through `Matcher.from_rrf(*umls_rrf(), lowercase=True)`, and through the spaCy component in ents mode. The source name is `umls_sample`.
- The component still raises its usual errors with no `sources`, and with a source that has no `index`.
- Importing `mantis_extractor` doesn't import `mantis_extractor.samples`.
- The README's spaCy example runs as written and prints its output block.

`tools/release/tests/test_release.py` (14 tests, 2 new):

- the fake wheel and sdist hold the sample;
- each sample file missing from a wheel, or from the sdist, fails;
- these extra wheel files fail: `samples/umls.mantisdata`, a timestamped `.mantisdata`, `samples/MRREL.RRF` and `mantis_extractor/MRCONSO.RRF`.

### The README test on the bundled rows

Settled with the maintainer on 2026-12-22 (question 3). `test_readme_commands_print_what_the_readme_shows` in `tests/python/test_umls_sample_example.py` replaces Part A's shape-only test.

It rebuilds NLM's two downloads from the bundled RRF files: the header lines put back, CRLF line ends, and no line end after the last MRCONSO row, as in NLM's file. It leaves out NLM's non-English rows and the other 44 concepts' semantic types, which aren't committed. `prepare_sample.py` drops them anyway, and its printed counts don't include them. The README's sentence goes in `texts/lung.txt`. Then every console command runs as written, and:

- `prepare_sample.py` prints exactly the README's block, and writes exactly the bundled files;
- `build` and `info` print the README's header JSON, except `data_file` (each build's name) and `library_version`, left out by the maintainer's decision (question 2);
- `match`, both `example.py` runs and `spacy_example.py` print exactly the README's blocks.

The synthetic files still test the scripts' own behavior (the cleaning, the error messages and the example scripts' output). Changing one offset in the README's `match` block makes the test fail; I tried it and restored the file.

### Checks

- A wheel (`mantis_extractor-0.1.0-cp311-abi3-win_amd64.whl`) and the sdist were built with `maturin build --release --locked` and `maturin sdist` into a scratch folder. `release.py check DIR --version 0.1.0 --wheels 1` passed. Before the `release.py` change it rejected the wheel's 5 new non-Python files.
- The wheel was installed in a fresh Python 3.11 venv. `Matcher.open(samples.umls_index(), validate=True)` matched C0000039, reading from that venv's `site-packages`. With pytest and spaCy added, `python -I -m pytest tests/python/test_umls_sample.py`, as the wheel jobs run it, passed all 14.
- The nine AGENTS.md commands pass: Rust tests 158 passed; pytest 170 passed, 1 skipped (the existing slow test). `uv run pytest tools/release/tests` passes 14. `sample_index.py --check` reports the committed index up to date.
- Not checked here: Linux and macOS. Their wheel jobs run on this task's pull request, since it touches `tools/release/`. If any platform's build differs from the committed bytes, `test_the_committed_index_equals_a_fresh_build` fails there. The task says to stop and write it up in that case.

### Questions

4. **`sample_index.py` decodes format 0's header itself.** No Python API exposes the header (there is no `info` in Python), so the script reads it at fixed offsets, from the table in `layout.rs`. Fine as it is, or would you rather it ran `mantis-extractor info` (needing the CLI) or got a small Python `info` function in a later task?
5. ~~**Question 2 above is still open.**~~ Settled with question 2. One note remains: the README test does compare `file_size`, which would change, and fail the test, if a version string of another length changed the header's padding (for example 0.1.9 to 0.1.10). Rerunning the README's `build` command and pasting its output fixes it.
