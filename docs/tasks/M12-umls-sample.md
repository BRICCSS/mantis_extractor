# M12: UMLS sample data, as a worked example and a bundled index

**Status:** Done (2026-12-22) and approved by the maintainer (2026-12-26): Part A in `f71ba11`, Part B in `0a91f5b`. Notes in [notes/M12-umls-sample.md](../notes/M12-umls-sample.md). Not released yet: moved out of the first release by the maintainer (2026-12-22), it ships in the release after M10. Task approved 2026-12-20. All [decisions](#decisions-already-made) are settled. Do Part A first: Part B uses its cleanup script.
**Assigned to:** whichever agent the maintainer chooses (local mode). Needs no UMLS license or installation. Each part is its own commit.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R1.2, R2.6, R2.10, R9.1, R9.4, R10.1, R12
- [decisions.md](../decisions.md): D5, D14
- [docs/examples/geonames/README.md](../examples/geonames/README.md), and the tests that run it: [example.rs](../../crates/cli/tests/example.rs) and [test_example.py](../../tests/python/test_example.py)
- [guides/migrating-from-medspacy-quickumls.md](../guides/migrating-from-medspacy-quickumls.md), which today says "There is no bundled sample index"
- [tools/release/release.py](../../tools/release/release.py) and [notes/release-setup.md](../notes/release-setup.md)

## Goal

Let someone try Mantis Extractor on real UMLS data before they have a UMLS license, using the small sample NLM publishes on its [training page](https://www.nlm.nih.gov/research/umls/new_users/online_learning/Meta_006.html).

- **A.** A worked example: from NLM's sample files to a built index and a match, from the command line and Python.
- **B.** A small pre-built index inside the Python package, so a match works straight after `pip install`, in plain Python and in spaCy.

medspaCy already ships a QuickUMLS index built from this sample. Its next release is expected to use Mantis Extractor instead (U1), so it needs an equivalent.

## What the sample is (checked 2026-12-20)

Files: `https://www.nlm.nih.gov/research/umls/new_users/online_learning/data-files/MRCONSO.RRF` and `MRSTY.RRF` in the same folder.

- **It is tiny.** `MRCONSO.RRF` has 99 data rows for **5 concepts**, all chemicals or enzymes: C0000005, C0000039, C0000052, C0000074 and C0000084. 54 rows are English. `MRSTY.RRF` covers 49 concepts, including those 5.
- **It shows that the software works, and no more.** Ordinary clinical text matches almost nothing: there is no "heart attack" in it. The docs must say so.
- **It doesn't build as downloaded.** Both files start with a header line, which real RRF files don't have, and `MRCONSO.RRF` isn't UTF-8 (R9.5). `build` stops with "invalid or unreadable MRCONSO row at line 1". Converting the encoding alone isn't enough. The English rows are plain ASCII, so keeping only those and dropping both headers is enough.
- **Once cleaned, it builds and matches.** "Decreased dipalmitoyllecithin content found in lung specimens", medspaCy's own test sentence, finds C0000039 at similarity 1.0.

The 54 English rows give all 5 concepts and 41 distinct lowercased terms. Their index was 33 KB, measured with an older build that has no prefix filter; with the filter it will be somewhat larger.

The sample may be committed and shipped in the package (D5, decided 2026-12-20): NLM already distributes it publicly.

## Decisions already made

Maintainer, 2026-12-20:

1. **Ship both the pre-built index and its source rows.** The index makes the spaCy component work at once. The two cleaned RRF files are a few KB, make the index reproducible, and let users practice `build`.
2. **Users reach it through two small functions.** `mantis_extractor.samples.umls_index() -> Path` returns the bundled index's path, and `umls_rrf() -> tuple[Path, Path]` returns the source files' paths. Neither reads a source format, so this stays within R9.4. Nothing loads the sample by default: a forgotten index setting must stay an error, not a silent 5-concept vocabulary.
3. **The index is committed, and regenerated only when the index format changes.** ~~Regenerated at every release~~: changed 2026-12-22 (maintainer), after M13. An index now opens in any library version that reads its index format (R2.10, M13), so a version bump alone doesn't make the committed index unopenable. A script regenerates it, and a release step runs it when the index format changes. A test fails when the committed index differs from a fresh build in anything but its header, which records the library version that built it. Building it inside `release.yml` instead would leave editable installs and the sdist without it.

## What to build

### Part A: worked example

In `docs/examples/umls-sample/`:

1. **`prepare_sample.py`**, standard library only. It takes the two downloaded files and an output folder, drops the header lines, keeps the English rows, and writes clean UTF-8 `MRCONSO.RRF` and `MRSTY.RRF`. `MRSTY` keeps only concepts that remain in `MRCONSO`. It makes no network calls, and stops with a clear message if a file isn't the expected sample. Errors name the file and line, never the row's text (R12.2).
2. **`example.py`**: build an index with `build_index`, open it and print matches.
3. **`README.md`**, in this order:
   - what the sample is, and that it is only good for trying the software;
   - downloading the two files in a browser;
   - why they need cleaning, and running the script;
   - `build --mrconso ... --mrsty ... --lowercase`, `info` and `match`, then the same in Python and in a spaCy pipeline;
   - moving to the full UMLS: the license, where to download it, and the same `build` command with your own files. Real RRF files need no cleaning. Link to the build times already published instead of repeating them.

Use the built-in RRF support. This needs no mapping file, so it doesn't conflict with R9.8's rule on example mappings. No library changes: the reader must not learn to skip this sample's header or accept other encodings (R9.4, R9.7).

Link to the example from the README's "Using your own vocabulary" section and from the migration guide.

### Part B: bundled sample

1. **`python/mantis_extractor/samples/`**:
   - `__init__.py`, with the typed functions from decision 2, exported as a submodule only;
   - `MRCONSO.RRF` and `MRSTY.RRF`, the output of `prepare_sample.py`;
   - `umls_sample.mantis` (the pointer) and `umls_sample.mantisdata` (the data), lowercased, default settings, source name `umls_sample`;
   - `README.md`: that NLM is the source, with the link, the download date, and what was removed.
2. **`tools/release/sample_index.py`**: rebuilds the index from the committed RRF files, with a `--check` mode that changes nothing and fails if the committed files differ in anything but the header (decision 3). Compare the pointer file whole if two regenerations give the same bytes. If it holds anything that changes between runs, compare only what matters and say so in the notes. `build` puts a timestamp in the data file's name, so build in a temporary folder, copy the `.mantisdata` to its fixed name, then write the pointer with `validate_index(data, pointer=...)`. This was tried on 2026-12-20: the pointer names the fixed file, and two builds gave identical data files.
3. **`.gitattributes`** (the repo has none): mark the sample's `.mantis`, `.mantisdata` and `.RRF` files `-text`, so Windows checkouts don't change their bytes.
4. **Release checks.** `release.py check` rejects any wheel file it doesn't know. Require the sample's exact files in wheels, require them in the sdist, and update its tests. Don't allow a general pattern such as `*.mantisdata`, which could let a full UMLS index through.
5. **Release steps.** In `release-setup.md`, add a step after the version bump and `uv sync`: "if this release changes the index format (`INDEX_FORMAT_VERSION`), run `tools/release/sample_index.py` and commit the result".
6. **Docs.** Make the README's spaCy example use the bundled index, with one line saying that it holds 5 concepts and how to build a real one. Replace "There is no bundled sample index" in the migration guide. In the Part A example, mention the bundled copy as the shortcut.

## Tests

- **Part A:** run `prepare_sample.py` and `example.py` on a synthetic input in the sample's layout: a header line, Latin-1 bytes in a non-English row, CRLF line ends and made-up concept IDs. Also test a wrong file, and that the README quotes the files in full, as the GeoNames test does.
- **Part A, by hand:** follow the README once with NLM's real files, and record the result in the notes.
- **Part B:**
  - the committed index opens and equals a fresh build in everything but the header, which holds the library version (decision 3). Also check that the header's index format equals `INDEX_FORMAT_VERSION`, so a format change without a regenerated sample fails. Write it as a Python test: `ci.yml` runs on Linux only, but `release.yml`'s wheel jobs run the Python tests on all four platforms, including on this task's pull request, which touches `tools/release/`. So it also tests R2.6. If the bytes differ between platforms, stop and write it up;
  - the sentence above finds C0000039 through `Matcher.open` and through the spaCy component;
  - the sample holds exactly the 5 concepts;
  - the component still raises its usual error when no source is configured.
- Build a wheel and the sdist into a scratch folder, run `release.py check` on them, then install the wheel in a fresh venv and match with the bundled index.
- The nine AGENTS.md commands.

## Allowed dependencies

None new.

## Out of scope

- Any change to `crates/`, the RRF reader or the index format, including R2.10's version rule.
- Downloading the sample from library, CLI or example code (R12.1).
- A default vocabulary anywhere.
- Samples in other languages. medspaCy ships some; add them later if its switch needs them.
- Other bundled vocabularies, such as RxNorm Current Prescribable Content (D5), a drug vocabulary of real size. That would be its own milestone.
- The change inside medspaCy.
- CI workflow changes, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` and `AGENTS.md`.

## Done when

- **A:** a reader can go from NLM's download page to a match by following the README, and tests cover the script and the example.
- **B:** in a fresh environment, the wheel gives a match with no other files. A stale sample index fails the tests (a body that differs from a fresh build, or an old index format), and release-setup has the regeneration step for format changes.
- All nine commands pass.

## Notes file

Write `docs/notes/M12-umls-sample.md`: summary, the sample's contents and file checksums, what was shipped, index size with the prefix filter, checks, and questions. Then stop.

## Decisions

- 2026-12-20 (maintainer): redistributing the sample is settled. NLM already distributes it publicly (D5).
- 2026-12-20 (maintainer): all recommendations approved, as written under [Decisions already made](#decisions-already-made).
- 2026-12-22 (maintainer), after M13 and the 0.1.0 release: decision 3 changed. The sample index is regenerated only when the index format changes, not at every release, and the staleness test ignores the header.
