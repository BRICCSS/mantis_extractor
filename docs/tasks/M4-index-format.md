# M4: Index file format and build command

**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R2.4, R2.6, R2.9, R2.10, R2.11, R8.4, R8.6, R12
- [decisions.md](../decisions.md): D4 in full, plus D1, D9 and D13
- [notes/M4a-index-format-evidence.md](../notes/M4a-index-format-evidence.md): the custom-mmap candidate, robustness and swap findings
- [notes/M8a-core-cpmerge.md](../notes/M8a-core-cpmerge.md)
- [notes/M5-design-proposal.md](../notes/M5-design-proposal.md) §3 and the `Vocabulary` sketch. Read only; M5 is not part of this task.
- The prototype in `tools/index-eval/src/formats/custom.rs`, `formats/header.rs`, `model.rs` and `robust.rs`
- The core's `matcher.rs`, `store.rs` and `retrieve.rs`

## Goal

Save an index to a file and match from it. Users build an index once from UMLS RRF files, then open it in any number of processes. Matching results from an opened index are **identical** to results from the in-memory path today. Matching behavior does not change.

D4 settles the format: our own layout, memory-mapped with `memmap2`, with a `crc32fast` checksum. This task implements D4. It doesn't reopen it.

## Design constraints

**One layout, one reader.**
- The in-memory path (`Matcher::new(store)`, `Matcher.from_rrf`) builds the same byte layout in memory. It reads that layout through the same code as a mapped file.
- This keeps one retriever and one set of tests, so `Matcher` doesn't need to become generic (that stays M8, D13).
- Port the M8a CPMerge retriever to read this layout. Keep the `CandidateRetriever` trait and the test-only `OracleIndex`.

**Layout.** Start from M4a's custom-mmap candidate:
- a header, then a section table, then sections;
- sections are little-endian integer arrays and UTF-8 blobs, each aligned to 8 bytes;
- every value is read with `from_le_bytes` behind a bounds check.

You may add, drop or reorder sections. Document the final layout in a module doc comment and in the notes.

**Integer widths (D4).**
- **`u32`:** term IDs (postings and size boundaries) and category IDs.
- **Concept IDs** are packed with the preferred flag into one `u32` per term-to-concept link (`concept << 1 | preferred`).
- **`u64`:** every offset into an array or blob, and every section position and length.
- **Limits:** at most 4,294,967,295 distinct normalized terms and 2,147,483,648 distinct concepts per index.
- **Checked conversions only.** Use checked conversions everywhere. The prototype's `as u32` casts wrap silently past the limit and must not be copied. Exceeding a limit is a build error that names the limit. It is never a panic.

**Header.** It records:
- magic bytes;
- the library version that built the index (R2.10);
- the build settings (`BuildOptions`, R8.4);
- an optional source name;
- term and concept counts;
- body length;
- a CRC-32 of the body.

Build timestamps don't belong in the header or body. **Builds are deterministic:** the same input and settings give a byte-identical body.

**Versions.**
- Opening an index built by a different library version is an error that names both versions and says to rebuild.
- This strict rule stands until R2.10's compatibility rule is decided.

**Validation (D4 policy 1).**
- **Cheap checks on every open:** magic, version, body length against file size, and a section table inside the file.
- **Full check:** CRC plus a structural check, as in M4a's validating open. It runs:
  - after a build, before the swap;
  - when the caller asks;
  - when opening an index that has no record of a check.
- **The record lives in the pointer file** (below). A pointer whose record matches the data file's size and CRC opens in trust mode. Its reads are still bounds-checked.
- **Copied or downloaded data files:** provide a way to validate one once and get trusted opens afterwards. One option is a `validate` step that writes a pointer file. Choose a way and explain it in the notes.

**Hostile files (D4 policy 2).** No open or read may panic or read out of bounds, whatever the file contains. Wrong results from a crafted file that passes the checksum are accepted.

**Build and swap (D4 policy 3, R2.11).**
- **Paths:** the path a user gives (for example `umls.mantis`) is a small **pointer file**. Each build writes a new **data file** beside it, with a unique build ID in its name. You choose the extension and naming, and document them.
- **Sequence:**
  1. Write the data file.
  2. Flush it to disk.
  3. Fully validate it.
  4. Write a new pointer to a temporary name.
  5. Replace the pointer with `std::fs::rename`.
- **Never** write over an existing data file or pointer in place.
- **Cleanup:** after a successful swap, delete older data files of the same pointer, except the new file and the one it replaced. A failed delete is not a build error.
- **Swap errors:** if the rename fails, map the OS error to a clear message. The message names the file and the likely cause: "another program may have it open, or you may not have permission". Cover at least `PermissionDenied` and Windows errors 5, 32 and 1224. Never show a raw OS error alone.
- **Reload:** `Matcher::reload(&self)` re-reads the pointer and opens a new data file if the pointer names one. It swaps the new index in behind an `Arc` and returns whether anything changed. In-flight matches finish on the old index. Use only `std` for this; no new dependencies.

**Python build helper (D4 policy 4).** Python builds and swaps through the Rust code, never through `os.replace`.

**`unsafe`.**
- The core has `#![forbid(unsafe_code)]`. Change it to `#![deny(unsafe_code)]`, with one `#[allow(unsafe_code)]` on the single function that maps a file.
- Give that function a `// SAFETY:` comment. It should say that index files are never modified in place (R2.9, R2.11), and that a file changed in place by another program is undefined behavior. Repeat that warning in the public rustdoc.
- No other `unsafe`.

**Errors and privacy (R12).**
- Add an index error type whose messages may contain file paths and numbers, but never vocabulary terms or input text.
- Opening, validating and building never panic on any file.

**Determinism (R8.6).** No hash-map iteration order may reach the file layout or the results.

**Term-ID order.** If the layout reorders term IDs (M4a ordered them by trigram count, then text), check that no tie rule in matching depends on term-ID order. Say what you found in the notes.

## Steps

**Core:**
- the layout writer and reader;
- build to a file with the swap;
- `Matcher::open(path, validate)`, or an equivalent option type;
- `Matcher::reload`;
- a `validate` function;
- a function that reads the header for `info`.

**CLI:**
- `build --mrconso --mrsty --output PATH` with `--language`, `--lowercase`, `--normalize-unicode` and `--source-name`;
- `match --index PATH`, which conflicts with the RRF and build-setting arguments;
- `validate PATH`;
- `info PATH`, which prints the header as JSON: version, settings, source name, counts and file size, with no terms.

The existing `match --mrconso --mrsty` path keeps working.

**Python:**
- `Matcher.open(path, *, validate=False)`;
- `Matcher.reload() -> bool`;
- a module-level `build_index(mrconso, mrsty, output, *, language="ENG", lowercase=False, normalize_unicode=False, source_name=None)`;
- `validate_index(path)`.

All of these release the GIL (R2.7). File and swap errors raise `OSError`; invalid, damaged or wrong-version indexes raise `ValueError`. Update `_core.pyi` and `__init__.py`, and keep stubtest passing.

## Tests

- **Round trip.**
  - Build from the synthetic RRF fixtures and from generated vocabularies.
  - For many texts, compare match groups from the in-memory path and from a reopened file: all four measures, several thresholds, `best_match` on and off, `ignore_syntax` on and off.
  - Groups must be equal, offsets included.
  - Every existing M1, M2, M3 and M8a test passes unchanged, including the randomized retriever equivalence test against `OracleIndex`.
- **Determinism.** Two builds of the same input give byte-identical bodies.
- **Golden checksum.** A test builds the synthetic fixture and compares the body's CRC with a committed constant, so any layout change is deliberate. Keep the library version out of the body so a version bump doesn't break this test.
- **Limits.** Unit-test the checked conversions and the concept packing at their boundaries (`u32::MAX`, `2^31`) without building huge indexes.
- **Damaged and hostile files.** Port M4a's cases:
  - an empty file;
  - truncated files;
  - header flips;
  - a wrong version;
  - seeded body flips;
  - crafted offsets and orderings with a recomputed CRC.

  A validating open returns an error for every damaged case. No case panics in either mode. Run the cases in-process: each one must return, not crash.
- **Swap.**
  - With one matcher holding the first build open, build again: the old matcher keeps serving the old results until `reload`, then serves the new ones.
  - Old data files are cleaned up as described.
  - The swap-error mapping is unit-tested with constructed `io::Error` values.
- **Several processes (R2.4).** A Python test opens an index while a child process opens and matches against the same index.
- **Python.** Tests for `build_index`, `open`, `reload`, `validate_index`, the error types, and GIL release during matching from an opened index.

## Measurements

No new dependencies. Use an `#[ignore]`d test or a core `examples/` program, in a release build. At about 100,000 and 1,000,000 synthetic terms, report:
- build time and file size;
- open time, validated and trusted;
- query p50 and p99 for the in-memory path before and after this change, and for an opened file.

If the M3.5 tool works on your machine, rerun its matching step on the same 500 documents. Report the time; its outputs must not change.

## Allowed dependencies

- Core: `memmap2` 0.9 and `crc32fast` 1.5.
- Core dev-dependency: `tempfile` 3.

Nothing else. Add them in `crates/core/Cargo.toml`, not the workspace manifest.

## Out of scope

- Several sources in one extractor and any source-name rules (M5). Store the optional source name only.
- A Faerie-style retriever and making `Matcher` generic (M8).
- Multithreaded builds, compression and signed indexes.
- A compatibility rule across library versions beyond the strict rule above.
- Cold-cache benchmarks.
- Any change to matching behavior, scoring, tokenization or the existing Python and CLI arguments.
- Changes to `tools/`, CI, `pyproject.toml`, the workspace `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- Any git commit, push or branch.

## Done when

- All nine commands in AGENTS.md pass from the repo root (run `uv sync` after Rust changes).
- The round-trip, damaged-file and swap tests pass.
- An index built by the CLI can be opened from Python and gives the same matches as the CLI.

## Notes file

Write `docs/notes/M4-index-format.md` with these sections:
- **Summary**
- **Layout**: the sections and the header
- **Pointer file and swap**
- **Validation and trust**: including how a copied data file gets validated once
- **Limits**
- **Term-ID order**
- **Tests**: what was compared, how many cases
- **Measurements**: tables
- **Deviations**: check `git diff` against this file
- **Questions**
- **Suggested next steps**

Then stop.
