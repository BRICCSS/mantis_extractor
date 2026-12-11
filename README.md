# Speed Metal Oxide

[![CI](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/ci.yml)
[![Wheel smoke test](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/wheel.yml/badge.svg?branch=main)](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/wheel.yml)

Fast concept extraction from text: finding mentions of terms from a vocabulary, such as the UMLS, in unstructured text, including approximate matches where the wording differs from the vocabulary.

Speed Metal Oxide is a new implementation written from scratch. It is largely inspired by QuickUMLS and SimString, and by years of experience using libraries like these for research and operations at the University of Utah and the U.S. Department of Veterans Affairs.

The project is in early development. It is written with help from coding agents, working from the requirements and plans in [docs/](docs/). The maintainer reviews and commits every change.

## Architecture

A `Vocabulary` is one index, built in memory from delimited text files or opened from an index file that any number of processes can share. An `Extractor` matches several vocabularies at once: each source pairs a vocabulary with its own settings, the text is tokenized and windowed once, and every match carries its source. `Matcher` is the one-source case. The Rust CLI and the Python package call the same Rust code. Solid arrows show the implemented paths. Dotted arrows show planned integrations.

```mermaid
flowchart TD
    subgraph inputs["Vocabulary inputs"]
        umls["UMLS or RxNorm RRF · MRCONSO and MRSTY"]
        delimited["Other UTF-8 delimited text · CSV, TSV, pipe-separated"]
        mappingfile["Mapping file · TOML written by the user"]
        delimited --- mappingfile
    end

    subgraph clients["Entry points"]
        cli["Rust CLI · crates/cli · match, match --config, build, validate, info"]
        api["Python API · python/speed_metal_oxide"]
        spacy["spaCy / medspaCy component · M6"]
        ext["PyO3 extension · crates/python"]
        api -->|"re-exports Matcher, Vocabulary, Source, Extractor, ConceptMatch, build_index, build_index_from_mapping"| ext
        spacy -.->|"Doc tokens, offsets and annotations"| ext
    end

    subgraph core["Rust library · crates/core"]
        mapping["Mapping reader · csv crate · RRF is a built-in mapping"]
        builder["ConceptStoreBuilder"]
        store["ConceptStore"]
        file["Index file · pointer and memory-mapped data file"]
        vocab["Vocabulary · one index, in memory or opened, reloadable"]
        tokenizer["SimpleTokenizer"]
        extractor["Extractor · spans once, then per source: CPMerge retrieval, rescoring, grouping, overlap resolution"]
        matcher["Matcher · one-source extractor, options per call"]
        mapping -->|"terms, IDs, preferred flags and categories"| builder
        builder --> store
        store -->|"build_index"| file
        store -->|"in memory"| vocab
        file -->|"open"| vocab
        vocab -->|"one per source, shared"| extractor
        vocab --> matcher
        matcher -->|"runs as"| extractor
        tokenizer -->|"tokens with UTF-8 byte offsets"| extractor
    end

    umls --> mapping
    mappingfile --> mapping
    cli --> mapping
    cli --> file
    cli -->|"match_text"| extractor
    ext --> mapping
    ext --> file
    ext -->|"match_text"| extractor
    ext -.->|"match_tokens via planned binding"| extractor
    extractor -->|"match groups tagged with their source"| output["CLI JSONL or Python ConceptMatch groups · character offsets"]
```

## Using your own vocabulary

Every vocabulary is read the same way: UTF-8 delimited text files (CSV, TSV, pipe-separated and others) described by a mapping file you write in TOML, which says what each column means. UMLS and RxNorm RRF files use a built-in mapping (`--mrconso` and `--mrsty`). The worked example in [docs/examples/geonames/](docs/examples/geonames/) builds a vocabulary of place names step by step, from the command line, a config file and Python.

With the GeoNames `cities500` index already open and warmed up, Speed Metal Oxide processed **240–289 documents per second** across three corpora at Jaccard 1.0 on one Python thread. [Benchmark results](tools/geonames/results/benchmark.md#matching-r54-r73)

## Migrating from QuickUMLS

The [spaCy migration guide](docs/guides/migrating-from-medspacy-quickumls.md) includes a standalone place-name example and shows how to switch from medspaCy's QuickUMLS component, carry over settings, and interpret changes in matches.

## Accuracy on MedMentions

Exact-match F1 (span and concept both correct) on the MedMentions st21pv test split:

| System | Tokens | Additional modeling | Trained on MedMentions | UMLS | F1 | Speed vs QuickUMLS |
|---|---|---|---|---|---:|---:|
| QuickUMLS (our benchmark) | spaCy | none | no | 2026AB | 27.8 | 1× |
| Speed Metal Oxide (our benchmark) | spaCy, same as QuickUMLS | none | no | 2026AB | 27.8 | 5.3× |
| Speed Metal Oxide (our benchmark) | built-in Rust tokenizer | none | no | 2026AB | 23.0 | 3.3× |
| QuickUMLS (published) | spaCy (inside QuickUMLS) | none | no | 2017AA | 21.30 | |
| TaggerOne (MedMentions paper) | not stated | semi-Markov model | yes | 2017AA | 45.3 | |
| Best published trained model | CoreNLP | BioBERT linker | yes | 2017AA | 57.0 | |

Our rows: Jaccard 1.0, every English source in the index.

- **Same tokens, same accuracy.** Given spaCy's tokens, the two engines are within 0.1 F1 at every threshold, index and annotation set we tried, and Speed Metal Oxide is 3 to 5 times faster. Its built-in tokenizer makes more predictions at similar recall, so its F1 is 2.5 to 4.8 points lower.
- **Not directly comparable with published rows.** We deliberately use a current UMLS release, with the gold concepts mapped forward from 2017AA, and our own settings.

- Results and how to reproduce them: [medmentions-umls-2026AB.md](tools/accuracy/results/medmentions-umls-2026AB.md)
- Published results, with their caveats: [medmentions-published.md](tools/accuracy/results/medmentions-published.md)

## Index file format

Indexes are saved as files (milestone M4, `build_index` in Python, `speed-metal-oxide build` in the CLI). They use our own simple layout and are read through memory mapping with the [`memmap2`](https://crates.io/crates/memmap2) crate, so several processes share one index without each loading a private copy. A rebuild writes a new data file and swaps a small pointer file; running processes pick it up with `reload`. The layout is described in [docs/notes/M4-index-format.md](docs/notes/M4-index-format.md).

The full decision is D4 in [docs/decisions.md](docs/decisions.md#d4-index-file-format-and-rust-crates). The measurements are in [docs/notes/M4a-index-format-evidence.md](docs/notes/M4a-index-format-evidence.md).

Why `memmap2`:

- **Adoption in other projects.** Polars, ripgrep and gitoxide all depend on `memmap2`. As of December 2026 it has about 476 million downloads on crates.io and 2,838 crates that depend on it. Its GitHub repository has fewer stars (668) than rkyv's (4,411) or redb's (5,119), but downloads and dependents show better how much software relies on it.
- **Speed and resources.** We tested every candidate on a synthetic vocabulary of about 8.3 million terms.
  - A memory-mapped index used about 5 MB of private memory per process.
  - postcard loads the whole index into each process's memory: about 3.3 GB per process.
  - redb answered queries about 20 times slower and kept a private cache of 1.3–1.7 GB per process.
  - Both were eliminated on these results.
- **Maintenance.** rkyv is still before version 1.0, so its file format can change between releases. fst is mature, but has had no recent release, and it saved almost nothing on our index in testing.

Limits: IDs are stored as 32-bit integers to halve the memory they use.

- One index holds at most 4,294,967,295 distinct normalized terms. Our largest test vocabulary used about 0.2% of this limit.
- One index holds at most 2,147,483,648 distinct concepts, because one bit of each concept ID records whether the term is preferred.

Building a larger index fails with an error.

## Development

Requirements:

- Rust via [rustup](https://rustup.rs) (on Windows: `winget install Rustlang.Rustup`). The pinned toolchain in `rust-toolchain.toml`, with rustfmt and clippy, installs automatically on first use. On Windows, the MSVC toolchain also needs the Visual Studio C++ Build Tools.
- [uv](https://docs.astral.sh/uv/) for Python 3.11 or later.

Setup and checks, from the repo root:

```
uv sync                # creates .venv and builds the Rust extension into it
cargo test --workspace --exclude speed-metal-oxide-python
uv run pytest
```

Run `uv sync` again after changing Rust code that the Python package uses. The full list of checks that must pass is in [AGENTS.md](AGENTS.md#commands).

## Inspiration and credits

### QuickUMLS

- Original repository: <https://github.com/Georgetown-IR-Lab/QuickUMLS>
- Paper: Luca Soldaini and Nazli Goharian. "QuickUMLS: a fast, unsupervised approach for medical concept extraction." MedIR Workshop at SIGIR 2016. [PDF](http://ir.cs.georgetown.edu/downloads/quickumls.pdf)
- medspaCy fork: <https://github.com/medspacy/QuickUMLS>

### SimString

- Original repository: <https://github.com/chokkan/simstring>
- Paper: Naoaki Okazaki and Jun'ichi Tsujii. 2010. "Simple and Efficient Algorithm for Approximate Dictionary Matching." In *Proceedings of the 23rd International Conference on Computational Linguistics (COLING 2010)*, pages 851–859, Beijing, China. <https://aclanthology.org/C10-1096/>

## License

MIT. See [LICENSE](LICENSE).
