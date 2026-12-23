# Changelog

## 0.1.0 (2026-12-22)

The first release on PyPI.

Mantis Extractor finds mentions of vocabulary terms, such as UMLS concepts, in unstructured text, including approximate matches. It is a new implementation in Rust, inspired by QuickUMLS and SimString, with prefix filtering from the research on similarity joins.

- **Install:** `pip install mantis-extractor`, or `pip install "mantis-extractor[spacy]"` for the spaCy component. Prebuilt wheels for Python 3.11 and later on Windows x64, macOS on Apple silicon, and Linux x86_64 and aarch64 (glibc 2.28 or later). Each wheel and the sdist has a build provenance attestation.
- **Python:** `Matcher` matches one vocabulary and `Extractor` matches several with one pass over the text. Build them in memory or from an index file.
- **spaCy:** the `mantis_extractor` pipeline component. Matches go to a span group by default (`result_type="group"`), or to `doc.ents` with `result_type="ents"`.
- **Any vocabulary:** UTF-8 delimited text files (CSV, TSV, pipe-separated and others), described by a TOML mapping file. UMLS and RxNorm RRF files use a built-in mapping.
- **Index files:** memory-mapped and shared by any number of processes, and portable between Windows, Linux and macOS. A rebuild swaps in a new index, and running processes pick it up with `reload`. This release reads and writes index format 0, like the pre-release builds from 0.0.3 on, so their indexes open without a rebuild. A later version needs a rebuild only if it changes the index format.
- **Similarity:** Jaccard (the default), Dice, cosine and overlap.
- **Command-line tool:** `build`, `match`, `validate` and `info`. It isn't on PyPI; install it from a clone with `cargo install --path crates/cli`.
- **Rust library:** the [`mantis-extractor`](https://crates.io/crates/mantis-extractor) crate.

### Differences from QuickUMLS

- **The default Jaccard threshold is 0.9**, not 0.7. Lower thresholds let in many false positives. Set 0.7 to match QuickUMLS. See [Choosing a threshold](https://github.com/BRICCSS/mantis_extractor/blob/main/docs/guides/choosing-a-threshold.md).
- The spaCy component puts matches in a span group by default, not in `doc.ents`.
- The [spaCy migration guide](https://github.com/BRICCSS/mantis_extractor/blob/main/docs/guides/migrating-from-medspacy-quickumls.md) shows how to carry over a medspaCy QuickUMLS pipeline's settings, and how and why matches can differ.
