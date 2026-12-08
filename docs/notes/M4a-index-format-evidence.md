# M4a notes: evidence for the index format decision (D4)

Task: [tasks/M4a-index-format-evidence.md](../tasks/M4a-index-format-evidence.md). Tool: [tools/index-eval/](../../tools/index-eval/) (README has the commands). Full reports: [tools/index-eval/results/](../../tools/index-eval/results/). The reports hold aggregate numbers only.

This file states measurements and trade-offs. D4 stays open for the maintainer.

## Summary

Setup:

- Windows 11, x86_64, 24 logical CPUs, release build, one run per measurement.
- Synthetic vocabularies at three sizes: 90,397, 875,532 and 8,319,383 terms. The largest is called "10M" below.
- Every candidate stores the same logical index, and one generic CPMerge retriever runs over all of them.
- `rkyv64` is the `rkyv` candidate rebuilt with 64-bit relative pointers. The default 32-bit build fails at 10M (see below).

Numbers at 10M unless a size is given:

| | custom-mmap | fst-mmap | rkyv-mmap (32-bit) | rkyv64-mmap | postcard | redb |
|---|---|---|---|---|---|---|
| File size | 2262 MB | 2262 MB | 2308 MB, **unreadable** | 2355 MB | 2170 MB | 3128 MB |
| Write time | 5.2 s | 5.1 s | 3.8 s | 3.5 s | 5.6 s | 30.6 s |
| Open, validate / trust | 1081 ms / 0.08 ms | 1028 ms / 0.08 ms | error / crash | 840 ms / 0.06 ms | 2879 ms / 2798 ms | 3538 ms / 0.73 ms |
| Private memory after open (validate) | 5.2 MB | 5.2 MB | - | 5.4 MB | 3288 MB | 1317 MB |
| Query p50 / p99, Jaccard 0.7 | 1871 / 22643 µs | 1822 / 23766 µs | - | 1857 / 23090 µs | 1827 / 22986 µs | 36630 / 200364 µs |
| Query p50 / p99, Jaccard 0.9 | 254 / 2817 µs | 238 / 2960 µs | - | 260 / 2722 µs | 251 / 2654 µs | 34622 / 186571 µs |
| Results equal to core `InvertedIndex` | 2280/2280 at every size | 2280/2280 | 2280/2280 at 100k and 1M; error at 10M | 2280/2280 at every size | 2280/2280 | 2280/2280 |
| Sharing (3 processes): private MB each | about 9 | about 9 | - | about 10 | 3293 | about 1700 |
| Three sources in one process: private MB | 5.6 | 5.6 | - | 5.8 | 3724 | 1634 (2065 after queries) |
| Swap: `std::fs::rename` over the open file | works | works | works | works | works | works |
| Damaged file, validating open (37 cases) | all errors | all errors | all errors | all errors | all errors | 21 errors, 16 harmless |
| Crash or panic seen (trusting open) | none | none | 2 access violations | none in these seeds | none | 1 panic |
| Pure Rust; crates added (incl. transitive) | yes; 1 | yes; 1 | yes; 17 | yes; 17 | yes; 18 | yes; 1 |
| Code in the tool | 421 lines (with fst) | +fst parts | 158 lines (rkyv and postcard) | same | same | 224 lines |

Notes on the table:

- **Open.** The validating open reads the whole file. That makes resident memory roughly equal to the file size, but those pages are shared, file-backed cache, not private memory.
- **Cold opens.** These timings are the first open in a fresh process. The OS file cache was not evicted, so no cold open was measured.
- **Smaller sizes.** At 100k and 1M all formats query at about the same speed. redb is 15–25% slower there, and only at 10M does it fall far behind.
- **What was compared.** The check covered 2,280 queries per format and size:
  - Jaccard at 0.7 and 0.9 for all 900 queries;
  - all four measures at 0.5 and 0.8 for 60 queries.
- **How results were matched.** Results were compared as sorted sets of term strings. Term IDs differ between the formats and the core.

## Per-candidate notes

**custom-mmap**

- **Layout:**
  - a 64-byte header (magic, format ID, version, body length, CRC-32);
  - a section table;
  - little-endian `u32` arrays and UTF-8 blobs, each section aligned to 8 bytes.
- **Reads:** every value is read with `from_le_bytes` behind a bounds check, so the layout has no alignment, endianness or pointer-width assumptions. The only `unsafe` code is the `memmap2` mapping.
- **Strengths:**
  - opens in under 0.1 ms in trust mode;
  - about 5 MB private memory per process;
  - full sharing across processes;
  - complete control over the layout, so the M8 retrievers can get exactly the lists they need;
  - one small dependency.
- **Risks:**
  - We own the format, the validator and its tests.
  - The `u32` offsets limit one index to 4 G array elements and 4 GiB per blob. The 10M index uses 431 M postings and 2.3 GB, so real UMLS fits, but the format version should allow `u64` offsets later.
  - A mapped file changed in place by another program is undefined behavior for any mmap format. The rebuild-only rule (R2.9) and rename-based swaps avoid that.

**fst-mmap**

- Same as custom, except the gram dictionary is an `fst` map instead of a sorted blob plus offsets.
- It saves almost nothing here, because there are only 14k–24k distinct grams and the postings dominate. Query time is unchanged.
- `fst` would matter more for a term-to-ID dictionary, which the current matcher does not need. Real vocabularies have more distinct grams (from more scripts), but the saving is likely still small next to the postings.

**rkyv-mmap and rkyv64-mmap**

- **Strengths:** the least code of all candidates (derive the archive, then `access`), the fastest validating open (840 ms at 10M), and zero-copy reads.
- **32-bit pointers fail past 2 GiB:** with rkyv's default 32-bit relative pointers, the 10M archive (2.42 GB) was **written without any error**. Validation then rejects it, and a trusting open crashed with an access violation. Use `pointer_width_64`, or check the size when writing.
- **Cargo features define the file format.** Pointer width, endianness and alignment are all features, so a reader built with different features cannot read the file. The test `committed_samples_read_back` shows the rkyv64 build rejects the 32-bit sample.
- **The trusting open is unsafe.** `access_unchecked` is an `unsafe` call, and damaged files crashed it twice. Only the validating open meets R12.
- 17 crates in total, all pure Rust, MIT.

**postcard**

- **Strengths:** the smallest file and the simplest format to reason about. The format is portable (varints, no layout assumptions), and once loaded its queries are as fast as the mapped formats.
- **Costs:** the whole index is loaded into private memory, about 3.3 GB per process at 10M, and an open takes about 2.9 s every time. With several processes or several sources this costs the most memory of all candidates (R2.4, D1).

**redb**

- **Strengths:**
  - a real database with its own checksums;
  - `ReadOnlyDatabase` allows many readers;
  - one dependency, maintained, pure Rust.
- **Costs:**
  - The file is 38% larger.
  - The write is 6× slower.
  - Queries at 10M are about 20× slower. Each posting-list fetch goes through the B-tree and redb's page cache rather than a mapped slice, and large lists are copied.
  - About 1.3–1.7 GB private memory per process. That is redb's own cache, which is not shared between processes.
- **Errors and panics:**
  - The integrity check on open (`set_check_integrity_on_open`) caught 21 of 37 damaged files. The other 16 flips hit bytes that queries never read.
  - Without that check, one damaged file made redb **panic** inside the library.
- **Format version:** redb has its own file-format version. We would follow it across redb major versions.

## Windows rebuild and swap findings

Reports: `results/swap.md` and `results/swap-rkyv64.md`. A reader opened (mapped) version 1. A rebuild then tried to put version 2 in place, and 60 queries checked which version each reader served.

| Scenario | custom, fst, rkyv, rkyv64, redb | postcard |
|---|---|---|
| 1. `std::fs::rename` new file over the open file | **ok**; open reader keeps v1, fresh opens get v2 | ok |
| 1L. Win32 `MoveFileExW(REPLACE_EXISTING)` over the open file | **fails: PermissionDenied (OS error 5)**; works once the reader closes | ok (postcard closes the file after reading) |
| 2. Move the open file aside, move the new one in | ok; old reader v1, fresh opens v2; old file deletable while open | ok |
| 3. Delete the open file | ok; reader keeps serving v1 | ok |
| 4. Write to a new path, switch readers | ok; both versions served side by side, old file deletable | ok |
| 5. Versioned file name and a small pointer file replaced by rename | ok | ok |

Findings:

- **The open file can be replaced.** On this machine (NTFS, Rust 1.100), Rust's `std::fs::rename` and `remove_file` use POSIX semantics, so they replace or delete a file that is mapped by another process.
  - This contradicts the assumption in D4's notes that an open mapped file can't be replaced on Windows.
  - That assumption is true for the legacy `MoveFileExW` call. Python's `os.replace` uses that call, so a Python script that rebuilds an index in place would fail while any reader has it open.
- **Filesystems without POSIX semantics.** On filesystems that don't support POSIX-semantics renames (FAT, exFAT, some network shares), Rust falls back to the legacy behavior. I didn't test that.
- **The postcard 1L row.** "legacy replace after the reader closes: NotFound" is a quirk of the test, not a format problem. Step 1L had already moved the source file.

Suggested pickup mechanism (a description only):

1. Write each build to a new, versioned file name, for example `umls-2025AB.<build-id>.idx`.
2. Then update a small pointer file (or a stable name) with `std::fs::rename`.
3. A running process checks the pointer when the application asks it to (for example `reload()`), or at a cheap check point between documents. It opens the new file, swaps an `Arc` to the new index, and lets the old mapping drop when the last in-flight call finishes.
4. Old versions are deleted by the builder after a grace period, or by the next build. On Windows, deleting a mapped file worked here.

This needs neither the legacy rename nor locks, and it works the same on Linux and macOS, where these semantics are standard.

## Robustness findings

Reports: `results/robust.md` and `results/robust-rkyv64.md`. These ran in a debug build (overflow checks on) on a 2,000-term index, each case in its own process with a 30 s timeout.

The cases:

- **37 "damaged" cases:**
  - an empty file;
  - truncated to half;
  - truncated to 64 bytes;
  - a flip in the header;
  - a wrong version;
  - 32 seeded single-byte flips in the body.
- **32–37 "hostile" cases:** body flips with a recomputed CRC. For custom and fst, these also include five crafted offset or ordering errors:
  - a section length past the end;
  - a posting offset past the end;
  - a posting ID out of range;
  - a term offset past the end;
  - a posting list out of order.
- **What "validate" means:**
  - custom, fst: CRC plus a full structural check;
  - rkyv: `rkyv::access` with bytecheck;
  - postcard: CRC plus decode;
  - redb: its own integrity check.
- **What "trust" means:**
  - custom, fst: header and section bounds only, with every read bounds-checked;
  - rkyv: `access_unchecked`;
  - postcard: decode only;
  - redb: the default open.

| Format | Damaged, validate | Damaged, trust | Hostile, validate | Hostile, trust |
|---|---|---|---|---|
| custom-mmap | 37 errors | 7 errors, 23 same, 7 wrong | 28 errors, 2 same, **7 wrong** | 5 errors, 25 same, 7 wrong |
| fst-mmap | 37 errors | 7 errors, 24 same, 6 wrong | 31 errors, **6 wrong** | 5 errors, 26 same, 6 wrong |
| rkyv-mmap | 37 errors | 5 errors, 24 same, 7 wrong, **1 crash** | 1 error, 24 same, **7 wrong** | 24 same, 7 wrong, **1 crash** |
| rkyv64-mmap | 37 errors | 5 errors, 30 same, 2 wrong | 30 same, **2 wrong** | 30 same, 2 wrong |
| postcard | 37 errors | 6 errors, 20 same, 11 wrong | 1 error, 20 same, **11 wrong** | 1 error, 20 same, 11 wrong |
| redb | 21 errors, 16 same | 6 errors, 26 same, 4 wrong, **1 panic** | not applicable (redb has no CRC of ours) | |

Findings:

- **With validation, no format panicked, crashed, hung or read out of bounds.** Every plain damage case gave an error, except redb's 16 harmless flips.
- **Hostile files can change content.** A file crafted to pass the checksum can still change results silently in every format. Validation guarantees memory safety and no panics. It does not guarantee that the content is true. Only a signature or a trusted source can, and that is outside R12 as written.
- **The trusting opens differ in safety.**
  - custom and fst stayed safe: they returned errors or wrong results, never crashes.
  - rkyv's trusting open read out of bounds (exit code `0xc0000005`).
  - redb's default open panicked inside redb.
- **Fewer wrong results for rkyv64 is luck, not safety.** It saw fewer wrong results than rkyv only because its larger pointers move the flips to other bytes.
- **Miri was not run.** It needs a nightly toolchain, which isn't installed. The custom and fst readers have no `unsafe` code apart from the mapping itself, so Miri would mostly exercise `rkyv`'s validator.

## Fit with the retrievers

**CPMerge (M8a, D13):** every layout fits.

- The tool gives term IDs in (trigram count, text) order. Each posting list, stored as plain ascending IDs, is then also sorted by size, and one `size_start` array gives the ID range for each size. A size band in a list is two binary searches, with no per-gram size table.
- M8a's in-memory layout (lists sorted by (size, ID) with per-gram runs) is equivalent and would serialize the same way.
- The cost per list access differs by format:
  - mapped slices (custom, fst, rkyv): no copy;
  - postcard: an owned vector;
  - redb: a B-tree lookup and a copy. That cost is why redb falls behind at 10M, where lists are long.

**Faerie-style retrieval (M8):**

- On the index side, Faerie needs the same sorted per-gram lists and each term's gram count. Positions are computed from the document at query time, not stored.
- It reads lists for every gram in a document in one pass, so it gains the most from formats where a list is a borrowed slice. That rules redb out for large vocabularies.
- If a Faerie variant needed per-term gram positions, custom would need one more section. In rkyv and postcard it would be one more field.

**Term-ID order:** reordering term IDs by size changes the IDs relative to today's core. I did not check whether any tie rule in matching depends on term-ID order. M4 should check that, and keep a test that compares spans, not IDs.

## Fit with several sources (D1)

- **Mapped formats (custom, fst, rkyv64):**
  - Three sources (100k + 1M + 10M) in one process used 5.6–5.8 MB of private memory after a trusting open.
  - The file pages are shared with every other process that maps the same files.
  - Each source is an independent file with its own header and version, so a UMLS index and an open vocabulary stay separate (D1, D5).
- **postcard:** 3.7 GB private for the same three sources, and per process.
- **redb:** 1.6 GB private after open and 2.1 GB after queries, because each database keeps its own cache. The cache size is tunable but not shareable.
- **Validation cost:** with mapped formats, validating every source on each open costs about 0.4–0.5 ms per MB (about 1 s at 10M). Trusting opens cost microseconds. How often to validate is a policy choice (see Questions).

## Deviations

- **No cold-cache measurement.** Evicting the Windows file cache needs administrator tools. "Open" is the first open in a fresh process with the file probably cached. The README and every report say so.
- **Only Windows was tested.** No second OS was available, and the Linux memory code path exists but was not run. Portability is covered by the committed samples (`tests/fixtures/`, about 250 KB, synthetic) and the layout notes above. Reading on big-endian or 32-bit targets, and building on Linux, are untested.
- **Miri was not run** (see above).
- **Extra candidate.** `rkyv64` was added as a feature build (`--features rkyv64`, separate target dir). The default rkyv build cannot hold the 10M index, so the 64-bit variant was needed to measure the rkyv approach at that size.
- **redb validation.** redb's "validate" is its own integrity check, not our CRC, so the hostile (CRC resealed) cases don't apply to it.
- **Build peak memory.** It is dominated by building the in-memory model (about 9 GB at 10M), not by the writers. The task asks for build memory per format; the per-format differences are small next to the model.
- **The retriever and the oracle.**
  - Queries use one generic CPMerge retriever in the tool, not the core's. That keeps the format comparison fair, but the absolute numbers will change with M8 tuning.
  - Verification compares against the core's `InvertedIndex` on this branch, which is the pre-M8a counting algorithm and so an independent oracle.
  - After `main` (with M8a) is merged into this branch, `InvertedIndex` is itself CPMerge. Rerunning `verify` would then compare two CPMerge implementations.
- **Committed outputs.** The aggregate reports are committed in `tools/index-eval/results/`, and small synthetic sample indexes are in `tools/index-eval/tests/fixtures/` for the portability test. No vocabulary data or full-size indexes are committed.
- **No changes outside `tools/index-eval/` and this notes file.** No workspace `Cargo.toml` change was needed: the tool crate has its own empty `[workspace]` table. The sdist (25 files) and `cargo package --list` for the core and CLI crates contain nothing from `tools/`.
- **One lint exception.** The tool has one `#[allow(clippy::large_enum_variant)]` on its `Opened` enum, which holds one value per open index.
- **The `--rrf` path for a local UMLS run is implemented but was not run.**

## Dependencies and versions

Tool crate only (`tools/index-eval/Cargo.lock`). Nothing has a C or C++ build step.

| Crate | Version | License | Used for |
|---|---|---|---|
| memmap2 | 0.9.12 | MIT OR Apache-2.0 | mapping (custom, fst, rkyv) |
| fst | 0.4.7 | Unlicense OR MIT | gram dictionary (fst-mmap) |
| rkyv | 0.8.18 | MIT | zero-copy archive; 17 crates with dependencies |
| postcard | 1.2.0 | MIT OR Apache-2.0 | serialization; 18 crates with dependencies |
| redb | 5.0.1 | MIT OR Apache-2.0 | embedded database |
| crc32fast | 1.5.6 | MIT OR Apache-2.0 | header checksum |
| serde, serde_json | 1.0.229, 1.0.157 | MIT OR Apache-2.0 | model derive, reports |
| windows-sys | 0.101.0 | MIT OR Apache-2.0 | memory counters, legacy rename test (Windows only) |

## Questions

1. **The validation policy for the product.** A full check on every open costs about 1 s and reads the whole file at 10M. Options:
   - always validate;
   - validate the CRC and structure once after a build or download, then trust (for example, record the check in a sidecar or the pointer file);
   - trust by default and offer a `validate` option.

   With custom or fst, a trusting open stayed memory-safe in these tests. With rkyv it did not.
2. **Hostile files.** Is "no panic, no out-of-bounds read, but possibly wrong results" the right reading of R12 for a crafted file that passes the checksum? Or should signed indexes be a requirement?
3. **Your local `--rrf` run.** Would you run it on the English Metathesaurus with a work folder outside the repo? It would confirm the real gram statistics: the synthetic 10M has only 24k distinct grams, and real UMLS will have more from non-ASCII text.

   **Answered 2026-12-08:** run on UMLS 2026AB (English, `lowercase = true`). Reports: [results/bench-rrf.md](../../tools/index-eval/results/bench-rrf.md) and `bench-rrf.json`. They hold aggregate numbers only; the index files stayed outside the repo.
   - **Size:**
     - 8,463,997 terms, 3,549,700 concepts and 342 M postings.
     - 143,217 distinct grams: six times the synthetic count.
     - The custom-mmap file is 1,815 MB.
     - Building the model took 158 s and peaked at 6.2 GB.
   - **Limits (D4):** terms use about 0.2% of the `u32` limit, and concepts about 0.17% of the 2^31 limit.
   - **custom-mmap:**
     - Opens in 916 ms validated, 0.11 ms trusted.
     - 4.3 MB private memory per process; about 8 MB each with three processes sharing one file.
     - Queries at Jaccard 0.7: p50 1.0 ms, p99 25 ms.
     - All 2,280 queries were equal to the core's results.
   - **fst still saves nothing at real gram counts.** Its file is the same size as custom-mmap's, and its build peak was 1.7 GB higher. Its slightly lower p50 (0.90 ms) is within single-run noise.
   - **postcard and redb results confirm D4.**
     - postcard: 3.2 GB private memory per process.
     - redb: p50 10 ms, about 10× slower; 1.2–1.6 GB private memory per process.
   - **Note for M8:** exact-term queries are the slowest kind (median 3.1 ms, against 0.24 ms for two-word strings).
   - **Not measured:** the several-sources measurement runs only on the synthetic sizes, so its table is empty for this run.
4. **A rename helper in Python.** Should the Python package expose a rebuild-and-swap helper that uses Rust's rename, so that users don't hit `os.replace` failing on Windows?

## Suggested next steps

- Decide D4. The measurements separate the candidates mainly on:
  - private memory with several processes and sources (the mapped formats win);
  - query speed at 10M (redb loses);
  - the size limit and feature-coupled format of rkyv;
  - memory safety of the trusting open (custom and fst hold up);
  - code we own (custom: about 420 lines plus tests; rkyv: little).
- **After D4, M4 should:**
  - include a format version field that can widen offsets;
  - have a test that compares spans across index round trips;
  - use the versioned file plus pointer swap described above.
- Optionally rerun `index-eval bench` on Linux before M4 lands.
- Rerun on the RRF data once the UMLS paths are ready.
