# Mantis Extractor

[![CI](https://github.com/BRICCSS/mantis_extractor/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/BRICCSS/mantis_extractor/actions/workflows/ci.yml)
[![Wheel smoke test](https://github.com/BRICCSS/mantis_extractor/actions/workflows/wheel.yml/badge.svg?branch=main)](https://github.com/BRICCSS/mantis_extractor/actions/workflows/wheel.yml)
[![Release wheels](https://github.com/BRICCSS/mantis_extractor/actions/workflows/release.yml/badge.svg?event=push)](https://github.com/BRICCSS/mantis_extractor/actions/workflows/release.yml)

Fast concept extraction from text: finding mentions of terms from a vocabulary, such as the UMLS, in unstructured text, including approximate matches where the wording differs from the vocabulary.

Fast like speed metal, with a pure-Rust backend:

- Same extraction accuracy as QuickUMLS, but [22x to 66x faster](tools/threshold-speed/results/m11/summary.md) across a variety of corpora
- 26 minutes for all 2.65M MIMIC-IV notes on one desktop (versus an estimated 15 hours)
- [About 10x faster index builds, at about three quarters of the disk size](tools/retrieval-eval/results/umls-2026AB-build.md)
- Memory-mapped index that loads in milliseconds and is shared across threads and processes, with no per-worker copies
- Generally more memory safe and efficient

Mantis Extractor is a new implementation written in Rust and Python from scratch and experience. It is largely inspired by QuickUMLS and SimString, and by years of experience using libraries like these for research and operations at the University of Utah and the U.S. Department of Veterans Affairs.

The project is in early development. It is written with help from coding agents, working from the requirements and plans in [docs/](docs/). The maintainer reviews and commits every change.

## Installing before the PyPI release

Mantis Extractor isn't on PyPI yet. Each [GitHub release](https://github.com/BRICCSS/mantis_extractor/releases) has prebuilt wheels for Python 3.11 and later, so installing needs no compiler, no Rust and no admin rights. Python itself can be a per-user install: the python.org installer with "Install for me only", or `uv python install 3.12`.

Pick the wheel for your platform from the release's files:

| Platform | Wheel name ends with |
|---|---|
| Windows x64 | `win_amd64.whl` |
| macOS, Apple silicon | `macosx_11_0_arm64.whl` |
| Linux x86_64 (glibc 2.28 or later: RHEL 8, Ubuntu 20.04, Debian 11 and newer) | `manylinux_2_28_x86_64.whl` |
| Linux aarch64 (same glibc) | `manylinux_2_28_aarch64.whl` |

While the repository is private, pip can't sign in to GitHub, even on a machine where you are signed in to GitHub in a browser, so download the wheel first and then install the file:

1. In a browser, sign in to GitHub and open the [releases page](https://github.com/BRICCSS/mantis_extractor/releases).
2. Under the release you want, expand **Assets** and click the wheel for your platform. It downloads to your Downloads folder.
3. Install the downloaded file into a virtual environment, giving pip its full path:

```
python -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install "%USERPROFILE%\Downloads\mantis_extractor-<version>-cp311-abi3-win_amd64.whl"
pip install "%USERPROFILE%\Downloads\mantis_extractor-<version>-cp311-abi3-win_amd64.whl[spacy]"   # with the spaCy component
```

On macOS and Linux the path is `~/Downloads/<wheel file name>`. In PowerShell, write `$env:USERPROFILE` in place of `%USERPROFILE%`. With the GitHub CLI installed, `gh release download <tag> -R BRICCSS/mantis_extractor -p "*win_amd64.whl"` downloads the wheel in place of steps 1 and 2.

Once the repository is public, `pip install <URL of the wheel>` works in one step; the release notes list each URL. The release's `.tar.gz` is the source distribution: building it needs a Rust toolchain (and the MSVC Build Tools on Windows), so use a wheel.

## Quick example

Build a two-term vocabulary in memory and match it against a sentence:

```python
from pathlib import Path

from mantis_extractor import Matcher

# A tiny vocabulary: one CSV of terms, and a mapping file that says what its columns mean.
Path("terms.csv").write_text("id,term\nC9000001,heart attack\nC9000002,high blood pressure\n")
Path("terms.toml").write_text("""
[[file]]
path = "terms.csv"
delimiter = ","
header = true
quoting = false
id = "id"
terms = [{ column = "term" }]
""")

matcher = Matcher.from_mapping("terms.toml", lowercase=True)
for group in matcher.match("Patient had a Heart Attack and high blood pressure."):
    print(group[0].text, group[0].concept_id, group[0].similarity)
```

```
high blood pressure C9000002 1.0
Heart Attack C9000001 1.0
```

Each group is one span of text, with its best concept first; groups come ranked by similarity, not by position. For a UMLS vocabulary, use `Matcher.from_rrf(mrconso, mrsty)` instead.

### In a spaCy pipeline

Install the wheel with the `[spacy]` extra. The spaCy component opens an index file, so save the same vocabulary as one first:

```python
from pathlib import Path

import spacy

from mantis_extractor import build_index_from_mapping

# The same tiny vocabulary, saved as an index file that the spaCy component opens.
Path("terms.csv").write_text("id,term\nC9000001,heart attack\nC9000002,high blood pressure\n")
Path("terms.toml").write_text("""
[[file]]
path = "terms.csv"
delimiter = ","
header = true
quoting = false
id = "id"
terms = [{ column = "term" }]
""")
build_index_from_mapping("terms.toml", "terms.mantis", lowercase=True)

nlp = spacy.blank("en")
nlp.add_pipe(
    "mantis_extractor",
    config={"sources": {"terms": {"index": "terms.mantis"}}, "result_type": "ents"},
)
doc = nlp("Patient had a Heart Attack and high blood pressure.")
for ent in doc.ents:
    print(ent.text, ent.label_, ent._.similarity)
```

```
Heart Attack C9000001 1.0
high blood pressure C9000002 1.0
```

Each entity's label is its concept ID. `result_type` can also put the matches in a span group instead of `doc.ents`; the [spaCy migration guide](docs/guides/migrating-from-medspacy-quickumls.md) covers the other settings.

## Architecture

The Rust CLI and the Python bindings share one Rust matching engine. A `Vocabulary` holds a searchable index. A `Matcher` searches one vocabulary, and an `Extractor` can search several with one pass over the text. The spaCy component supplies the tokens and annotations from the pipeline.

Follow vocabulary records into the index, or follow a document from tokens to ranked concepts, in the [Rust architecture diagrams](docs/architecture.md). For a concrete result, [trace a match](docs/guides/match-trace.md). To check implementation claims or operate a shared index, see the [verification table](docs/architecture.md#verification) and [index lifecycle guide](docs/guides/index-lifecycle.md).

## Using your own vocabulary

Every vocabulary is read the same way: UTF-8 delimited text files (CSV, TSV, pipe-separated and others) described by a mapping file you write in TOML, which says what each column means. UMLS and RxNorm RRF files use a built-in mapping (`--mrconso` and `--mrsty`). The worked example in [docs/examples/geonames/](docs/examples/geonames/) builds a vocabulary of place names step by step, from the command line, a config file and Python.

### Not just clinical

Nothing in the matching engine is specific to UMLS or clinical vocabularies. Any table of IDs and names can be a vocabulary.  One way is to define mapping of columns in a short mapping file (TOML) and build an index from it, with no code changes. In the GeoNames example, the 237,873-row `cities500` extract builds into an index in about 1.5 seconds.

On one Python thread, with the index already open and warmed up, the `cities500` index at Jaccard 1.0 processed **1,552–1,828 documents per second** across three corpora. These were GeoVirus news articles, MedMentions abstracts, and 1,000 synthetic 200-word documents generated from the GeoNames names themselves. These experiments only measure speed, not accuracy, and matches are not disambiguated, so many extractions are not truly places. [Benchmark results](tools/geonames/results/benchmark.md#matching-r54-r73)

## Accuracy on MedMentions

Exact-match F1 (span and concept both correct) on the MedMentions st21pv test split:

| System | Tokens | Additional modeling | Trained on MedMentions | UMLS | F1 | Speed vs QuickUMLS |
|---|---|---|---|---|---:|---:|
| QuickUMLS (our benchmark) | spaCy | none | no | 2026AB | 27.8 | 1× |
| Mantis Extractor (our benchmark) | spaCy, same as QuickUMLS | none | no | 2026AB | 27.8 | 17.4× |
| Mantis Extractor (our benchmark) | built-in Rust tokenizer | none | no | 2026AB | 23.0 | 13.8× |
| QuickUMLS (published) | spaCy (inside QuickUMLS) | none | no | 2017AA | 21.30 | |
| TaggerOne (MedMentions paper) | not stated | semi-Markov model | yes | 2017AA | 45.3 | |
| Best published trained model | CoreNLP | BioBERT linker | yes | 2017AA | 57.0 | |

Our rows: Jaccard 1.0, every English source in the index.

- **Same tokens, same accuracy.** Given spaCy's tokens, the two engines are within 0.1 F1 at every threshold, index and annotation set we tried, and Mantis Extractor is 17 to 43 times faster. The gain is largest at low thresholds; at the default of 0.9 it is 21 to 24 times. Its built-in tokenizer makes more predictions at similar recall, so its F1 is 2.5 to 4.8 points lower.
- **Not directly comparable with published rows.** We deliberately use a current UMLS release, with the gold concepts mapped forward from 2017AA, and our own settings.

- Results and how to reproduce them: [medmentions-umls-2026AB.md](tools/accuracy/results/medmentions-umls-2026AB.md)
- Published results, with their caveats: [medmentions-published.md](tools/accuracy/results/medmentions-published.md)

## Speed on MIMIC-IV clinical notes

In a `medspacy.load()` pipeline matching every English UMLS 2026AB concept at Jaccard 0.9, Mantis Extractor processed **all 2,653,149 notes of MIMIC-IV-Note 2.2** (discharge summaries and radiology reports) **in 25.6 minutes** on one 16-core desktop. That is 1,730 notes per second, with no errors and the same output at every worker count.

| System | Notes | Worker processes | Wall time | Speed vs QuickUMLS |
|---|---:|---:|---:|---:|
| QuickUMLS (our benchmark) | 2,000 (sample) | 24 | 128 s | 1× |
| Mantis Extractor (our benchmark) | 2,000 (sample) | 24 | 8.7 s | 14.7× |
| Mantis Extractor (our benchmark) | 2,653,149 (all) | 24 | 25.6 min | |
| QuickUMLS (projected from the sample) | 2,653,149 (all) | 24 | estimated about 15 hours, not run | |

Both engines ran in the same pipeline with the same settings and found nearly the same mentions (totals within 0.15%). The sample is 1,000 notes of each type. On one core, QuickUMLS was 27.5× slower on it. With 24 workers the gap looks smaller, because starting the workers takes more than half of our 8.7 seconds.

- Results: [tools/mimic/results/m11.md](tools/mimic/results/m11.md)
- The concepts found, and how to reproduce the runs: [tools/mimic/results/summary.md](tools/mimic/results/summary.md)
- MIMIC-IV-Note: Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). PhysioNet. https://doi.org/10.13026/1n74-ne17

## Index file format

Indexes are saved as files (milestone M4, `build_index` in Python, `mantis-extractor build` in the CLI). They use our own simple layout and are read through memory mapping with the [`memmap2`](https://crates.io/crates/memmap2) crate, so several processes share one index without each loading a private copy. A rebuild writes a new data file and swaps a small pointer file; running processes pick it up with `reload`. The layout is described in [docs/notes/M4-index-format.md](docs/notes/M4-index-format.md).

By default an index also holds data that speeds up matching at high thresholds. Leave it out with `prefix_filter=False` (Python) or `--no-prefix-filter` (CLI) for a smaller file with the same matches. [What it costs and saves](docs/guides/index-lifecycle.md#choose-between-speed-and-size)

Index files are designed to be portable: one built on Windows, Linux or macOS can be [used on the others](docs/guides/migrating-from-medspacy-quickumls.md#use-one-index-on-windows-linux-and-macos) by any Mantis Extractor version that reads its index format.

Each index records its **index format**, a whole number separate from the library's version. A new library version opens existing indexes as long as it reads their index format, so most upgrades need no rebuild. The format goes up only when a change would make an existing index fail to open or give different matches. Opening an index of another format fails with an error that says whether to rebuild the index or to upgrade Mantis Extractor. `mantis-extractor --version` shows the index format a version writes, and `mantis-extractor info` shows an index's `format_version`. [When to rebuild](docs/guides/index-lifecycle.md#when-do-i-need-to-rebuild)

| Mantis Extractor | Reads index format | Writes index format |
| --- | --- | --- |
| 0.0.3 and later before the release | 0 (pre-release) | 0 (pre-release) |

The widely used `memmap2` crate was selected with a layout controlled by this repo because the combination kept private memory low, matched in-memory query speed in testing, and allows decisions of when a format change requires a rebuild. [Full decision and benchmark evidence](docs/decisions.md#d4-index-file-format-and-rust-crates)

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
cargo test --workspace --exclude mantis-extractor-python
uv run pytest
```

Run `uv sync` again after changing Rust code that the Python package uses. The full list of checks that must pass is in [AGENTS.md](AGENTS.md#commands).

## Migrating from QuickUMLS

The [spaCy migration guide](docs/guides/migrating-from-medspacy-quickumls.md) includes a standalone place-name example and shows how to switch from medspaCy's QuickUMLS component, carry over settings, and interpret changes in matches.

## Default threshold

The default Jaccard threshold is **0.9**, not QuickUMLS's 0.7. Lower thresholds let in many false positives: at 0.7, MIMIC-IV notes had "There" matched to *Therea*, a genus of insects, 4,277 times in 2,000 notes, and "nondistended" matched to the opposite finding *Dilated*. Even 0.9 lets "Preadmission" through as *Readmission*. You can set any threshold per source, including 0.7 to match QuickUMLS. We chose to start at a higher value like 0.9 and let users lower it. [Choosing a threshold](docs/guides/choosing-a-threshold.md) has the evidence and the [studies that chose 0.9 on purpose](docs/guides/choosing-a-threshold.md#studies-that-chose-09-on-purpose).

## Similarity measures

| Measure | Config name |
|---|---|
| Jaccard (default) | `jaccard` |
| Dice | `dice` |
| Cosine | `cosine` |
| Overlap | `overlap` |

[Similarity measures](docs/guides/similarity-measures.md) has the formulas and where to set them.

## Inspiration and credits

### QuickUMLS

- Original repository: <https://github.com/Georgetown-IR-Lab/QuickUMLS>
- Paper: Luca Soldaini and Nazli Goharian. "QuickUMLS: a fast, unsupervised approach for medical concept extraction." MedIR Workshop at SIGIR 2016. [PDF](http://ir.cs.georgetown.edu/downloads/quickumls.pdf)
- medspaCy fork: <https://github.com/medspacy/QuickUMLS>

### SimString

- Original repository: <https://github.com/chokkan/simstring>
- Paper: Naoaki Okazaki and Jun'ichi Tsujii. 2010. "Simple and Efficient Algorithm for Approximate Dictionary Matching." In *Proceedings of the 23rd International Conference on Computational Linguistics (COLING 2010)*, pages 851–859, Beijing, China. <https://aclanthology.org/C10-1096/>

### Prefix filtering

The prefix filter comes from research on similarity joins in databases; neither QuickUMLS nor SimString uses it.

- Paper: Surajit Chaudhuri, Venkatesh Ganti and Raghav Kaushik. 2006. "A Primitive Operator for Similarity Joins in Data Cleaning." In *Proceedings of the 22nd International Conference on Data Engineering (ICDE 2006)*. <https://doi.org/10.1109/ICDE.2006.9>
- Paper: Roberto J. Bayardo, Yiming Ma and Ramakrishnan Srikant. 2007. "Scaling Up All Pairs Similarity Search." In *Proceedings of the 16th International World Wide Web Conference (WWW 2007)*, pages 131–140, Banff, Canada. <https://doi.org/10.1145/1242572.1242591>

## License

MIT. See [LICENSE](LICENSE).

## Acknowledgments

This software was developed in part through a study funded by the United States Department of Defense (award W81XWH-22-1-0950). Opinions, interpretations, conclusions and recommendations are those of the authors and are not necessarily endorsed by the Department of Defense.
