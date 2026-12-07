# Speed Metal Oxide

[![CI](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/ci.yml)
[![Wheel smoke test](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/wheel.yml/badge.svg?branch=main)](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/wheel.yml)

Fast concept extraction from text: finding mentions of terms from a vocabulary, such as the UMLS, in unstructured text, including approximate matches where the wording differs from the vocabulary.

Speed Metal Oxide is a new implementation written from scratch. It is largely inspired by QuickUMLS and SimString, and by years of experience using libraries like these for research and operations at the University of Utah and the U.S. Department of Veterans Affairs.

The project is in early development. It is written with help from coding agents, working from the requirements and plans in [docs/](docs/). The maintainer reviews and commits every change.

## Architecture

Speed Metal Oxide builds a matcher for one vocabulary in memory. The Rust CLI and Python package call the same Rust matcher. Solid arrows show the implemented paths. Dotted arrows show planned integrations.

```mermaid
flowchart TD
    subgraph sources["Vocabulary sources"]
        umls["UMLS RRF · MRCONSO and MRSTY"]
        geonames["GeoNames TSV · M9 target"]
        skos["SKOS / AGROVOC · later"]
    end

    subgraph clients["Entry points"]
        cli["Rust CLI · crates/cli"]
        api["Python API · python/speed_metal_oxide"]
        spacy["spaCy / medspaCy component · M6"]
        ext["PyO3 extension · crates/python"]
        api -->|"re-exports Matcher and ConceptMatch"| ext
        spacy -.->|"Doc tokens, offsets and annotations"| ext
    end

    subgraph core["Rust library · crates/core"]
        rrf["RRF loader"]
        builder["ConceptStoreBuilder"]
        store["ConceptStore"]
        index["InvertedIndex"]
        tokenizer["SimpleTokenizer"]
        matcher["Matcher · span generation, retrieval, rescoring and grouping"]
        rrf -->|"terms, IDs, preferred flags and categories"| builder
        builder --> store
        store -->|"normalized terms"| index
        store -->|"concepts and categories"| matcher
        index -->|"candidate term IDs"| matcher
        tokenizer -->|"tokens with UTF-8 byte offsets"| matcher
    end

    umls --> rrf
    geonames -.->|"planned loader"| builder
    skos -.->|"planned loader"| builder
    cli -->|"match_text"| tokenizer
    ext -->|"match_text"| tokenizer
    ext -.->|"match_tokens via planned binding"| matcher
    matcher -->|"match groups"| output["CLI JSONL or Python ConceptMatch groups · character offsets"]
```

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
