# M4a: Evidence for the index format decision (D4)

**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:** [AGENTS.md](../../AGENTS.md), [decisions.md](../decisions.md) (D1, D4, D5, D12), [requirements.md](../requirements.md) (R1, R2, R5, R12), and the core's `retrieve.rs` and `store.rs`.

## Goal

D4 is open. Measure the realistic options for an on-disk index so the maintainer can decide. **Do not decide, and do not change the core.** The result is numbers, examples and a plain list of trade-offs.

## What an index must hold

For one source (D1: one extractor holds several sources, each with its own index file):
- the normalized terms, each linked to concepts (concept ID, preferred flag) and the concepts' categories;
- an inverted index from character trigram (QuickUMLS/SimString style, with the multiset and padding rules in reference §2) to the list of term IDs, as `InvertedIndex` does in memory now;
- a header: format version, library version (R2.10), build options, source name, checksum.

## Requirements the format must meet

Several processes can open the same file (R2.4). Portable across operating systems and CPU architectures (R2.6). Rebuilt only, never updated in place; a rebuild writes a new file and swaps it in (R2.9, R2.11). Pure Rust, no C or C++ (R1.1). Opening a damaged or hostile file returns an error and never panics or reads out of bounds (R12). No input text in errors (R12.2).

## Candidates

Evaluate at least these, each in the simplest viable layout:
1. **Memory-mapped custom layout** with `memmap2`: flat arrays plus offsets, hand-written, validated on open.
2. **`fst`** (finite state transducer) for the term to ID map, with postings in a mapped array.
3. **Zero-copy serialization** with `rkyv` (with and without full validation on open).
4. **Simple serialization** with `postcard` or `bincode`, loaded fully into memory.
5. **An embedded pure-Rust database** (for example `redb`).

If a crate has C dependencies or an unsuitable license, record that and skip it. You may add one more candidate if you have a reason; say why.

## Constraints

- Everything lives in a standalone tool crate `tools/index-eval/` with its own `Cargo.toml` and `Cargo.lock`, not a workspace member, and not in wheels, the sdist or published crates. If keeping it out of the workspace needs a workspace `Cargo.toml` change (such as an `exclude`), make that single change and report it.
- No changes to `crates/core`, `crates/python`, `crates/cli`, `python/` or the docs listed in AGENTS.md. You may depend on the `speed-metal-oxide` core crate by path to reuse its normalization and `InvertedIndex` for correctness checks.
- Dependencies are allowed in the tool crate only. Record each with version and license.
- **Data (D5):** nothing from UMLS goes in the repo. Use a generated synthetic vocabulary at several sizes (for example 100 thousand, 1 million and 10 million terms), with realistic length and word-count distributions (document your generator and its distributions). The maintainer has a UMLS license and may run a local-only measurement on the real English Metathesaurus later; make the tool accept an RRF pair path for that, and write reports so they contain only aggregate numbers (sizes, timings), never terms. Don't commit data or indexes.
- Network access is not needed.

## Measurements

For each candidate and each size, on the same machine, report:
1. **Build:** time and peak memory to write the file; file size.
2. **Open:** time to open cold (after the file is evicted from the OS cache, or say if you can't evict it) and warm; resident memory right after opening; time and memory for a validating open versus a trusting open, if both exist.
3. **Query:** CPMerge-style candidate retrieval for a fixed list of queries: exact terms, one-character typos and short two-word strings. Report median and 99th-percentile latency and queries per second at thresholds 0.7 and 0.9 with Jaccard. Check that the results equal the in-memory `InvertedIndex` results for every query.
4. **Sharing:** open the same file from two or more processes at once and report total resident and shared memory.
5. **Several sources:** open three indexes of different sizes in one process and report memory.
6. **Rebuild and swap on Windows and the other available OS:** with the file open (mapped) in a reader, build a new file and replace the old one. State what happens on this machine (Windows) and propose, as a description only, how a running process could pick up the new file. Test at least: rename over an open mapped file; write to a new path and switch readers; a versioned file name with a small pointer file.
7. **Robustness:** feed each format a truncated file, a file with a wrong version, a flipped byte in the header and in the middle, and a file with offsets pointing past the end. Report whether each candidate returns an error, panics, reads out of bounds, or silently returns wrong results. Run the tests under a debug build, and run Miri on the pure-Rust parts if it is practical.
8. **Portability:** note endianness, alignment and pointer-width assumptions of each layout, and whether a file built on one OS or architecture is valid on another. A test that reads a committed small sample file built on this machine is enough here; say what you could not test.

## Deliverables

- The tool crate with a README of commands that reproduce every number from a clean checkout, and its own tests (`cargo test` in that crate).
- `docs/notes/M4a-index-format-evidence.md`: **Summary** (one table: candidates against the measurements above), **Per-candidate notes** (strengths, risks, code size), **Windows rebuild and swap findings**, **Robustness findings**, **Fit with the retrievers** (whether each layout suits CPMerge and a Faerie-style retriever, which also needs positions or sorted lists; M8 may support both), **Fit with several sources**, **Deviations** (check `git diff` against this file), **Dependencies and versions**, **Questions**, **Suggested next steps**. State facts and numbers; leave the decision to the maintainer.

## Done when

The nine commands in AGENTS.md pass from the repo root, the tool crate's own tests pass, and the notes file exists. Then stop. Don't start M4.
