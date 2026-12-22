# M13 notes: index format versions

**Status:** done (2026-12-22). Task: [tasks/M13-index-version.md](../tasks/M13-index-version.md). Proposal: [M13-design-proposal.md](M13-design-proposal.md).

**Toolchain:** `rustc 1.100.1 (20ddd0171 2026-11-25)`, `cargo 1.100.1 (3acc79c0c 2026-11-05)`, deunicode 1.6.2 and unicode-normalization 0.1.26 (from `Cargo.lock`). The normalization fingerprints below depend on these. Windows 11, local mode.

## Summary

Each index now records an **index format**: a whole number at header byte 44, separate from the library's `X.Y.Z` version. A library opens the formats `OLDEST_READABLE_FORMAT..=INDEX_FORMAT_VERSION` and nothing else. Both constants are 0, so every index built since the rename (with zero at byte 44) still opens, and raising the library version no longer makes an index unopenable. The library version stays in the header as information only, and nothing compares it.

Apart from the library version string, a file built now is byte for byte what the code built before. With the version still at 0.0.3, a fresh build is identical (see "Done when").

Three kinds of test catch a change that needs a new format:
- a golden table of body checksums per format, plus the fixed header bytes;
- a fingerprint of normalization over every Unicode scalar value;
- a committed format-0 index built by the pre-M13 library.

## What changed

### Header ([layout.rs](../../crates/core/src/index/layout.rs))

- Byte 44, reserved until now, holds the index format (`u32`, little-endian). `write_index` writes `INDEX_FORMAT_VERSION` there. The module's header table and the paragraph under it describe the field and the read order.
- Read order (decision 3):
  - `read_format` checks the magic and reads byte 44. A file needs at least 48 bytes.
  - `check_format` rejects a format outside `READABLE_FORMATS`.
  - Only then does `decode_header` decode the rest with the format-0 layout, starting with the header CRC.
  - `decode_header` no longer requires byte 44 to be zero.
- `Index::open`, `read_index_info` and validation all go through `decode_header`, so all three reject an unreadable format before decoding anything else.
- Both `version != VERSION` checks are gone: the one in `Index::open` and the one in `storage::info`. `read_version` is replaced by `built_by(file, format)`, which reads the version string only for format 0, the one known layout.
- `Header.version` is renamed `library_version`, and `Header.format` is added.

### Errors ([index/mod.rs](../../crates/core/src/index/mod.rs), [storage.rs](../../crates/core/src/index/storage.rs))

- `Problem::Version(String)` became `Problem::Format(u32)`.
- `IndexError::Version` became `IndexError::Format { path, found: u32, readable: RangeInclusive<u32>, built_by: Option<String> }`.
- `format_message` builds the two messages exactly as the task words them, with `{range}` as `N` or `A to B`. A comment there points to the M10 step and quotes the post-release format-0 wording, which isn't implemented (out of scope).
- `built_by` is filled by `problem_in`, which sees the file's bytes, and it goes through `printable_version`. `open_data` checks the format on the mapped bytes before `Index::open` takes them, so the error can carry `built_by`. While format 0 is readable it is always `None` in practice. A unit test shows it is read for format 0 and not for others.
- `is_io` is unchanged; a format error is not I/O. Python still raises `ValueError`. The docstring of `index_error` in [crates/python/src/lib.rs](../../crates/python/src/lib.rs) no longer says "wrong-version".

A real message, from `mantis-extractor info` on a fresh build patched to format 1:

```
index format 1 in …/m13-after/newer.mantisdata is newer than mantis-extractor 0.0.3 reads (index format 0); upgrade mantis-extractor, or rebuild the index with this version
```

### API

- **Rust:** `INDEX_FORMAT_VERSION: u32 = 0` and `OLDEST_READABLE_FORMAT: u32 = 0` are defined in [lib.rs](../../crates/core/src/lib.rs) next to `VERSION`, so they are exported from the crate root. `VERSION`'s doc says the version is information only.
- **`IndexInfo`:** `version` is renamed `library_version`, and `format_version: u32` is added.
- **Python:** `mantis_extractor.INDEX_FORMAT_VERSION` (an `int`, 0) is a module constant of `_core`. It is in `_core.pyi` with `Final[int]` and a docstring, and in `__all__` of both the stub and the package.

### CLI ([main.rs](../../crates/cli/src/main.rs))

- `info` and `validate` JSON: `version` is gone. `format_version` and `library_version` are now the first two keys:

  ```
  {"format_version":0,"library_version":"0.0.3","language":"ENG","lowercase":true,…}
  ```

- `mantis-extractor --version` and the bare `mantis-extractor` print `mantis-extractor 0.0.3 (index format 0)`. Both use one `LazyLock<String>`, because clap needs a `&'static str` and the line combines a string with a `u32`.

### Docs

- **[README.md](../../README.md#index-file-format):** "with the same Mantis Extractor version" became "by any Mantis Extractor version that reads its index format". A new paragraph explains the format rule, and a new table has one row: "0.0.3 and later before the release | 0 (pre-release) | 0 (pre-release)".
- **[guides/index-lifecycle.md](../guides/index-lifecycle.md):**
  - The open-checks table says "index format" instead of "library version".
  - The paragraph after it describes the format check.
  - A new section, **When do I need to rebuild?**, includes the note for Rust programs that use the crate.
- **[guides/migrating-from-medspacy-quickumls.md](../guides/migrating-from-medspacy-quickumls.md):** "as long as both libraries read the index's format".
- **Crate docs:** a new `# Index formats` section in [lib.rs](../../crates/core/src/lib.rs) describes the rule and gives the Unicode drift paragraph (decision 8, option a).
- **[architecture.md](../architecture.md#changing-the-index-format):** a new section, **Changing the index format**, says what needs a new format (decision 6), names the three guard tests, and lists five steps for raising the format.
- **[tasks/M10-release.md](../tasks/M10-release.md):** part 5, step 5 now starts with the move to index format 1:
  - set both constants;
  - add the golden, header and fingerprint rows;
  - add the `index-format-1` fixture, and make the format-0 test expect "older";
  - add the format-0 wording;
  - rebuild the bundled sample and the maintainer's indexes, and update the README table.

  The "Still to do" paragraph's M13 sentence says so too. See deviation 6.
- **Line links:** four links into `index_file.rs` had moved, three in the lifecycle guide and one in architecture.md. They now point at the same tests again.

## Tests

### Golden table per format ([crates/core/tests/index_file.rs](../../crates/core/tests/index_file.rs))

- `GOLDEN` has one row per (index format, golden vocabulary), with the body CRC with and without filter data. The synthetic row for format 0 holds today's values, unchanged: `0xFB3E_64C5` and `0xB5FD_084F`.
- The synthetic fixture already has combining marks after NFKD (`éé`, `nacré`) and a repeated trigram (`zzzzzy`). It has no non-Latin script, no case pair, and only the default settings. So a new golden vocabulary, `UNICODE_TERMS` (21 terms, IDs `C9100001`–`C9100018`), covers:
  - precomposed and decomposed marks;
  - Greek, Cyrillic, CJK and kana;
  - case pairs, including final sigma, `İ` and titlecase `ǅ`;
  - compatibility characters (`ﬁ`, fullwidth `ＡＢＣ`);
  - `ß`, an emoji, a repeated trigram, surrounding whitespace and a NUL.

  It is built with each of the four `lowercase` × `normalize_unicode` settings, and each has its own row.

| Vocabulary (format 0) | Body | Filtered |
|---|---|---|
| synthetic | `0xFB3E_64C5` | `0xB5FD_084F` |
| unicode | `0x3D98_1145` | `0x6EB4_4FC5` |
| unicode, lowercase | `0xBBBD_5289` | `0xB5C3_7950` |
| unicode, normalize_unicode | `0xB211_7F79` | `0x6936_A4BB` |
| unicode, lowercase, normalize_unicode | `0x5286_0467` | `0xB6B5_65F6` |

- `the_body_is_pinned_for_this_index_format` builds every vocabulary and checks the rows for `INDEX_FORMAT_VERSION`. On a mismatch it lists every vocabulary's values, marks those that changed, and says the format must go up, with no edits to the old rows.
- `the_fixed_header_is_pinned_for_this_index_format` compares bytes 0–64 of the default synthetic build with `GOLDEN_HEADER`, one row per format. It leaves out the header CRC, the version string's length and the header length, which are checked against the version string instead (deviation 2).
- `builds_are_deterministic` keeps the old determinism checks; its golden asserts moved to the two tests above.

### Normalization fingerprint ([normalize_fingerprint.rs](../../crates/core/src/normalize_fingerprint.rs), a test module of `normalize.rs`)

- For each setting, it hashes `BuildOptions::index_term` of every Unicode scalar value (U+0000 to U+10FFFF without surrogates). It writes a `0xFF` separator after each output. The hash is FNV-1a, 64-bit, written inline, and checked against the published test values.
- The pinned values for index format 0:

| `lowercase` | `normalize_unicode` | Fingerprint |
|---|---|---|
| false | false | `0xC00F_358D_1578_0F17` |
| true | false | `0x4C7E_BB3B_0014_7AE7` |
| false | true | `0x529E_F700_11B6_C941` |
| true | true | `0x494F_197F_21CD_8687` |

- **Measured time** (the test alone, as reported by the test harness, three runs each): **2.19–2.23 s in a debug build** and **0.27–0.28 s in a release build**, for all four settings in one pass. The proposal estimated 0.52–0.59 s per setting in debug, so this agrees.
- **On a mismatch** it names:
  - each setting that changed, with its new fingerprint;
  - how many of the 1,088 blocks of 1,024 code points changed;
  - the first ten blocks, as `U+XXXX–U+XXXX`, never as text.

  For that it also pins one 32-bit hash per block (`PINNED_BLOCKS`). See deviation 1. An ignored test, `print_normalization_fingerprint`, prints the values to pin. I checked the failure output once by changing one pinned value and one block hash by hand, then restored both: it reported `1 of 1088 blocks … U+0400–U+07FF` and the one changed setting.

### The committed format-0 fixture ([crates/core/tests/fixtures/index-format-0/](../../crates/core/tests/fixtures/index-format-0/README.md))

- It holds a pointer `index.mantis` (104 bytes), the data file `index.mantis.18f3a8a86b08799c.mantisdata` (**6,956 bytes**) and a README (1.2 KB).
- It was built once by the **pre-M13** CLI: library 0.0.3 at commit `d1277f3`, saved before any code changed. The vocabulary was the synthetic RRF fixture, with default settings, the prefix filter on and `--source-name synthetic`. The README records the command and the blob IDs of the input tables, and says never to regenerate it.
- The body CRC is `b5fd084f`, equal to the golden synthetic filtered row.
- `the_committed_format_0_index_opens_and_matches` opens it through the pointer, both trusted and validated. It checks the `info` fields (`format_version == 0`, `library_version == "0.0.3"`, the counts and settings) and two specific matches. Then it compares every text and option set of the round-trip grid against the in-memory matcher. It also validates the data file.
- `a_build_now_matches_the_committed_format_0_index` checks that a fresh build has the same body. While the version is 0.0.3, it checks that the whole file is the same.
- Git sees the data file as binary (`-text`). The pointer is text, so a Windows checkout may give it CRLF endings, which the parser accepts (it already has a test for that).

### Formats outside the range, the library version, short files ([layout_tests.rs](../../crates/core/src/index/layout_tests.rs))

- `a_newer_index_format_names_both_formats` covers formats 1 and `u32::MAX`, made by patching byte 44 of a fresh build and resealing the header CRC:
  - `Index::open` returns `Problem::Format`;
  - opening, `validate_index` and `read_index_info` each give `IndexError::Format` with the path, the found format, the range `0..=0` and `built_by: None`;
  - each gives the exact "newer" message.
- `format_messages_say_whether_to_rebuild_or_upgrade` (in `index/mod.rs`) checks the "older" message for ranges `1..=1` and `2..=3`, and "newer" with `2 to 3`.
- `the_library_version_is_not_compared` (test 5) replaces the old `wrong_version_names_both_versions`. Files recorded as built by `0.0.1` and `9.9.9`:
  - have the same body as a current build;
  - open in memory and from a file, trusted and validated, with the same results;
  - validate and report their `library_version`.
- `a_file_too_short_for_a_format_is_damaged` (test 6): with the magic and 47 bytes, the file is damaged, not a format error, through `read_format`, `decode_header`, opening and `info`. 48 bytes are enough to read a format.
- The damage and hostile-file cases:
  - The old "wrong version" case (which had to fail) is replaced by "a newer index format".
  - Byte 44 is added to the flipped header bytes.
  - `cases()` lost its `store` parameter, which only that case used.

### Other tests

- `crates/cli/tests/index.rs`: the key order starts with `format_version` and `library_version`, and `version` must be absent.
- `crates/core/tests/index_file.rs` `info_reads_the_header`: checks `library_version` and `format_version`.
- `crates/cli/tests/cli.rs`: `--version` and the bare command print `mantis-extractor {VERSION} (index format {INDEX_FORMAT_VERSION})`.
- `crates/core/src/lib.rs`: `index_format_is_pre_release` pins both constants to 0. M10 changes it to 1.
- `tests/python/test_index.py`:
  - `INDEX_FORMAT_VERSION == 0`;
  - a data file patched to the next format (byte 44 and header CRC, with `zlib.crc32`) raises `ValueError` with the "newer" message, from `Matcher.open` and from `validate_index`.

## Done when

1. **An index built by library 0.0.3 before this task opens with this build, with the same matches and no rebuild.**
   - **Skipped on the GeoNames indexes:** `tools/geonames/data/indexes/` doesn't exist on this machine, and no `.mantisdata` file exists in the repo or the user profile (searched to depth 4).
   - **Stand-in check:**
     - Before changing any code, I built the pre-M13 CLI and saved a copy. With it I built three indexes from the synthetic fixture (filtered, plain, and `--lowercase --source-name synthetic`), and recorded `match --index … --threshold 0.7` output on three small text files (11 and 12 JSON lines).
     - After the change, the new CLI's `info` shows `format_version 0` and `library_version 0.0.3` for each. `match` output is byte-identical (`cmp`), and `validate` passes.
     - The committed fixture test does the same check in CI.
   - The maintainer should still open one GeoNames index (and a UMLS index, if at hand) with this build: `mantis-extractor info <pointer>` and one `match --index` run. I made no index on the maintainer's machine and deleted none.
2. **A fresh build differs from one built before the task only in the library version string, and its body matches the golden values.** The library version is still 0.0.3, so the files should be identical. They are:

   | Index (synthetic fixture) | Size | SHA-256 (first 16 hex digits), before and after |
   |---|---:|---|
   | default, filter on | 6,940 bytes | `3978bdeaa8e98af1` |
   | `--no-prefix-filter` | 4,884 bytes | `4c1106171098f064` |
   | `--lowercase --source-name synthetic` | 6,956 bytes | `e0243bff26fea112` |

   The format-0 golden rows for the synthetic vocabulary pass with today's values, unchanged.
3. **Raising the library version no longer makes an index unopenable:** `the_library_version_is_not_compared` (test 5).
4. **All nine commands in AGENTS.md pass.** I ran them last, after all changes:

   | Command | Result |
   |---|---|
   | `cargo fmt --all --check` | clean |
   | `cargo clippy --workspace --all-targets -- -D warnings` | clean |
   | `cargo test --workspace --exclude mantis-extractor-python` | all pass |
   | `uv sync` | ok |
   | `uv run ruff format --check` | clean |
   | `uv run ruff check` | clean |
   | `uv run pyright` | 0 errors |
   | `uv run pytest` | 146 passed, 1 skipped (the existing `--run-slow` test in `test_parallel.py`) |
   | `uv run python -m mypy.stubtest mantis_extractor._core` | no issues |

   `RUSTDOCFLAGS="-D warnings" cargo doc -p mantis-extractor --no-deps` is clean as well. With `--document-private-items` it reports two redundant explicit links that predate this task (`extractor.rs:99`, `layout.rs:68`), and none in the new code.

## Deviations

1. **The fingerprint names blocks, not single code points.** The task asks for the number of changed code points and the first ten as `U+XXXX`. A pinned hash only says that something changed. Naming the code points needs a reference value for each one. For the four settings, that is over 4 MB even at one byte per code point, or about 1 MB for only the code points that map to something. Instead, the test pins one 32-bit hash per block of 1,024 code points, over all four settings: 1,088 values, about 15 KB of source. It reports how many blocks changed and the first ten as `U+XXXX–U+XXXX` ranges, along with which settings changed. That is enough to decide which characters to compare by hand. See question 1.
2. **The fixed-header check also leaves out the header length** (bytes 8–12), not only the header CRC and the version string length. The header length is the strings' total padded to 8, so a version string of another length (0.0.3 to 0.0.10) would change it and fail the check for no reason. The test checks it against the version string instead: `(64 + version + language).next_multiple_of(8)`.
3. **The golden table has a vocabulary column.** The task gives rows of `(format, body CRC, filtered CRC)`, but it also asks for a new golden vocabulary with its own row. So each row is `(format, vocabulary, body, filtered)`, and format 0 has five rows. The synthetic row is today's two values.
4. **`Problem::Format(u32)` stays as the task names it.** To fill `built_by`, `open_data` checks the format on the mapped bytes before handing them to `Index::open`, which consumes them, and `info` uses the header bytes it already read. `Index::open` repeats the check (four bytes).
5. **The bare `mantis-extractor`** (no subcommand) also prints the new line, as the "CLI's own version line" in the task.
6. **M10's new steps are inside part 5, step 5**, as sub-items before "Then set the version". New numbered steps would have shifted the step numbers, and the M10 task's "Still to do" paragraph refers to "part 5, step 5". I also replaced that paragraph's M13 sentence ("it may change that regeneration step") with what M13 now adds there.
7. **The Unicode golden rows were computed by this build, not by the pre-M13 code.** This task doesn't touch the body writer (the `write_index` diff only adds the header field), so the values would be the same. I didn't cross-check them with the saved pre-M13 binary, because one term contains a tab, which a mapping file can't hold.
8. **Staging:** `git add -N` (intent to add) is set on `crates/core/src/normalize_fingerprint.rs` and `crates/core/tests/fixtures/index-format-0/`, from a line-ending check. It records only the paths, not their contents. Nothing else is staged.
9. **Files of 48 to 63 bytes (accepted as is).** A review found that `open_data` checks for format 0's 64-byte header before it checks the format. So a 48- to 63-byte file that has the magic and a newer format is reported as damaged by opening and `validate_index`, but as a format error by `info`. The maintainer accepted this on 2026-12-22. No current or planned format has a header shorter than 64 bytes.

## Questions (answered)

The maintainer answered both on 2026-12-22:

1. **Is the block-level fingerprint report enough** (deviation 1)? **Yes.** The fingerprint keeps blocks of 1,024 code points.
2. **Keep the golden term with a NUL** (`x\u{0}y`, `C9100018`), which pins how control characters pass through normalization? **Yes.**

## Draft commit message

```
Give indexes a format version separate from the library version (M13)

Indexes record an index format at header byte 44, read right after the
magic and before anything else. A library opens the formats from
OLDEST_READABLE_FORMAT to INDEX_FORMAT_VERSION, both 0 until the
release, and no longer compares the library version, which stays in the
header as information. Existing indexes open unchanged, and a build
gives the same bytes as before apart from the version string.

IndexError::Version becomes IndexError::Format, with "older" and "newer"
messages. IndexInfo, and the CLI info and validate JSON, report
format_version and library_version. --version shows the index format,
and Python exports INDEX_FORMAT_VERSION.

Tests: golden body checksums and fixed header bytes per format, with a
new Unicode golden vocabulary; a fingerprint of normalization over
every Unicode scalar value; a committed format-0 index built by 0.0.3;
newer formats, unchecked library versions and short files.

Docs: the format rule in the README, the index lifecycle guide, the
migration guide and the crate docs; a checklist for changing the index
format in architecture.md; the move to format 1 in M10's release steps.
```
