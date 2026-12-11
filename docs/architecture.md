# Architecture

See the [architecture diagram in the README](../README.md#architecture).

Every vocabulary input goes through one reader in the core: a mapping file (TOML) describes UTF-8 delimited text files and what their columns mean, and the `csv` crate reads them (R9.4–R9.7, D14). RRF files use a built-in mapping, so `Matcher.from_rrf`, `Matcher.from_mapping` and the CLI's `--mrconso` and `--mapping` all call the same code. No source has code of its own; the [GeoNames example](examples/geonames/README.md) shows how to write a mapping. A Rust caller can also supply terms and categories to the builder directly. Each front end converts byte offsets to character offsets in the original document. The planned spaCy component will use the pipeline's token boundaries and return matched spans to the pipeline.

An index can be built once into a file and opened by any number of processes (M4, D4): our own file layout, memory-mapped with `memmap2`. A `Vocabulary` is one index, built in memory or opened from a file. Several vocabularies are matched together by an `Extractor` (M5, D1): each source pairs a vocabulary with its own settings, the text is tokenized and windowed once, and every match carries its source. `Matcher` is the one-source case. See the [milestone plan](plan.md) and [design decisions](decisions.md).
