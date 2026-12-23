# Index format 0 fixture

A committed index of index format 0, the format of the first release (0.1.0). `index.mantis` is the pointer file, and `index.mantis.18f3a8a86b08799c.mantisdata` is the data file it names (6,956 bytes). The vocabulary is synthetic, with made-up concept IDs (D5).

**Never regenerate these files.** They stand for an index a user already has. The test `the_committed_format_0_index_opens_and_matches` in `crates/core/tests/index_file.rs` checks that the current library still opens them and matches with them. When a later library stops reading index format 0, that test must instead expect the "older" error.

## How it was made

On 2026-12-22, by mantis-extractor 0.0.3 before M13 (the CLI built from commit `d1277f3`, rustc 1.100.1), from this folder:

```
mantis-extractor build --mrconso ../synthetic/MRCONSO.RRF --mrsty ../synthetic/MRSTY.RRF --output index.mantis --source-name synthetic
```

The settings were the defaults: language ENG, no lowercasing, no Unicode folding, and the prefix filter on. The synthetic tables had git blob IDs `bb322833` (`MRCONSO.RRF`) and `f86569fd` (`MRSTY.RRF`). The body CRC-32 is `b5fd084f`, the same as the synthetic row for index format 0 in the golden table.
