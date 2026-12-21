# M4: Index file format and build command

## Summary

An index can now be built once from RRF files, saved, and opened by any number of processes. The format is the one D4 settled: our own layout, memory-mapped with `memmap2`, with a `crc32fast` checksum.

- **One layout, one reader.** `Matcher::new(store)` and `Matcher.from_rrf` build the same bytes in memory that a build writes to disk, and both are read through the same code. The M8a CPMerge retriever reads that layout. `CandidateRetriever` and the test-only `OracleIndex` are kept.
- **Core:** `build_index`, `validate_index`, `read_index_info`, `Matcher::open(path, validate)`, `Matcher::reload`, `IndexError` and `IndexInfo`. The only `unsafe` is one `#[allow(unsafe_code)]` function that maps a file; the crate is `#![deny(unsafe_code)]`.
- **CLI:** `build`, `validate`, `info` (JSON) and `match --index`. `match --index` conflicts with `--mrconso`, `--mrsty`, `--language`, `--lowercase` and `--normalize-unicode`. The existing `match --mrconso --mrsty` path is unchanged.
- **Python:** `Matcher.open(path, *, validate=False)`, `Matcher.reload() -> bool`, `build_index(...)` and `validate_index(path, *, pointer=None)`. All of them release the GIL. File and swap errors raise `OSError`; invalid, damaged or wrong-version indexes raise `ValueError`.
- **Results don't change.** Matching from an opened index equals the in-memory path on 14,700 (text, options) cases. A rerun of the M3.5 matching steps gives byte-identical outputs.
- **Speed and memory.** At 1M terms the retrieval structures take 75.9 MiB instead of M8a's 109.7 MiB. Query medians are within about 10% of M8a, and p99 is equal or better. Matching the 500 M3.5 documents is slightly faster than M8a (10.9 s against 11.4 s for step 4 with spaCy tokens).

All nine AGENTS.md commands pass. The done-when check also passes: an index built with the CLI and opened from Python gives the same matches as `match --index` and `match --mrconso --mrsty`.

## Layout

The full reference is the module doc in [crates/core/src/index/layout.rs](../../crates/core/src/index/layout.rs). Every integer is little-endian and read with `from_le_bytes` behind a bounds check, so the layout assumes nothing about alignment, endianness or pointer width.

**Header** (64 fixed bytes, then strings, padded to a multiple of 8):

| Offset | Bytes | Field |
|---:|---:|---|
| 0 | 8 | magic `89 4D 41 4E 54 49 53 0A` (`\x89MANTIS\n`, PNG-style: the first byte marks a binary file, and the final newline catches text-mode conversion to CRLF) |
| 8 | 4 | header length (`u32`, multiple of 8, at least 64) |
| 12 | 4 | length of the library version string |
| 16 | 4 | length of the language code |
| 20 | 4 | length of the source name |
| 24 | 4 | flags: bit 0 lowercase, bit 1 normalize_unicode, bit 2 source name present |
| 28 | 4 | CRC-32 of the header, computed with this field zeroed |
| 32 | 8 | body length (`u64`) |
| 40 | 4 | CRC-32 of the body |
| 44 | 4 | reserved, zero |
| 48 | 8 | distinct normalized terms (`u64`) |
| 56 | 8 | distinct concepts (`u64`) |
| 64 | | version, language and source name (UTF-8, at most 1,024 bytes each), zero padding |

The library version lives in the header, not the body. The body is the same from one version to the next unless the layout changes, so the golden-checksum test survives a version bump. No timestamp is stored anywhere.

**Body:** a section table (section count, then offset and length of each section from the start of the body, all `u64`), then 18 sections, each starting at a multiple of 8 bytes:

| # | Section | Element | Contents |
|---:|---|---|---|
| 0, 1 | term offsets, term bytes | `u64`, UTF-8 | normalized terms; position = term ID (lexical order when built) |
| 2, 3 | link offsets, links | `u64`, `u32` | per term: `concept << 1 \| preferred`, ascending |
| 4, 5 | concept offsets, concept bytes | `u64`, UTF-8 | concept IDs, strictly ascending |
| 6, 7 | category offsets, categories | `u64`, `u32` | per concept: category IDs, strictly ascending |
| 8, 9 | category name offsets, bytes | `u64`, UTF-8 | category names, strictly ascending |
| 10, 11 | gram offsets, gram bytes | `u64`, UTF-8 | occurrence-numbered retrieval trigrams, strictly ascending |
| 12, 13 | posting offsets, postings | `u64`, `u32` | per gram: term IDs sorted by (term size, term ID) |
| 14, 15, 16 | run offsets, run sizes, run starts | `u64`, `u32`, `u64` | per gram: one run per distinct term size, with its start in section 13 |
| 17 | sizes | `u32` | distinct term sizes in the vocabulary, ascending |

Sections 12–17 are the M8a retriever's postings and size runs, flattened. Gram lookup is a binary search over section 11. Every array and blob is sorted by bytes, so no hash order can reach the file. Two builds of the same input are byte-identical, and a test checks that.

**Changes from M4a's candidate:** concepts, categories and the preferred flag are stored (M4a held only terms and postings). Postings carry M8a's size runs. Term IDs keep the store's lexical order instead of M4a's (trigram count, text) order; see Term-ID order below. A header CRC is added so a flipped header byte is caught before its lengths are used.

## Pointer file and swap

The path a user gives (`umls.mantis`, say) is a small UTF-8 **pointer file**:

```text
mantis-extractor index pointer 1
data umls.mantis.0188d1c2a3b4c5d6.mantisdata
size 123456789
crc32 1a2b3c4d
```

- **`data`** names the data file: a bare file name in the pointer's folder, or an absolute path (used when `validate_index` writes a pointer for a data file elsewhere).
- **`size` and `crc32`** are the record of the last full check (see Validation and trust). They appear together or not at all; a pointer written by hand may leave them out.
- **Parsing is strict:** exact first line, then `data`, `size` and `crc32` lines, each at most once, and nothing else; at most 4,096 bytes.

**Data files** are named `<pointer file name>.<build ID>.mantisdata` and written beside the pointer. The build ID is 16 lowercase hex digits from the system clock in nanoseconds, so names sort by build time. Data files are created with `create_new`, retrying with the next ID if a name exists, so an existing file is never written over.

**Build sequence**, in [storage.rs](../../crates/core/src/index/storage.rs):

1. Lay out the index in memory, write it to the new data file, and `sync_all`.
2. Map the written file and fully validate it (CRC and structure).
3. Write the new pointer to `<pointer name>.<build ID>.tmp` and `sync_all` it.
4. `std::fs::rename` the temporary file over the pointer.
5. Delete older data files of the same pointer: names `<pointer name>.<16 hex>.mantisdata` with a smaller build ID, except the file the old pointer named. A failed delete is ignored. On Windows a data file still mapped by another process can't be deleted; a later build removes it.

If any step before the rename fails, the new data file and temporary pointer are removed, and the old pointer and data file are untouched. `build` refuses to replace a file at the output path that isn't a pointer file, so a typo can't destroy an unrelated file. A pointer file that is malformed but recognizably ours (first line matches) may be replaced.

**Swap errors:** a failed rename becomes `IndexError::Swap`, which names the file and a likely cause:
- `PermissionDenied`, or on Windows raw errors 5, 32 and 1224: "another program may have it open, or you may not have permission";
- `NotFound`: the temporary file was removed during the build;
- anything else: "the file system refused to replace it; check that the folder is writable".

The OS error kind is kept in the value but never shown alone. The mapping is unit-tested with constructed `io::Error` values.

**Reload:** `Matcher` holds its index as `RwLock<Arc<Index>>` and, when opened from a pointer, the pointer path and current data file name. `reload()` re-reads the pointer. If it names a different data file, `reload()` opens it (with the same `validate` setting the matcher was opened with) and swaps the `Arc`; otherwise it returns `false`. A match takes a clone of the `Arc` at its start, so in-flight matches finish on the old index. A matcher built in memory returns `false`. Only `std` is used.

## Validation and trust

**Cheap checks on every open:** magic, header length and header CRC, the version string (strict equality with this library's version), the header strings' UTF-8, the body length against the file size, and a section table whose sections lie inside the body, are 8-aligned and hold whole elements. The header's term and concept counts must match the offset tables, the related offset tables must agree in length, and the counts must be within the limits.

**Full check** ([`Index::validate`](../../crates/core/src/index/layout.rs)): body CRC, then a structural pass:
- every offset array is monotonic and ends at its blob or array length;
- every string is UTF-8;
- concepts, category names and grams are strictly ascending (term order isn't checked: readers find terms by position only);
- links are strictly ascending by concept within each term and point at real concepts;
- categories are strictly ascending per concept and point at real names;
- sizes are strictly ascending;
- each gram's runs have strictly ascending sizes that appear in the sizes section, start inside the gram's postings, begin at its first posting, and each run's term IDs are strictly ascending, in range and of the run's size.

The full check runs after every build (before the swap), when the caller asks (`validate=True`, `validate_index`, CLI `validate`), and whenever an open has no matching record.

**Trust:** an open through a pointer whose `size` matches the data file's length and whose `crc32` matches the body CRC in the data file's header skips the full check. Reads stay bounds-checked. Opening a data file directly (not through a pointer) always runs the full check, because there is no record.

**Copied or downloaded data files:** `validate_index(data_file, pointer)` (Rust), `validate_index(path, pointer=...)` (Python) and `validate DATA --pointer PTR` (CLI) fully validate the data file, then write a new pointer that names it, with the record. Later opens through that pointer are trusted. I chose this over a sidecar record or a cache folder because the pointer already carries the record, and this way there is exactly one kind of record. The pointer is written with the same temp-then-rename sequence and refuses to overwrite a file that isn't a pointer. `validate_index(pointer)` on a pointer with no record, or a stale one, writes the fresh record into that pointer (same temp-then-rename sequence), so a hand-written pointer is also validated once.

**Hostile files:** no open, validation or read panics. Every reader returns `Result`. Readers that return values from the layout to matching (term text, links, postings) return a `Damaged` error that surfaces as `MatchError::DamagedIndex` ("the index is damaged; validate it or rebuild it"). Index errors carry paths and numbers only. A test builds from vocabulary with recognizable words and checks that no error message contains them.

## Limits

| What | Limit | Why |
|---|---:|---|
| distinct normalized terms | 4,294,967,295 (`u32::MAX`) | term IDs are `u32` |
| distinct concepts | 2,147,483,648 (`2^31`) | packed as `concept << 1 \| preferred` in a `u32` |
| distinct categories | 4,294,967,295 | category IDs are `u32` |
| header strings | 1,024 bytes each | version, language, source name |
| offsets, section positions | `u64` | |

Every narrowing goes through checked helpers (`check_count`, `term_id`, `category_id`, `pack_link`, `term_size`, `to_u64`). Exceeding a limit returns `IndexError::Limit`, whose message names the quantity and the limit ("the number of distinct concepts exceeds the index limit of 2147483648"). A unit test exercises each helper at and one past its boundary without building a large index. `usize` to `u64` and back are checked too, so a 32-bit platform gets an error instead of a truncation.

`Matcher::new` and `InvertedIndex::new` now return `Result<_, IndexError>`, so no path in the library panics on a vocabulary past a limit (see Deviations).

## Term-ID order

The layout keeps the store's term IDs (terms in lexical order), so term IDs are the same as before M4. M4a's (trigram count, text) order is not used: M8a's size runs already give the locality that order was for.

I still checked whether any tie rule depends on term-ID order:
- **Retrieval** returns a set; `retrieve_ids` sorts it.
- **`match_span`** keeps one entry per concept. Among a concept's terms, the winner is the highest similarity, then `MatchEntry::entry_order`, which is a total order on the entry's fields (term text, concept, categories, preferred). Iteration order can't change the winner.
- **The group** is sorted by `entry_order`.
- **`select_best`** sorts groups by score or length with a stable sort over span order, which comes from the text.

No tie depends on term ID, so a future reordering would not change results.

## Tests

**Round trip** ([crates/core/tests/index_file.rs](../../crates/core/tests/index_file.rs), `opened_index_matches_in_memory_path`):
- Built from the synthetic RRF fixtures and from a generated vocabulary: 2 synonyms per concept, some preferred, 1–3 categories, with typo-like edits.
- 14,700 (text, options) cases: all four measures × thresholds 0.5, 0.7 and 1.0 × `best_match` on and off × `ignore_syntax` on and off, plus an `accepted_categories` filter.
- 44,633 match groups compared between `Matcher::new` and `Matcher::open` on the built file, both with validation and trusted. They are equal, offsets included.

**Determinism and golden checksum:** two builds of the same store give byte-identical bodies. The same rows added in different orders give the same layout. The synthetic fixture's body CRC is pinned at `0xFB3E64C5`.

**Damaged and hostile files** (`damaged_and_hostile_files_never_panic`, in-process). All 49 damaged cases fail a validating open. All 49 hostile cases return a value in both modes, with no panic.

The damaged cases:
- an empty file;
- truncations;
- a trailing byte;
- 11 header flips;
- a wrong version;
- 32 seeded body flips.

The hostile cases (CRC recomputed so the checksum passes):
- the same 32 body flips;
- 17 crafted structural cases: offsets past the end, non-monotonic offsets, unsorted grams, out-of-range term, concept and category IDs, invalid UTF-8, runs of the wrong size, and more.

Outcomes:

| Kind | Mode | error at open | error at read | same results | wrong results |
|---|---|---:|---:|---:|---:|
| damaged (49) | validate | 49 | | | |
| damaged (49) | trust | 17 | 16 | 10 | 6 |
| hostile (49) | validate | 46 | | 1 | 2 |
| hostile (49) | trust | 5 | 20 | 12 | 12 |

The three hostile cases that pass validation are resealed bit flips that leave a well-formed layout, for example a different but valid preferred bit. D4 accepts wrong results from such a file. "Trust" here means opening without the full check, as a pointer with a forged record would.

**Swap and files** (`index_file.rs`):
- `rebuild_swaps_and_reload_picks_it_up`: threads keep matching on the old index during a rebuild; `reload` switches to the new one; cleanup keeps only the new and the replaced data files across three builds.
- `builds_never_replace_other_files`: an existing non-pointer file at the output is refused and kept; a failed build leaves no files.
- `validate_once_then_trust`: copied data file, pointer written by `validate_index`, then trusted opens; a damaged copy fails when validated and when opened directly.
- `errors_name_files_and_never_vocabulary`; `sources_and_paths_can_be_anywhere`: absolute and relative paths, Unicode folder names, source names.
- Unit tests in `storage.rs`: swap error mapping with constructed `io::Error` values (including raw OS errors 5, 32 and 1224), strict pointer parsing, build IDs.

**Limits and readers** (`layout.rs`): checked conversions at `u32::MAX` and `2^31`, header string limits, header round trip and the empty index. The search helpers (`binary_search`, galloping `seek`) are tested against the standard library's binary search on a sorted list, from every start position, and stay in range on unsorted data.

**CLI** ([crates/cli/tests/index.rs](../../crates/cli/tests/index.rs)):
- `build`, `info` and `validate` print the same JSON, keys in a fixed order; `validate --pointer` handles a copied data file.
- `match --index` output equals `match --mrconso --mrsty` byte for byte, over five build and match settings including FRA and folding.
- `--index` conflicts with the RRF and build-setting arguments, and `--output` can't be the pointer or the data file.
- `build` refuses to replace a non-pointer file.

**Python** ([tests/python/test_index.py](../../tests/python/test_index.py)), 7 tests:
- open (trusted and validated) equals `from_rrf`, and build settings are stored;
- `reload` before and after a rebuild;
- `validate_index` with a copied data file and `pointer=`;
- error types: `OSError` for missing files, non-pointer targets and missing RRF; `ValueError` for non-index and damaged files, with no vocabulary in messages;
- a child process opens and matches while the parent holds the index open (R2.4);
- GIL release: another thread's loop keeps ticking during a long match, with no gap longer than half the match time.

Every existing M1, M2, M3 and M8a test passes. The randomized retriever equivalence test against `OracleIndex` is unchanged in what it checks; its `InvertedIndex` is now built through the layout.

## Measurements

Release build, single-threaded test runner, warm cache, maintainer's Windows machine. Synthetic vocabularies come from the M8a generator. "Before" is M8a (HEAD) measured in the same session from a copy of HEAD.

**Build, file size and open time.** The vocabulary has two synonyms per concept and one to three categories.

| | 100k | 1M |
|---|---:|---:|
| distinct terms / concepts | 91,251 / 50,000 | 866,320 / 500,000 |
| in-memory build (`Index::from_store`) | 0.26 s | 3.60 s |
| file build (write, flush, validate, swap) | 0.31 s | 3.76 s |
| file size | 10.6 MiB | 96.0 MiB |
| open, validated | 9.2 ms | 61.1 ms |
| open, trusted (first, second) | 0.19 ms, 0.08 ms | 0.19 ms, 0.08 ms |

**Retrieval memory and build** (terms and postings only, the M8a harness's vocabulary):

| | 100k before | 100k after | 1M before | 1M after |
|---|---:|---:|---:|---:|
| retriever build | 0.19 s | 0.19 s | 1.86 s | 1.85 s |
| retriever memory | 12.7 MiB | 8.5 MiB | 109.7 MiB | 75.9 MiB |

The memory "after" is the layout's length, including term text, which M8a's figure didn't count.

**Query time, in-memory path, before and after** (µs per query, 1,000 queries):

| measure | threshold | 100k before p50 / p99 | 100k after p50 / p99 | 1M before p50 / p99 | 1M after p50 / p99 |
|---|---:|---:|---:|---:|---:|
| Jaccard | 0.7 | 6.9 / 30.2 | 7.5 / 26.4 | 25.5 / 148.1 | 26.7 / 147.0 |
| Jaccard | 0.9 | 3.9 / 16.3 | 5.1 / 19.4 | 6.2 / 30.6 | 7.6 / 30.1 |
| Dice | 0.7 | 12.4 / 44.5 | 12.7 / 43.8 | 70.7 / 417.3 | 70.8 / 344.1 |
| Cosine | 0.7 | 13.8 / 67.0 | 14.6 / 55.4 | 80.9 / 459.7 | 80.4 / 395.4 |
| Overlap | 0.7 | 28.9 / 142.1 | 28.9 / 132.0 | 240.4 / 1594.2 | 237.1 / 1193.2 |

Medians are within about 10%, and p99 is equal or better. Jaccard 0.9, the cheapest query, is 1–1.4 µs slower, because the fixed per-query cost (gram lookup by binary search instead of a hash map, bounds-checked reads) matters most there.

Getting here took three changes, all exact:
- Candidate checks gallop forward from the last hit instead of searching each list from the start. This was the largest early gap, about 2.4× in the check phase.
- Each gram's size runs are walked with a forward cursor, because sizes are visited in ascending order, instead of a binary search per (gram, size).
- Lists that are empty for a size are skipped. A size with fewer than τ non-empty lists can't produce a candidate.

**Query time, in memory against an opened file** (µs; the store with concepts):

| measure | threshold | 100k memory p50 / p99 | 100k file p50 / p99 | 1M memory p50 / p99 | 1M file p50 / p99 |
|---|---:|---:|---:|---:|---:|
| Jaccard | 0.7 | 7.3 / 24.7 | 7.2 / 23.4 | 25.5 / 141.7 | 25.3 / 116.7 |
| Jaccard | 0.9 | 4.4 / 14.2 | 4.4 / 12.5 | 6.9 / 28.5 | 6.9 / 28.3 |
| Dice | 0.7 | 12.9 / 52.7 | 13.2 / 55.6 | 69.1 / 331.7 | 66.2 / 344.8 |
| Cosine | 0.7 | 13.8 / 49.9 | 14.3 / 54.7 | 76.3 / 389.5 | 75.6 / 383.6 |
| Overlap | 0.7 | 28.3 / 140.0 | 28.9 / 126.0 | 218.7 / 1087.0 | 222.3 / 1104.7 |

A mapped file and the in-memory layout are the same speed once pages are warm. Cold-cache numbers are out of scope.

**M3.5 rerun** (500 MedMentions documents, 74,259-row vocabulary, QuickUMLS defaults, `target/m35`):

| Step | M8a | M4 |
|---|---:|---:|
| 3: tokenizer-eval, B and two A tokenizers, two runs each | 36.0 s | 34.1 s |
| 4: `match_tokens`, spaCy tokens with and without POS | 11.4 s + 12.2 s | 10.9 s + 11.6 s |

`matches.{b,a-whitespace,a-bert,spacy,spacy-nopos}.json` and the three Rust token files are byte-identical to copies saved before the rerun (`cmp`). `timing.rust.json` was restored from the copy, as in M8a. The `Matcher::new` build for this vocabulary takes 0.26 s, against 0.23 s at HEAD.

## Deviations

From `git diff` against the task:

1. **`Matcher::new` and `InvertedIndex::new` return `Result<_, IndexError>`** instead of `Self`, as the maintainer decided after review. A vocabulary past a limit is an `IndexError::Limit`, never a panic. This is a breaking change for Rust callers. In this repo, the CLI, Python bindings, `match_tokens` example and tests are updated; an existing M1 test (`core_matcher.rs`) needed `.unwrap()` on its two constructor calls. With the maintainer's approval, the same one-line change was made in `tools/tokenizer-eval` (`Matcher::new(...)?`) and `tools/index-eval` (`InvertedIndex::new` in `main.rs` and `tests.rs`); both tools build, pass clippy with `-D warnings` and pass their tests.
2. **New `MatchError::DamagedIndex` variant.** Reads from an index in trust mode can find a damaged layout, and matching must return an error, not a panic. Adding a variant to a public enum is an API change for code that matches exhaustively on `MatchError`.
3. **`validate_index` takes an optional pointer** (Rust `validate_index(path, Option<&Path>)`, Python `validate_index(path, *, pointer=None)`, CLI `validate PATH --pointer PTR`). This is how a copied data file gets validated once (the task left the choice to me). The task's `validate_index(path)` form still works.
4. **The M8a harness in `retrieve.rs` tests was adapted, not left unchanged.** `memory()` now reports the layout's length, and the timing printout no longer counts size runs, because the M8a struct fields it read no longer exist. The tests' `use` line gained `HashMap`. What the tests check is unchanged.
5. **Retriever optimizations beyond a straight port:** galloping `seek`, forward size cursors and skipping empty lists, all described under Measurements. They keep results exact; the oracle equivalence and round-trip tests cover them.
6. **No `fsync` of the folder after the rename.** `std` has no portable folder sync (Windows needs `FILE_FLAG_BACKUP_SEMANTICS`, which `std` doesn't expose). After a power loss, the old pointer may come back; it still names a complete, validated data file, because cleanup keeps the replaced file.
7. **Concurrent builds to the same pointer are not supported.** Each build writes its own data and temporary files (unique names, `create_new`), so files are never corrupted, but the last rename wins, and cleanup may delete the other build's data file before its rename. The documentation says to run one build per pointer at a time.
8. **Tool lockfiles.** Building `tools/tokenizer-eval` and `tools/index-eval` against this core adds its new dependencies to their lockfiles: `memmap2` and `crc32fast` (and their own dependencies) for tokenizer-eval, and two lines for index-eval, which already had `memmap2` and `crc32fast` as its own dependencies. The updated lockfiles are left in place with the tool fixes from Deviations 1.

## Questions

1. **Should `Matcher::new` return `Result`?** **Answered by the maintainer: yes.** Done; see Deviations 1.
2. **Should trust require more than size and body CRC?** A pointer's record matches any data file with the same length and header CRC field. If a body is damaged after validation (a bad disk, a copy that changed bytes but not length), trusted opens don't notice, and reads give wrong results or `DamagedIndex` errors (never a panic). A full CRC on every open costs 61 ms at 1M terms. Recording the file's modification time would catch some cases cheaply, but copies and some file systems change or preserve it unpredictably, so I left it out. **Answered by the maintainer: size and body CRC are enough.**
3. **Should `info` and `validate` print the same JSON?** They do now (`validate` prints after checking). An alternative is for `validate` to print only "ok", or nothing. **Answered by the maintainer: printing the same JSON is fine.**
4. **Version string strictness.** Every release, patch releases included, makes every existing index unopenable until it is rebuilt. That is the strict rule the task asks for, recorded here so R2.10's compatibility rule can take it into account.

## Suggested next steps

- Decide R2.10's compatibility rule. With the version only in the header and the golden body CRC test, a rule like "same layout, same body" is easy to check.
- M5 can build its `Vocabulary` on `Matcher::open`, `reload` and `IndexInfo`. The source name is already stored.
- A cold-cache benchmark of open plus first query on the 1M index would show the cost of page faults on a mapped file, which this task left out.
- If the remaining fixed per-query cost matters (Jaccard 0.9), a small gram-to-position table built lazily on the first query would remove the binary search over grams. I didn't add it: it costs memory per open, and the binary search is not where the time went.
