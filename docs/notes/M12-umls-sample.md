# M12 notes: UMLS sample data

Task: [docs/tasks/M12-umls-sample.md](../tasks/M12-umls-sample.md). This file covers **Part A** (the worked example). Part B (the bundled sample) will add its own sections.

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
- The README's console blocks run in order, with the CLI that `cargo test` builds; skipped if it isn't built, like the several-sources test. CI runs `cargo test` before `pytest` in the same job, so it runs there. The README's output blocks come from NLM's files, which Part A doesn't commit. The test therefore checks:
  - that the synthetic run gives the same JSON keys and index settings;
  - that the README's `format_version` equals `INDEX_FORMAT_VERSION`;
  - that its text lines have the expected shape.
- The README quotes each script in full.

## Checks

All nine AGENTS.md commands pass on Windows 11: `cargo fmt --all --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --workspace --exclude mantis-extractor-python`, `uv sync`, `uv run ruff format --check`, `uv run ruff check`, `uv run pyright`, `uv run pytest` (156 passed, 1 skipped: the existing slow test in `test_parallel.py`) and `uv run python -m mypy.stubtest mantis_extractor._core`.

## Questions

1. **`spacy_example.py` is a fourth file.** The task lists `prepare_sample.py`, `example.py` and the README, and asks the README to show the spaCy pipeline too. I made the spaCy step a script rather than a README-only snippet, so the tests run it and the README quotes it in full, as for the other two. Is that all right, or should it be an inline snippet?
2. **The README's header JSON shows `library_version` 0.1.0 and a Windows-style `data_file` path.** The test checks the format version and settings, but not the library version, so the README will show an older version after a release until someone reruns it. Keep it as real output, or shorten the block to the keys that matter?
3. **The README's outputs can't be checked against NLM's files in Part A**, since they aren't committed yet. After Part B commits the cleaned files, the README-commands test could run on them instead of the synthetic files and compare outputs exactly. Should Part B do that?
