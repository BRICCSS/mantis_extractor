# QuickUMLS comparison

Run the comparison from the repository root in a dedicated conda environment. On Windows use an x64 Visual Studio developer prompt with Miniforge available. The environment supplies libiconv for the native SimString build. [SimString installation instructions](https://pypi.org/project/medspacy-simstring/2.1/)

```console
mamba env create -f tools/compare/environment.yml
conda activate smo-compare
python -c "from quickumls import QuickUMLS; import spacy; nlp = spacy.load('en_core_web_sm'); print(nlp.pipe_names)"
python -m quickumls.install --help
```

Verified on Windows x64 with Python 3.11.9, spaCy 3.8.7, en_core_web_sm 3.8.0, medspacy-quickumls 3.2 and medspacy-simstring 2.1. The published QuickUMLS 3.2 imports `pysimstring.simstring`. The environment pins its actual retrieval backend at pysimstring 1.3.0 and its concept store at medspacy-unqlite 0.9.8.

## Reproduce the report

Run these PowerShell commands in the activated environment with the repository's Rust toolchain on PATH. The first two commands install the stopword corpus inside that environment. The remaining commands use local files.

```powershell
$env:NLTK_DATA = Join-Path $env:CONDA_PREFIX 'nltk_data'
python -m nltk.downloader -d $env:NLTK_DATA stopwords
$env:PYTHONHASHSEED = '0'
python tools/compare/run_quickumls.py target/compare-m3
cargo run -p speed-metal-oxide-cli --example match_tokens -- --vocabulary crates/core/tests/fixtures/synthetic --tokens target/compare-m3/tokens.json --options target/compare-m3/options.json --output target/compare-m3/rust.json
python tools/compare/compare.py target/compare-m3 tools/compare/results
```

The runner builds a fresh temporary index from the M1 RRF pair, processes each document once with spaCy and saves its token annotations and character offsets. It passes that same `Doc` to `QuickUMLS._match(doc, best_match=..., ignore_syntax=...)`, the entry point used by the spaCy component. The public text method in 3.2 drops those two arguments. The fixed Python hash seed makes upstream tie ordering reproducible.

`grid.json` defines 384 combinations and the runner adds two exact-match comma probes. The expanded `options.json` carries the build settings, the actual NLTK and domain stopwords, and the options for every run. Both matchers consume those settings. The main grid uses the upstream invalid-middle behavior. The strict probe exercises the Rust default. Rust checks the saved token text and round-trips every character offset through UTF-8 before matching.

## Synthetic documents

| Document | What it exercises |
|---|---|
| shared | Exact and nested matches in `amber spindle`, with two concepts for the same term. |
| typo | A one-character substitution in a two-word term competes with the exact nested term. |
| synonyms | `cinder whorl` and `amber spindle` share C9000001. |
| tie | Equal-scoring synonyms with different preferred flags affect CUI and span ordering. |
| negation | `no` is a stopword with a negation lemma. |
| stopword | A determiner starts one phrase and a stopword ends the other. |
| comma | A vocabulary term crosses a disallowed comma inside a span. |
| bracket | A multiword term contains an internal pair of brackets. |
| dash | A hyphen joins two tokens inside a vocabulary term. |
| uppercase | `ZVK` matches a case-sensitive term with uppercase preservation. |
| unicode | Emoji and CJK precede a two-scalar accented term and a shared match for `amber`. |
| threshold | `zzzzy` against `zzzzzy` has multiset Jaccard 0.75, between the 0.74 and 0.76 cutoffs. |

## Reading the results

The [report](results/report.md) gives the counts for each configuration. [summary.json](results/summary.json) totals the observations across documents and configurations. The same document contributes once per configuration. Equal groups require the same start, end and CUI set. Shared spans require only matching boundaries. The mean absolute score difference weights each common span/CUI pair equally. Score statistics are null when there are no common pairs.

[raw.zip](results/raw.zip) holds the four complete JSON files from the run. [report.json.gz](results/report.json.gz) holds every per-document metric and each classified difference, including changes to entry metadata. To recalculate the comparison without spaCy or Rust, extract the ZIP into an empty directory and pass it as the first argument to `compare.py`. The comparison script uses the Python standard library.

Run `python -m pytest tools/compare/test_compare.py` in the comparison environment to check the metric calculations independently of either matcher.
