# index-eval: evidence for the index format decision (D4)

This standalone crate measures candidate on-disk formats for a Speed Metal Oxide index. It is an analysis tool, not part of the product: it is not a member of the repository's Cargo workspace (its `Cargo.toml` has its own empty `[workspace]` table), and it is not included in wheels, the sdist or published crates. Task: [docs/tasks/M4a-index-format-evidence.md](../../docs/tasks/M4a-index-format-evidence.md). Findings: [docs/notes/M4a-index-format-evidence.md](../../docs/notes/M4a-index-format-evidence.md). The reports from that run are in [results/](results/); they contain aggregate numbers only.

## What is compared

Every candidate stores the same logical index (`src/model.rs`), so differences come from the container:

- normalized terms, their concepts (ID, preferred flag) and the concepts' categories;
- an inverted index from retrieval trigram (SimString rules, reference §2) to term IDs;
- metadata: format version, library version, build options, source name; plus a CRC-32 of the body for the formats that have our own header.

Term IDs are assigned in (trigram multiset size, term text) order, so each posting list, sorted by ID, is also sorted by term size. Retrieval (`model::retrieve`) is an exact CPMerge-style algorithm (Okazaki and Tsujii 2010) that runs unchanged over every format through the `IndexView` trait, and is checked against the core's in-memory `InvertedIndex`.

| Name | Candidate | Open |
|---|---|---|
| `custom-mmap` | Hand-written layout: 64-byte header, section table, little-endian `u32` arrays and string blobs; `memmap2` | Mapped; every read bounds-checked |
| `fst-mmap` | The same, with the gram dictionary stored as an `fst` map instead of a sorted string blob | Mapped |
| `rkyv-mmap` | `rkyv` 0.8 archive of the model struct (default format: little-endian, aligned, 32-bit relative pointers) | Mapped, zero-copy |
| `postcard` | `postcard` serialization of the model struct | Read and deserialized into owned arrays |
| `redb` | Tables in the embedded pure-Rust database `redb`, opened with `ReadOnlyDatabase` | redb's own file I/O and page cache |

Each format has a **validating** and a **trusting** open; `index-eval` prints what each means in every report.

## Commands

Run from this directory. All output paths below are inside the git-ignored `work/` folder unless you choose otherwise.

```
cargo test                    # correctness: CPMerge = core InvertedIndex, round trips, samples
cargo build --release

# Size, build, open, query, sharing and several-source measurements
# (about 2.5 hours with the 10M size; retrieval is untuned and dominates)
target/release/index-eval bench --sizes 100000,1000000,10000000 --work work --out results

# Damaged and hostile files, in a debug build so overflow and debug assertions are on
cargo build
target/debug/index-eval robust --work work --out results

# Rebuild and swap while an index is open
target/release/index-eval swap --work work --out results

# The rkyv candidate with 64-bit relative pointers (the default 32-bit build cannot hold
# archives over 2 GiB); a separate target dir keeps both builds. --reuse skips builds that exist.
cargo build --release --features rkyv64 --target-dir target/rkyv64
target/rkyv64/release/index-eval bench --sizes 100000,1000000,10000000 --formats rkyv64-mmap --name bench-rkyv64 --reuse --work work --out results
cargo build --features rkyv64 --target-dir target/rkyv64
target/rkyv64/debug/index-eval robust --work work/rk64 --out work/out-rkyv64     # copied to results/robust-rkyv64.*
target/rkyv64/release/index-eval swap --work work/rk64 --out work/out-rkyv64     # copied to results/swap-rkyv64.*

# Regenerate the committed portability samples (only if the layouts change)
target/release/index-eval sample --out tests/fixtures
```

Single steps are available as subcommands (`build`, `query`, `verify`, `hold`, `multi`, `robust-case`); `bench` runs them as child processes so each measurement starts from a fresh process.

### A local run on a real vocabulary

The maintainer can measure a licensed vocabulary without committing any of it:

```
target/release/index-eval bench --rrf C:/path/MRCONSO.RRF,C:/path/MRSTY.RRF --work D:/outside-the-repo/index-eval --out D:/outside-the-repo/index-eval/out
```

The reports (`bench-rrf.md`, `bench-rrf.json`) contain only counts, sizes and timings. The work folder also holds the index files and `queries.json`, which contain vocabulary strings, so keep it outside the repository. The RRF loader is the core's `load_rrf_files` with `lowercase = true`.

## Synthetic vocabulary

`src/synth.rs` generates vocabularies deterministically from a seed (SplitMix64; default seed 42):

- pseudo-words from syllables (41 onsets, 15 vowels, 18 codas; 1-4 syllables), in a lexicon of up to 300,000 words sampled with Zipf (s = 1) frequencies;
- words per term: 1: 12%, 2: 22%, 3: 20%, 4: 15%, 5: 10%, 6: 7%, 7: 5%, 8: 3%, 9-12: 4%, 13-25: 2%;
- about 4% numbers and units, 3% hyphenated pairs, 2% parenthesized words, 3% trailing commas, 1% words with a non-ASCII letter (Latin, Greek, CJK);
- terms per concept: geometric with mean 2.5 (cap 30), the first preferred, 40% of the others variants of the first;
- one or two categories per concept from 127 made-up names (`K001`-`K127`); concept IDs `SYN` + number.

The query set (`synth::queries`) has 300 exact terms, 300 one-character typos (substitution, deletion, transposition or insertion) and 300 two-word strings built from words of two random terms.

## Limits of these measurements

- One machine, one run; timings are indicative.
- The OS file cache is not evicted (that needs administrator tools on Windows), so "open" means the first open in a fresh process with the file probably cached.
- The synthetic vocabulary's trigram statistics differ from a real clinical vocabulary; the `--rrf` run answers that.
- Retrieval is a reference implementation of CPMerge, not tuned (M8 tunes it). It is identical across formats, so the comparison between formats is fair, but absolute speed will change.
- Only Windows was available. The memory code has a Linux path but was not run there.
