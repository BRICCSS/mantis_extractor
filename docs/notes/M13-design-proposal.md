# M13 design proposal: index format versions

**Task:** [tasks/M13-index-version.md](../tasks/M13-index-version.md). **Status:** proposal (2026-12-22). The maintainer accepted every recommendation on 2026-12-22, with one change: indexes keep format 0 until the release, so the paper's indexes don't need rebuilding (section 10). No code has changed.

## Summary

- **An index records an index format version: a whole number (1, 2, 3, …), separate from the library's `X.Y.Z` version.** This was the maintainer's suggestion, and this proposal builds on it. Library 0.4.2 and library 1.0.0 can both write "index format 1".
- **The format version goes up only when an existing index would stop opening or would give different results.** That happens when the layout changes or when the terms and grams computed from the same text change. Other changes leave it alone: matching, scoring, tokenizing input text, the API and speed. Patch and minor releases normally keep the format.
- **A library reads a range of formats.** At first the range is one format: the one it writes. Opening another format fails with an error that names both formats and says whether to rebuild or to upgrade.
- **Where it goes:** the header's reserved field at byte 44. That field is zero in every index built so far, so a reader can tell those indexes apart and say so.
- **The library version stays in the header, as information only.** `info` reports it as the version that built the index.
- **Tests catch a change that nobody marked:**
  - golden checksums, recorded per format;
  - a fingerprint of normalization over every Unicode code point;
  - a small committed index from each released format, which the current library must still open and match with.
- **Format 0 is the pre-release format: today's layout, which every current index already has** (zero at byte 44). M13 opens these indexes as they are, so no rebuild is needed now. The release raises the format to 1, and that is when the maintainer's indexes get their one rebuild (section 10).

## 1. Today

- The header records the library version string (`layout.rs`, offset 64). `Index::open` requires it to equal `VERSION` exactly (`layout.rs:888`), so every release makes every index unopenable, patch releases included.
- There is no separate format version.
- The body doesn't depend on the library version. Two golden checksums in `crates/core/tests/index_file.rs` pin it: `GOLDEN_BODY_CRC`, and `GOLDEN_FILTERED_CRC` for the filter sections.
- The pointer file already has a whole-number format: its first line is `mantis-extractor index pointer 1`. This proposal gives the data file the same kind of number.

## 2. A whole-number format version (the maintainer's suggestion)

**Verdict: a good idea, and the core of this proposal.** It is the usual approach for file formats that outlive the program that wrote them. SQLite has its file-format numbers, git's index file has versions 2, 3 and 4, and many binary formats have a format number after their magic bytes. Here it fits better than a semantic version, for these reasons:

- **It answers one question: can this library read this file?** Semantic versioning answers a different one: what changed in the API. Tying the two together is why the strict rule exists today.
- **Indexes are rebuilt, never migrated (R2.9),** so the format doesn't need "minor" or "patch" levels. A change is either readable by the new library or it isn't. That is what the readable range in section 4 expresses.
- **It is cheap to check:** a fixed-position `u32`, read before anything else.
- **It is easy to explain:** "This library reads index format 2; your index is format 1. Rebuild it."

Caveats, and how to handle them:

1. **People may link "index format 2" with library 2.x.** Always write "index format N" in full, never "version N" on its own. The README gets a short table of library versions and the formats they read and write.
2. **A plain number can't say "compatible addition".** The filter sections (M11) were such an addition: a newer reader can read files without them. Here a newer library would write format N+1 and still list format N in its readable range. That choice is made when the bump happens, not built in now.
3. **The number moves rarely.** That is the goal, but a rare event is easy to forget. The tests in section 6 make forgetting fail CI.

**Naming:**
- the Rust constant `INDEX_FORMAT_VERSION: u32`;
- Python `mantis_extractor.INDEX_FORMAT_VERSION`;
- the `info` field `format_version`;
- in prose and in error messages, "index format 1".

## 3. Where the number goes in the header

The reader checks the magic, then the format, then hands the file to the decoder for that format. Those two fields must keep their place in every future format. Nothing else is frozen.

| Option | Field | Pros | Cons |
|---|---|---|---|
| **A** | bytes 8–12, moving the header-length field and those after it | the usual place, straight after the magic | Files built so far have the header length there (a multiple of 8, at least 64), which would read as a "format 64" or larger: a wrong and confusing message. Avoiding that needs a new magic as well. |
| **B (recommended)** | bytes 44–48, today's reserved field | No other field moves. Every index built so far has zero there, which reads as "format 0, built before formats were numbered", and the message can say exactly that. A library from before M13 rejects the new files: its version check fails first, and a nonzero reserved field fails its checks anyway. | The format sits in the middle of the fixed header rather than at its start. That is only a matter of looks. |

Under B, today's files are already format 0, byte for byte, and M13 keeps writing 0 until the release (section 10). Format 1 will be the same layout with 1 at byte 44. The header CRC still covers the field. The format is read before the CRC is checked, so a later format could change how it checks itself.

## 4. Which formats a library opens

- **The library writes `INDEX_FORMAT_VERSION`** and reads `OLDEST_READABLE_FORMAT..=INDEX_FORMAT_VERSION`. Both constants start at 1.
- **A newer library and an older index:** it opens if the format is in the range. Each bump's task decides whether the range keeps the old format. Keep it when the old reader costs little and has its own tests (for example, the new format only adds optional sections). Otherwise the range moves up and users rebuild.
- **An older library and a newer index:** an error saying the index is newer and naming both formats. The README table tells the user which library version they need.
- **Format 0** (anything built before M13): an error saying the index was built before formats were numbered, naming the library version recorded in it, and asking for a rebuild.

Draft messages:

- **The index is older:** `index format 1 in <path> is no longer read by mantis-extractor 0.5.0, which reads index format 2; rebuild the index with this version`
- **The index is newer:** `index format 3 in <path> is newer than mantis-extractor 0.5.0 reads (index format 2); upgrade mantis-extractor, or rebuild the index with this version`
- **Format 0:** `<path> was built by mantis-extractor 0.0.3, before index formats were numbered; rebuild the index with this version`

The paths are file names, not input text (R12.2). The recorded library version goes through the existing `printable_version`, so a damaged or crafted header can't put arbitrary text into a message.

**Rust API:** `IndexError::Version { path, found: String, expected: &'static str }` becomes `IndexError::Format { path, found: u32, readable: RangeInclusive<u32>, built_by: Option<String> }`. `built_by` is filled only for format 0 and readable formats. Python keeps raising `ValueError`.

## 5. When the format version goes up

A change bumps the format when an index built before it either fails to open or opens and gives different results.

| Change | Bump? | Why |
|---|---|---|
| Header or body layout: fields, sections, element types, ordering the reader relies on | **Yes** | old files no longer parse, or parse wrongly |
| What a field means, such as how a flag is read or what the filter floor stores | **Yes** | old files parse but mean something else |
| Normalization of terms: `BuildOptions::index_term`, NFKD, lowercase, `deunicode` folding, `trim` | **Yes** | the stored terms and grams no longer match what queries produce, so matches change silently |
| How grams are generated (occurrence numbering, trigram size), term sizes, the filter signature | **Yes** | same as above |
| Unicode data behind the above: the Rust toolchain's case tables, `unicode-normalization`, `deunicode` | **Usually** (section 7) | it depends on which code points changed |
| Matching, scoring, overlap rules, the tokenizer for input text, `keep_uppercase`, thresholds | No | applied at match time; the index is still correct |
| Python, CLI or config interface; performance changes that leave the bytes the same | No | the bytes and the terms are unchanged |
| New optional data a newer reader can do without (like M11's filter sections) | Yes, but the old format can stay readable | section 4 |

To keep the rule checkable: **any change to the golden body bytes is a bump**, even one that old readers would happen to tolerate. A rare extra rebuild is cheaper than a judgment call that's wrong.

## 6. How tests catch a change nobody marked

All of these run in `cargo test` on every push.

1. **Golden checksums per format** (extends `crates/core/tests/index_file.rs`).
   - Replace the two constants with a table: `(format, body CRC, filtered CRC)`, one row per format.
   - The test checks the row for `INDEX_FORMAT_VERSION`. Rows for older formats stay, as a record.
   - Changing a value without bumping the format means editing an existing row, which stands out in review.
   - Add a golden check of the fixed header too, with the library version string left out.
   - On a mismatch, the message tells the developer to bump the format.
   - Check that the fixture exercises what normalization and grams depend on: combining marks, a non-Latin script, a repeated trigram, case pairs, and each `BuildOptions` combination. Add terms if it doesn't. Every made-up ID stays in `C9000001`–`C9999999`.
2. **Normalization fingerprint** (new, in `normalize.rs` tests).
   - Hash `index_term` of every Unicode scalar value, for each of the four `lowercase` × `normalize_unicode` combinations.
   - Compare against values pinned per format.
   - This catches the Rust toolchain's Unicode tables, a `deunicode` or `unicode-normalization` update in `Cargo.lock`, and edits to `normalize.rs`, none of which the small golden fixture would reliably show.
   - When it fails, it prints how many code points changed and the first few, as code-point numbers (not text), so the developer can decide (section 7).
   - Measured on this machine (rustc 1.100.1, deunicode 1.6.2, unicode-normalization 0.1.26): 0.05–0.09 s per combination in a release build and 0.52–0.59 s in a debug build, so about 2.2 s for the test.
3. **A committed index from each released format** (new).
   - `crates/core/tests/fixtures/index-format-1.mantisdata` and its pointer: a tiny synthetic vocabulary, built once by the release that introduces the format and never regenerated.
   - A test opens it with the current library and checks a few matches.
   - If the format is still readable, it must open and match. If it isn't, it must fail with the "older" error.
   - This is the only test that uses bytes from the past. The golden CRCs check the writer; this checks the reader against files users really have.
   - It is a few kilobytes, with made-up IDs, so it's allowed under D5.
4. **A format-0 fixture**: an index built before M13, used to test the format-0 message. It can be one test that writes the header with the reserved field zero, so no file needs committing.

## 7. Unicode data and dependency drift

Normalization depends on code that isn't ours:
- `str::to_lowercase` and `trim` use the Rust toolchain's Unicode tables, which move with Rust releases;
- NFKD comes from `unicode-normalization`;
- folding comes from `deunicode`'s transliteration tables.

Unicode's stability policy freezes the decompositions of characters that are already assigned, so NFKD mostly changes only for newly assigned characters. Neither case mappings nor `deunicode`'s tables have that guarantee.

- **Our own builds (wheels, CLI, CI)** use `Cargo.lock`, and the fingerprint test (section 6.2) fails when it changes. The developer then looks at the code points that changed:
  - Only newly assigned code points gained a mapping: no existing vocabulary can contain them in a way that matters. Update the pinned fingerprint with a one-line note, and leave the format alone.
  - Existing letters changed, for example a `deunicode` transliteration: bump the format.
- **Rust users of the crates.io library** resolve dependencies and pick a toolchain themselves. Within one program, building and opening use the same code, so nothing goes wrong. The risk arises only when an index built by one program (say, our CLI) is opened by another (their binary) that has different tables. Options:
  - **(a) Document it (recommended for the first release).** The crate documentation says that indexes shared between programs should be built by the program that opens them, or by the matching release of the CLI or wheel.
  - **(b) Pin the exact versions of `deunicode` and `unicode-normalization` in the core's `Cargo.toml`.** That would cover the crates but not the toolchain. It would also break resolution for any dependent that needs a different 1.x of either crate. Not recommended.
  - **(c) Record the fingerprint in the header and check it on open, cached once per process (about 0.05–0.09 s on the first open).** It catches every kind of drift, but it also forces a rebuild after any toolchain update that only adds new characters, which works against this task's goal. Adding it later is itself a format bump, which is acceptable. Not recommended now.

## 8. The library version in the header

- It stays, at its current place, written by the build as information. Nothing compares it.
- `IndexInfo.version` becomes `IndexInfo.library_version`, and `IndexInfo.format_version: u32` is added. The same applies to the `info` and `validate` JSON in the CLI (Python has no info object; it has `version()`). Renaming now, before the release, costs only our own tests. Keeping the old name would leave `version` ambiguous next to `format_version`.
- `mantis-extractor --version` prints `mantis-extractor 0.1.0 (index format 1)`, so users can match a library to the README table without opening an index.

## 9. Effects on other documents and tasks

These need the maintainer. Agents don't edit requirements or decisions.

- **R2.10, proposed text:** "Each index records an index format version, a whole number separate from the library's version, and the library version that built it, as information. A library opens the formats in its readable range, and only those. The format version goes up when a change would make an existing index fail to open or give different results."
- **D4:**
  - "Settled: … one version number for library and index (R2.10)" becomes "an index format version separate from the library version (R2.10, M13)".
  - Add to the header description: "bytes 44–48 hold the index format version; the magic and this field keep their place in every format".
- **decisions.md, open questions:** remove "Which library versions can open an index built by another version (R2.10)".
- **M12:**
  - The bundled sample index is regenerated when `INDEX_FORMAT_VERSION` changes, not at every release.
  - The stale-index test changes from "the library version matches" to "the bundled index's format equals `INDEX_FORMAT_VERSION`, and its body equals a fresh build's". The second check also catches normalization drift.
  - The release-setup step becomes "if the index format changed, run `tools/release/sample_index.py` and commit the result".
  - If M13 lands first, M12 is written once against the new rule.
- **M10:** the release no longer needs every index rebuilt. The release checklist gains "if the index format changed, update the README table, add the committed fixture for the new format, and say so in the release notes".
- **Existing indexes:** with section 10, M13 opens every index built since the 2026-12-21 rename as format 0, unchanged. Data files from before the rename use the old `\x89SMO` magic and `.smod` suffix. The current code already can't open them, with or without M13.

## 10. Format 0 until the release (the maintainer's change, 2026-12-22)

The paper's indexes shouldn't need rebuilding while the paper is being written. Under option B, the information needed is already in every current file.

**What current files hold.** Checked on 2026-12-22 against the eight GeoNames data files in `tools/geonames/data/indexes/`, built 2026-12-21 and 2026-12-22. Every one has:
- the `\x89MANTIS\n` magic;
- zero at byte 44;
- library version `0.0.3`.

`decode_header` has required byte 44 to be zero since the format was established on 2026-12-08, so no index this code can open has anything else there.

**The layout hasn't changed under them.** `GOLDEN_BODY_CRC` has stayed the same since it was set on 2026-12-08 (`211525a`). M11 (`dcd29df`, the bump to 0.0.3) added the filter sections behind a header flag, and the reader handles both. `normalize.rs` and the Unicode crates in `Cargo.lock` haven't changed since 2026-12-06. Any file with the current magic is therefore a valid format-0 file.

**The change to the plan:**
- Until the release, `INDEX_FORMAT_VERSION = 0` and `OLDEST_READABLE_FORMAT = 0`. M13 writes 0 at byte 44, which is what the code writes today. Apart from the library version string, M13's files are the same bytes as today's.
- Format 0 means "pre-release": readable now, and documented as unsupported after the release.
- Raising the library version, for example 0.0.3 to 0.0.4, no longer makes any index unopenable. That's the point of M13, and it helps the paper too.
- **At the release (an M10 step),** raise both constants to 1:
  - rebuild the bundled sample index (M12) and the maintainer's indexes;
  - commit the `index-format-1` fixture;
  - add the first row of the README table.

  After that, format 0 gets the "older" message, worded as `<path> was built by a pre-release version of mantis-extractor (0.0.3); rebuild the index with this version`.
- **The bump rule still applies before the release.** If a change before then would make a format-0 index give different results, the tests in section 6 fail. The change must then move to format 1 at that point, and indexes get rebuilt. Otherwise the paper's numbers would silently come from a different matcher. To avoid an early rebuild, hold such a change until the paper is done, or run the paper's benchmarks from a commit before it.

**Why raise to 1 at the release rather than keep 0:** the bytes would be the same, so it's a choice, not a necessity. Raising it means every released index was built by released code, with the dependency versions in the release's `Cargo.lock`. Pre-release files could come from any development build. It costs one rebuild of the maintainer's indexes, at a time of the maintainer's choosing. Keeping 0, or reading `0..=1` for a while after the release, would also work.

**Changes to the rest of this proposal:**
- Section 4: the "Format 0" message applies only after the release, worded as above.
- Section 6.3: commit `index-format-0` now, built from the synthetic fixture. Add `index-format-1` at the release. The format-0 file then becomes the test of the "older" message, so section 6.4 isn't needed.
- Section 6.1: the golden table gets a row for format 0 now, with today's values, and a row for format 1 at the release.

## Decisions (accepted by the maintainer, 2026-12-22)

All nine recommendations below were accepted, with question 1 changed by section 10: format 0 until the release, then 1.

1. **The whole-number format version, starting at 1, with 0 meaning "before M13"?** Recommended: yes. **Changed:** 0 is the pre-release format and stays in use until the release; 1 starts at the release.
2. **Header position:** B (the reserved field at byte 44) or A (bytes 8–12, with a new magic)? Recommended: B.
3. **Readable range:** start with exactly one format (`OLDEST_READABLE_FORMAT = INDEX_FORMAT_VERSION = 1`), and let each bump's task decide whether to widen it? Recommended: yes.
4. **The bump rule in section 5, including "any change to the golden bytes is a bump"?** Recommended: yes.
5. **The fingerprint test (6.2), and the rule in section 7 that a change only to newly assigned code points updates the pin without a bump?** Recommended: yes.
6. **Dependency drift for crates.io users:** (a) document it, (b) pin exact versions, or (c) check a fingerprint at open? Recommended: (a).
7. **Rename `IndexInfo.version` to `library_version` and add `format_version`, in Rust and the CLI JSON?** Recommended: yes, before the release.
8. **Add "(index format N)" to `--version`, and expose `INDEX_FORMAT_VERSION` in Python?** Recommended: yes.
9. **Order with M12:** land M13 before M12 part B, so M12's release step and stale test are written once? Recommended: yes.

## What M13's task file should contain

**Steps:**
1. In `layout.rs`, add `INDEX_FORMAT_VERSION` and `OLDEST_READABLE_FORMAT`, both `0` until the release (section 10), exported from the core.
   - Write the format at byte 44.
   - Read it first in `Index::open`, `info` and validation, after the magic and before the header CRC.
   - Remove the library-version equality check. Keep the library version string as information.
   - Update the header table in the module docs.
2. Replace `Problem::Version` and `IndexError::Version` with the format variants and the three messages in section 4. Python maps them to `ValueError`, as today.
3. Make `IndexInfo` carry `library_version` and `format_version`, in Rust and the CLI `info` and `validate` JSON.
4. Add "(index format N)" to the CLI `--version` output. Add `INDEX_FORMAT_VERSION` to the Python package, next to `version()`, with its stub.
5. Tests from section 6:
   - the golden table per format, plus the header check;
   - the normalization fingerprint;
   - the committed `index-format-0` fixture with a test that opens and matches it;
   - a test that an existing GeoNames-style file (format 0, library version `0.0.3`) opens without a rebuild, using a synthetic file;
   - older and newer headers, each giving its message;
   - a check that a build with a different library version string still opens.
   Update the existing version tests (`layout_tests.rs:508`, `crates/cli/tests/index.rs:86`, `crates/core/tests/index_file.rs:409`, `crates/cli/tests/cli.rs:19`).
6. Documentation:
   - the README table of library versions and index formats;
   - one paragraph in the user docs on when a rebuild is needed;
   - the bump checklist ("when you change normalization, grams or the layout") in the architecture documentation or `CONTRIBUTING`, wherever the maintainer prefers.
7. Notes file `docs/notes/M13-index-version.md`. It covers:
   - the measured cost of the fingerprint test in CI;
   - a check that the maintainer's existing GeoNames and UMLS indexes open with the M13 build and give the same matches as before;
   - a check that a fresh build differs from today's only in the library version string.
8. Add the release steps from section 10 to the M10 task's checklist.

**Allowed dependencies:** none new.

**Out of scope:**
- runtime fingerprint checks (section 7c);
- pinning dependency versions;
- raising the format to 1, which is an M10 release step;
- reading any format other than 0;
- migrating or converting old indexes (R2.9);
- changes to the pointer file;
- M12's changes, which M12 makes;
- editing `requirements.md` or `decisions.md` (the maintainer applies section 9).
