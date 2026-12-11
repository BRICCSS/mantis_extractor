# Operating a shared index

Give readers a stable **pointer file**, such as `places.smo`. It names the **data file** for one build, for example `places.smo.<build-id>.smod`, and normally records its size and body CRC32. The library reads the pointer and memory-maps the data file. Many processes can open the same build. [Pointer format and mapping code](../../crates/core/src/index/storage.rs)

## Build and replace

1. Build with the CLI (`speed-metal-oxide build --mapping places.toml --output places.smo`) or the corresponding index builder in Rust or Python. The builder creates a data file under a fresh name, flushes it, opens it and checks its checksum and structure. It writes a temporary pointer with the validation record, then renames the pointer into place. [Build and pointer swap](../../crates/core/src/index/storage.rs) · [CLI build example](../examples/geonames/README.md)
2. To update the vocabulary, repeat the build with the same **pointer** as the output. A successful rename publishes the new build. If replacement fails, the builder reports the pointer path and likely cause. The previous pointer continues to select the previous build. The builder retains the immediately preceding data file and attempts to clean up older builds. [Replacement code](../../crates/core/src/index/storage.rs) · [Replacement and retention test](../../crates/core/tests/index_file.rs#L329)
3. Keep every mapped data file immutable for the lifetime of its readers. Even a read-only mapping can see changes made by another program. Overwriting or truncating the file while it is mapped violates Rust's memory-safety assumptions. This also applies to deployment tools that copy files over existing paths. Publish a fresh data file and switch the pointer as the builder does. [Safety contract at the unsafe mapping call](../../crates/core/src/index/storage.rs#L66) · [Test that the builder refuses a data file as its output](../../crates/core/tests/index_file.rs#L406)

## What opening checks

| How the reader opens the index | Checks performed |
| --- | --- |
| Through a pointer whose recorded size and CRC32 match the file size and **header's** body CRC32 | Checks magic, library version, header CRC, body length, section table and counts. Reads remain bounds-checked. A same-size body change can go undetected on this path because opening does not recalculate the body CRC. |
| Through a pointer with a missing or mismatched validation record, directly from a data file, or with `validate=True` in Python | Performs the opening checks, recalculates the body CRC32 and walks the structure, including string offsets and UTF-8, concept links, category IDs and posting-list ordering and bounds. |
| `speed-metal-oxide validate places.smo` | Performs the full check and updates the pointer's validation record if needed. An ordinary open that falls back to a full check leaves recording it to an explicit validation. |

The current reader requires the library version recorded at build time to match its own. To see which data file a pointer selects and inspect its header, use `speed-metal-oxide info places.smo`. To verify a copied data file and create a pointer for later opens, use `speed-metal-oxide validate copy.smod --pointer copy.smo`. CRC32 checks for corruption. Establishing who produced the file requires separate provenance. [Open and validate](../../crates/core/src/index/storage.rs) · [Layout checks](../../crates/core/src/index/layout.rs) · [Validation test](../../crates/core/tests/index_file.rs#L441)

## What each reader sees

Here A and B are successive vocabulary builds made with the same library version. Two independent processes initially open the pointer to A.

| Event | Process 1 | Process 2 | A fresh open through the pointer |
| --- | --- | --- | --- |
| Build B is still being written | A | A | A |
| The pointer swap succeeds | A | A | B |
| Process 1 calls `reload()` successfully | Calls already using A finish on A. Later calls use B. | A, until it reloads or reopens | B |

An extractor takes one snapshot per distinct vocabulary for an entire matching call. Reloading a shared `Vocabulary` changes what subsequent calls see for every source using that object. Separate opens keep their own state. A reload that cannot open the replacement returns an error and leaves the old index available. Reload returns false when the pointer still names the same file, or when the vocabulary was built in memory or opened directly from a data file. [Vocabulary reload](../../crates/core/src/vocabulary.rs) · [Extractor snapshots](../../crates/core/src/extractor.rs) · [Shared-vocabulary reload test](../../crates/core/src/extractor_tests.rs#L932)

Run the lifecycle checks from the repository root. The first changes the concept ID behind the same pointer and compares existing, fresh and reloaded readers. The second uses a disposable copy to exercise both validation paths.

```sh
cargo test -p speed-metal-oxide --test index_file rebuild_swaps_and_reload_picks_it_up -- --exact
cargo test -p speed-metal-oxide --test index_file validate_once_then_trust -- --exact
```
