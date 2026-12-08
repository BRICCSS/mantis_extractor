# Architecture

See the [architecture diagram in the README](../README.md#architecture).

`Matcher.from_rrf` and the CLI's `match` subcommand both call the Rust RRF loader. A Rust caller can also supply terms and categories to the builder directly. Each front end converts byte offsets to character offsets in the original document. The planned spaCy component will use the pipeline's token boundaries and return matched spans to the pipeline.

Index persistence is planned for M4. The index format is decided (D4): our own file layout, memory-mapped with `memmap2`. Several sources are used together in one extractor (D1). The details of that design are open until M5. See the [milestone plan](plan.md) and [design decisions](decisions.md).
