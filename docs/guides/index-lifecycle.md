# Operating a shared index

Give readers a stable **pointer file**, such as `places.mantis`. It names the **data file** for one build, for example `places.mantis.<build-id>.mantisdata`, and normally records its size and body CRC32. The library reads the pointer and memory-maps the data file. Many processes can open the same build. [Pointer format and mapping code](../../crates/core/src/index/storage.rs)

## Build and replace

1. Build with the CLI (`mantis-extractor build --mapping places.toml --output places.mantis`) or the corresponding index builder in Rust or Python. The builder creates a data file under a fresh name, flushes it, opens it and checks its checksum and structure. It writes a temporary pointer with the validation record, then renames the pointer into place. [Build and pointer swap](../../crates/core/src/index/storage.rs) · [CLI build example](../examples/geonames/README.md)
2. To update the vocabulary, repeat the build with the same **pointer** as the output. A successful rename publishes the new build. If replacement fails, the builder reports the pointer path and likely cause. The previous pointer continues to select the previous build. The builder retains the immediately preceding data file and attempts to clean up older builds. [Replacement code](../../crates/core/src/index/storage.rs) · [Replacement and retention test](../../crates/core/tests/index_file.rs#L703)
3. Keep every mapped data file immutable for the lifetime of its readers. Even a read-only mapping can see changes made by another program. Overwriting or truncating the file while it is mapped violates Rust's memory-safety assumptions. This also applies to deployment tools that copy files over existing paths. Publish a fresh data file and switch the pointer as the builder does. [Safety contract at the unsafe mapping call](../../crates/core/src/index/storage.rs#L66) · [Test that the builder refuses a data file as its output](../../crates/core/tests/index_file.rs#L780)

## Choose between speed and size

By default an index also stores data for the **prefix filter**, which finds matches several times faster at high thresholds. Leave it out if disk space matters more than speed. **Results are the same either way.**

| English UMLS 2026AB, 8.5 million terms | With the filter (default) | Without it |
| --- | ---: | ---: |
| Index file | 3,486 MiB | 1,988 MiB |
| Build time | 112–148 s | 97–130 s |
| Matching an abstract at Jaccard 0.9 | 1.6 ms | 10 ms |
| Matching an abstract at Jaccard 0.7 | 8 ms | 126 ms |
| Ordinary open | 5 ms | 5 ms |
| Open with full validation | 6.4–7.5 s | 1.4 s |

| Where you build | To leave the filter out |
| --- | --- |
| Command line | `mantis-extractor build --no-prefix-filter …` (also `match`, when it reads the vocabulary files itself) |
| Python | `prefix_filter=False` on `build_index`, `build_index_from_mapping`, `from_rrf` or `from_mapping` |
| TOML config | `prefix_filter = false` on an `rrf` or `mapping` source |
| spaCy component | `"prefix_filter": False` on a source given as RRF files |
| Rust | `IndexOptions { prefix_filter: false }` with `build_index_with`, `Matcher::new_with` or `Vocabulary::new_with` |

- **Turn it off** when you match only with Overlap or below the [thresholds the filter serves](choosing-a-threshold.md#thresholds-the-prefix-filter-serves). It would take up space and never be used.
- **Expect a smaller gain** when matched terms belong to very many concepts, because building the results then takes most of the time.
- **To switch, rebuild the index.** An opened index always uses what its file holds, so there is no option when matching. `mantis-extractor info places.mantis` shows `prefix_filter`.

Build times are ranges because the same build took longer on some days than on others. The measurements are in the [M11 notes](../notes/M11-prefix-filter.md#part-b-the-core) and the [benchmark results](../../tools/retrieval-eval/results/m11.md).

## What opening checks

| How the reader opens the index | Checks performed |
| --- | --- |
| Through a pointer whose recorded size and CRC32 match the file size and **header's** body CRC32 | Checks magic, index format, header CRC, body length, section table and counts. Reads remain bounds-checked. A same-size body change can go undetected on this path because opening does not recalculate the body CRC. |
| Through a pointer with a missing or mismatched validation record, directly from a data file, or with `validate=True` in Python | Performs the opening checks, recalculates the body CRC32 and walks the structure, including string offsets and UTF-8, concept links, category IDs, posting-list ordering and bounds, and the prefix filter's data. |
| `mantis-extractor validate places.mantis` | Performs the full check and updates the pointer's validation record if needed. An ordinary open that falls back to a full check leaves recording it to an explicit validation. |

Every way of opening checks the index format first, and refuses one this library doesn't read, before reading anything else. The library version recorded at build time is only information: `info` shows it as `library_version`, and opening never compares it. To see which data file a pointer selects and inspect its header, use `mantis-extractor info places.mantis`. To verify a copied data file and create a pointer for later opens, use `mantis-extractor validate copy.mantisdata --pointer copy.mantis`. CRC32 checks for corruption. Establishing who produced the file requires separate provenance. [Open and validate](../../crates/core/src/index/storage.rs) · [Layout checks](../../crates/core/src/index/layout.rs) · [Validation test](../../crates/core/tests/index_file.rs#L815)

## When do I need to rebuild?

Only when the library you upgrade to doesn't read your index's format. Each index records an **index format**, a whole number separate from the library's version: `mantis-extractor info places.mantis` shows it as `format_version`, and `mantis-extractor --version` shows the format a library writes. A library reads a range of formats, so most upgrades, patch and minor releases alike, open existing indexes as they are. The format goes up only when a change would make an existing index fail to open or give different matches, such as a change to the layout, to how terms are normalized or to how grams are generated. Changes to matching, scoring, tokenizing input text, the interfaces or speed leave it alone. If the format isn't readable, opening fails with a message that names both formats and says whether to rebuild the index or to upgrade Mantis Extractor. The [README](../../README.md#index-file-format) lists which formats each version reads.

Rust programs that depend on the `mantis-extractor` crate are a special case. They resolve the Unicode crates behind normalization themselves, and the Rust toolchain they use brings its own Unicode tables. An index shared between programs should be opened by a build of the same release that built it, or rebuilt by the program that opens it.

## What each reader sees

Here A and B are successive vocabulary builds made with the same library version. Two independent processes initially open the pointer to A.

| Event | Process 1 | Process 2 | A fresh open through the pointer |
| --- | --- | --- | --- |
| Build B is still being written | A | A | A |
| The pointer swap succeeds | A | A | B |
| Process 1 calls `reload()` successfully | Calls already using A finish on A. Later calls use B. | A, until it reloads or reopens | B |

An extractor takes one snapshot per distinct vocabulary for an entire matching call. Reloading a shared `Vocabulary` changes what subsequent calls see for every source using that object. Separate opens keep their own state. A reload that cannot open the replacement returns an error and leaves the old index available. Reload returns false when the pointer still names the same file, or when the vocabulary was built in memory or opened directly from a data file. [Vocabulary reload](../../crates/core/src/vocabulary.rs) · [Extractor snapshots](../../crates/core/src/extractor.rs) · [Shared-vocabulary reload test](../../crates/core/src/extractor_tests.rs#L933)

Run the lifecycle checks from the repository root. The first changes the concept ID behind the same pointer and compares existing, fresh and reloaded readers. The second uses a disposable copy to exercise both validation paths.

```sh
cargo test -p mantis-extractor --test index_file rebuild_swaps_and_reload_picks_it_up -- --exact
cargo test -p mantis-extractor --test index_file validate_once_then_trust -- --exact
```
