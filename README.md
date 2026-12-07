# Speed Metal Oxide

[![CI](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/ci.yml)
[![Wheel smoke test](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/wheel.yml/badge.svg?branch=main)](https://github.com/burgersmoke/speed_metal_oxide/actions/workflows/wheel.yml)

Fast concept extraction from text: finding mentions of terms from a vocabulary, such as the UMLS, in unstructured text, including approximate matches where the wording differs from the vocabulary.

Speed Metal Oxide is a new implementation written from scratch. It is largely inspired by QuickUMLS and SimString, and by years of experience using libraries like these for research and operations at the University of Utah and the U.S. Department of Veterans Affairs.

The project is in early development. It is written with help from coding agents, working from the requirements and plans in [docs/](docs/). The maintainer reviews and commits every change.

The [architecture diagram](docs/architecture.md) shows how vocabulary loaders, the Rust matcher, the Python and CLI interfaces, and the planned spaCy component fit together.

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
