# M13: Rebuild indexes only when necessary

**Status:** Done (2026-12-22), reviewed and approved by the maintainer; merged in PR #2. Notes in [notes/M13-index-version.md](../notes/M13-index-version.md). Required before the release (M10). All [decisions](#decisions) are settled. They come from the [design proposal](../notes/M13-design-proposal.md), which the maintainer accepted with one change: indexes stay at format 0 until the release.
**Assigned to:** whichever agent the maintainer chooses (local mode). Needs no UMLS license or data. One commit.
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [notes/M13-design-proposal.md](../notes/M13-design-proposal.md), above all sections 4–6 and 10. Where this task and the proposal disagree, this task wins.
- [requirements.md](../requirements.md): R2.6, R2.9, R2.10, R8.6, R12.2
- [decisions.md](../decisions.md): D4, D5
- [notes/M4-index-format.md](../notes/M4-index-format.md): the header layout, and question 4 on version strictness
- [layout.rs](../../crates/core/src/index/layout.rs), [storage.rs](../../crates/core/src/index/storage.rs), [index/mod.rs](../../crates/core/src/index/mod.rs) (`IndexError`, `IndexInfo`), [normalize.rs](../../crates/core/src/normalize.rs)
- [crates/core/tests/index_file.rs](../../crates/core/tests/index_file.rs): the golden checksums

## Goal

Let the library's version go up without making users rebuild their indexes. A rebuild is needed only when a change to the library really requires one, and the error then says so clearly.

The index gets an **index format version**: a whole number (0, 1, 2, …), separate from the library's `X.Y.Z` version. The library version stays in the header as information only.

## Today

- The header records the library version that built the file (offset 64). `Index::open` requires it to equal `VERSION` exactly (`layout.rs`), so every release makes every index unopenable, patch releases included.
- The header has no format version. Bytes 44–48 are reserved and must be zero (`decode_header`).
- The body doesn't depend on the library version. `GOLDEN_BODY_CRC` and `GOLDEN_FILTERED_CRC` pin it.

## Decisions already made

1. **A whole-number format version** at bytes 44–48 of the header, today's reserved field (`u32`, little-endian). The magic (bytes 0–8) and this field keep their place in every future format. Nothing else is frozen.
2. **Format 0 is today's layout,** which every current index already has. M13 writes 0 and reads 0. `INDEX_FORMAT_VERSION = 0` and `OLDEST_READABLE_FORMAT = 0`. Apart from the library version string, a file built by M13 is byte for byte what the code builds today.
   - The maintainer's existing indexes (GeoNames and UMLS, built with library 0.0.3) must open with no rebuild.
   - Moving to format 1 is a release step in M10, not part of this task.
3. **Read order on open:** magic, then the format field, then the decoder for that format, which checks the header CRC. The file must be at least 48 bytes to have a format.
4. **No library-version check.** The library version string stays in the header, written by the build, and is never compared.
5. **Readable range:** a library opens formats `OLDEST_READABLE_FORMAT..=INDEX_FORMAT_VERSION`, and nothing else.
6. **When the format goes up:** when an index built before a change would fail to open, or would open and give different results. Proposal section 5 lists the cases:
   - Layout, field meanings, term normalization, gram generation and the Unicode data behind them: bump.
   - Matching, scoring, input tokenization, interfaces and speed: no bump.
   - **Any change to the golden body bytes is a bump.** This task makes no such change.
7. **Names:**
   - Rust: `INDEX_FORMAT_VERSION` and `OLDEST_READABLE_FORMAT`, both `u32`, exported from the core crate root next to `VERSION`.
   - Python: `INDEX_FORMAT_VERSION`.
   - `IndexInfo.version` becomes `IndexInfo.library_version`, and `IndexInfo.format_version: u32` is added.
   - Prose and messages say "index format N" in full, never "version N" alone.
8. **Unicode drift for crates.io users:** document it, nothing more (proposal section 7, option a).

## What to build

1. **Header** (`layout.rs`):
   - Write `INDEX_FORMAT_VERSION` at byte 44, and read it first, as in decision 3. `decode_header` no longer requires byte 44 to be zero.
   - `Index::open`, `info` and validation all reject a format outside the readable range before decoding anything else.
   - Remove the `version != VERSION` checks in `layout.rs` and `storage.rs`. `write_index` still records `VERSION`.
   - Update the header table and the paragraph under it in the module docs.
2. **Errors** (`index/mod.rs`, `storage.rs`):
   - Replace `Problem::Version` and `IndexError::Version` with `Problem::Format(u32)` and `IndexError::Format { path, found: u32, readable: RangeInclusive<u32>, built_by: Option<String> }`.
   - Messages:
     - **Older:** `index format {found} in {path} is no longer read by mantis-extractor {VERSION}, which reads index format {range}; rebuild the index with this version`
     - **Newer:** `index format {found} in {path} is newer than mantis-extractor {VERSION} reads (index format {range}); upgrade mantis-extractor, or rebuild the index with this version`
     - `{range}` is one number when the range holds one format, otherwise `A to B`.
   - `built_by` is filled only when the format's layout is known, which today means only for format 0. It goes through `printable_version`, so a crafted header can't put arbitrary text into a message.
   - Python keeps raising `ValueError` for these errors. Update the docstring in `crates/python/src/lib.rs` that says "wrong-version".
3. **Info:**
   - `IndexInfo` gets `library_version` (renamed from `version`) and `format_version`.
   - The CLI `info` and `validate` JSON get the same two keys, and `version` goes away.
4. **Version output:**
   - `mantis-extractor --version` and the CLI's own version line print `mantis-extractor {VERSION} (index format {INDEX_FORMAT_VERSION})`.
   - Python gets a module constant `INDEX_FORMAT_VERSION: int` next to `version()`. Add it to `__all__`, the `_core.pyi` stub and the Python package's public names, so stubtest passes.
5. **Documentation:**
   - **README:** replace "with the same Mantis Extractor version" (line 179) with the format rule. Add a short table of library versions and the index formats they read and write, with one row: "0.0.3 and later before the release: format 0 (pre-release)".
   - **[guides/index-lifecycle.md](../guides/index-lifecycle.md):** the open checks (around line 42) and "the current reader requires the library version… to match" (line 46) describe the format check instead. Add a short "When do I need to rebuild?" paragraph.
   - **[guides/migrating-from-medspacy-quickumls.md](../guides/migrating-from-medspacy-quickumls.md):** line 84, "as long as both machines use the same Mantis Extractor version", becomes "as long as both libraries read the index's format".
   - **Crate docs** (the core's `lib.rs` or `index` module): one paragraph saying that normalization uses the Rust toolchain's Unicode tables and the locked versions of `deunicode` and `unicode-normalization`. An index shared between programs should be opened by a build of the same release, or rebuilt.
   - **[architecture.md](../architecture.md):** a short "Changing the index format" checklist for developers:
     - what needs a bump (decision 6);
     - what to update: the constants, a new golden row, the fixture for the new format, the README table, and the release notes.
6. **M10 checklist:** add these release steps to [tasks/M10-release.md](M10-release.md), under its step 5, before the version is set:
   - set `INDEX_FORMAT_VERSION` and `OLDEST_READABLE_FORMAT` to 1;
   - add a golden row and the `index-format-1` fixture for format 1;
   - rebuild the bundled sample index (M12) and update the README table.

   After the release, format-0 files give the "older" message, with this wording: `{path} was built by a pre-release version of mantis-extractor ({built_by}); rebuild the index with this version`. Add a code comment where the messages are built, pointing to this step. Don't implement the special wording now, because format 0 is readable until then.

## Tests

Every behavior gets a test. Fixtures use made-up concept IDs in `C9000001`–`C9999999` (D5).

1. **Golden table per format** (`crates/core/tests/index_file.rs`):
   - Replace `GOLDEN_BODY_CRC` and `GOLDEN_FILTERED_CRC` with a table of rows `(format, body CRC, filtered CRC)`, with one row for format 0 holding today's two values unchanged.
   - The test checks the row for `INDEX_FORMAT_VERSION`. On a mismatch, its message says the body changed and that the format must go up (decision 6).
   - Add a golden check of the fixed header bytes (offsets 0–64, with the header CRC and the version-string length left out), so a header layout change also fails.
   - If the golden vocabulary doesn't already exercise them, add terms with combining marks, a non-Latin script, a repeated trigram and a case pair. Do this only in a new golden vocabulary with its own row, never by changing the existing values.
2. **Normalization fingerprint** (`normalize.rs` tests):
   - For each of the four `lowercase` × `normalize_unicode` combinations, hash `BuildOptions::index_term` of every Unicode scalar value, with a separator after each output. Use FNV-1a, 64-bit, written inline, not a dependency.
   - Compare against values pinned for format 0.
   - On a mismatch, report how many code points changed and the first ten as `U+XXXX` numbers, never as text.
   - The proposal measured it at about 0.5 s per combination in a debug build.
3. **The committed format-0 fixture:**
   - `crates/core/tests/fixtures/index-format-0/`: a pointer and data file built once from a small synthetic vocabulary, with the prefix filter on, plus a short README saying how it was made and that it is never regenerated.
   - A test opens it through the pointer and checks a few matches and the `info` fields (`format_version == 0`, `library_version`).
   - It must be a few kilobytes.
4. **Formats outside the range:** headers with format 1 and with `u32::MAX` give the "newer" error. Construct them by patching byte 44 and the header CRC of a fresh build. The "older" path can't happen while the range starts at 0, so unit-test the message formatting directly.
5. **The library version is not compared:** a file whose recorded library version is `0.0.1` or `9.9.9` (patched header) opens and matches. This replaces the test at `layout_tests.rs:508`.
6. **Short files:** a file with the magic but fewer than 48 bytes is reported as damaged, not as a format error.
7. **Updates:**
   - `crates/cli/tests/index.rs:86` and `crates/core/tests/index_file.rs:409` check `library_version` and `format_version`.
   - `crates/cli/tests/cli.rs:19` checks the new `--version` line.
   - A Python test checks `INDEX_FORMAT_VERSION == 0`, and that a wrong-format file raises `ValueError`.

## Allowed dependencies

None new.

## Out of scope

- Moving to format 1, and the special format-0 message after the release. Both are M10 release steps (item 6 above).
- Reading more than one format, and any conversion or migration of indexes (R2.9).
- A runtime fingerprint check, or pinning exact dependency versions (proposal section 7, options b and c).
- Changes to the pointer file.
- Any change to the body layout, normalization or gram generation. If one seems needed, stop and ask.
- M12's changes. M12 adapts its own release step and stale-index test to this rule.
- Editing `docs/requirements.md` or `docs/decisions.md`. R2.10 and D4 already have the new rule.
- CI workflows, `pyproject.toml` and workspace-level `Cargo.toml` settings.
- Rebuilding or deleting any index on the maintainer's machine.

## Done when

- An index built before this task, by library 0.0.3, opens with this build and gives the same matches, with no rebuild. Check this on at least one of the maintainer's GeoNames indexes in `tools/geonames/data/indexes/`, by opening it only.
- A fresh build of the golden vocabulary differs from one built before this task only in the library version string, and its body matches the existing golden values.
- Raising the library version no longer makes an index unopenable. A test covers this (test 5).
- All nine commands in AGENTS.md pass.

## Notes file

Write `docs/notes/M13-index-version.md`:
- a summary;
- what changed in the header, the API, the CLI JSON and the docs;
- the pinned fingerprints, and the measured time of the fingerprint test in debug and release;
- the size of the committed fixture;
- the checks from "Done when", with the index used and its result;
- deviations and questions.

Then stop.

## Affects

- **M12:** the bundled sample index is regenerated when the index format changes, not at every release. Its stale-index test checks the format and compares the body with a fresh build. M12 makes these changes itself.
- **M10:** the release moves the format to 1 (item 6 above).
- **R2.10 and D4:** updated 2026-12-22 with the proposal's wording (section 9).

## Decisions

- 2026-12-20 (maintainer): M13 added; design to be settled before assigning.
- 2026-12-22 (maintainer): every recommendation in the [design proposal](../notes/M13-design-proposal.md) accepted, with one change: current indexes are format 0 and are not rebuilt, and the format becomes 1 at the release. Task approved and ready to assign.
- 2026-12-22 (maintainer), after M13 was done: the first release, 0.1.0, keeps index format 0. There is no move to format 1 and no special format-0 message. The format goes up only when a later change requires it.
