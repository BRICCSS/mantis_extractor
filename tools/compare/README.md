# QuickUMLS comparison

Run the comparison from the repository root in a dedicated conda environment. On Windows use an x64 Visual Studio developer prompt with Miniforge available. The environment supplies libiconv for the native SimString build. [SimString installation instructions](https://pypi.org/project/medspacy-simstring/2.1/)

```console
mamba env create -f tools/compare/environment.yml
conda activate mantis-compare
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
cargo run -p mantis-extractor-cli --example match_tokens -- --vocabulary crates/core/tests/fixtures/synthetic --tokens target/compare-m3/tokens.json --options target/compare-m3/options.json --output target/compare-m3/rust.json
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

`tools/compare/test_simstring_threshold.py`, run the same way, shows QuickUMLS's SimString dropping a synthetic candidate whose Jaccard similarity is exactly the threshold (0.9), because of floating-point rounding in its overlap bound. Mantis Extractor keeps it (D12 item 4).

## The spaCy component (M6)

### Install the locally built wheel

From the repository root, build the wheel with the project's tools, then install it into the activated `mantis-compare` environment without dependencies (spaCy is already there):

```powershell
uv run --no-sync maturin build --release --locked
python -m pip install --no-deps --force-reinstall (Get-ChildItem target/wheels/mantis_extractor-*.whl)
python -c "import spacy, mantis_extractor; print(mantis_extractor.__version__)"
```

The wheel is `abi3` for Python 3.11 and later, so the same file installs into any environment here. Rebuild and reinstall it after changing the component.

### Compare with medspaCy's component

```powershell
$env:NLTK_DATA = Join-Path $env:CONDA_PREFIX 'nltk_data'
$env:PYTHONHASHSEED = '0'
python tools/compare/compare_spacy.py target/compare-m6 tools/compare/results
```

[compare_spacy.py](compare_spacy.py) runs the M3 fixtures through `medspacy_quickumls` and `mantis_extractor` for every M3 configuration, both in ents mode with the same settings: QuickUMLS's stopwords as this component's `stopwords`, `use_spacy_stopwords = false`, and `stop_at_invalid_middle = false` except in the `comma-strict` probe. Each component runs in its own process, because this component's read-only span attributes replace medspaCy's `similarity` and `semtypes`. The script first checks that `en_core_web_sm` gives exactly M3's tokens. It then checks each component's entities against M3's saved groups in [raw.zip](results/raw.zip): a component keeps the first entry of each group and skips spans that overlap one already kept. Every document run where the two components differ must have differences already labeled in M3's [report](results/report.md). The results are in [spacy-component.md](results/spacy-component.md) and [spacy-component.json](results/spacy-component.json).

### Timing (P6, P7, P9)

The vocabularies and texts come from [tools/retrieval-eval](../retrieval-eval/README.md). From that folder, after `cargo build --release`:

```console
target/release/retrieval-eval rrf --size 10000 --dir ../../target/retrieval-eval
target/release/retrieval-eval rrf --size 100000 --dir ../../target/retrieval-eval
target/release/retrieval-eval build --size 10000 --dir ../../target/retrieval-eval --out ../../target/retrieval-eval/build.md
target/release/retrieval-eval build --size 100000 --dir ../../target/retrieval-eval --out ../../target/retrieval-eval/build.md
target/release/retrieval-eval texts --sample ../../target/retrieval-eval/synthetic-10000.sample.txt --file ../../target/retrieval-eval/texts-10000.txt
target/release/retrieval-eval texts --sample ../../target/retrieval-eval/synthetic-100000.sample.txt --file ../../target/retrieval-eval/texts-100000.txt
```

`build` is run only for the term sample that `texts` draws from. Then, from the repository root in the activated environment:

```powershell
python tools/compare/time_spacy.py pipeline --base sm --size 10000      # P7
python tools/compare/time_spacy.py split --size 10000                   # P9
python tools/compare/time_spacy.py memory --size 10000                  # n_process=2
```

and the same with `--size 100000`. The first run builds each engine's index under `target/time-m6` and later runs reuse it. Results from the maintainer's machine are in [spacy-timing.md](results/spacy-timing.md).

**P6 needs medspaCy, which this environment can't hold.** medspaCy 1.3.1 depends on PyRuSH 1.0.13, which requires spaCy below 3.8 on Python 3.11, and `mantis-compare` pins spaCy 3.8.7. P6 has its own environment on Python 3.12, where PyRuSH allows spaCy 3.8 (`medspacy-simstring` is built from source, as in `mantis-compare`):

```powershell
conda env create -f tools/compare/environment-p6.yml
conda activate mantis-compare-p6
python tools/compare/time_spacy.py pipeline --base rush-context --size 10000
```

Install the wheel into it as above, and run with `--size 100000` too. It has no `en_core_web_sm`, so run P7 in `mantis-compare`.

## Real UMLS (M10a)

Agreement and spaCy timing on UMLS 2026AB, with the indexes built as in [tools/retrieval-eval](../retrieval-eval/README.md#real-umls-m10a) (under `target/m10a`, git-ignored). Results: [umls-2026AB-agreement.md](results/umls-2026AB-agreement.md) and [umls-2026AB-spacy.md](results/umls-2026AB-spacy.md). From the repository root, in bash, with the wheel installed in both environments as above:

```console
W=target/m10a
QI=$W/quickumls-index
SI=$W/mantis/umls-2026AB.mantis
PY=<path to the mantis-compare python>
PY6=<path to the mantis-compare-p6 python>
export PYTHONHASHSEED=0
```

**Agreement** (R8.9). Each engine runs in its own process and saves its groups, which hold UMLS strings, under `$W`; `compare` writes aggregate counts only, and lists any unexplained difference by document and offsets (no text) in `$W/agreement-unexplained.json`.

```console
$PY tools/compare/agreement_umls.py run --engine quickumls --index $QI --work $W --count 1000 --budget 3600
$PY tools/compare/agreement_umls.py run --engine mantis --index $SI --work $W --count 1000
$PY tools/compare/agreement_umls.py compare --work $W --out $W/out/agreement.md
```

`--budget` stops QuickUMLS after the document that passes that many seconds; the Mantis Extractor run then matches the same documents. The 1,000 documents took QuickUMLS about 10 minutes.

**Timing** (P7, P6, P9 and the batch sizes for the 32-note cap), on MedMentions instead of synthetic notes. `--size 0` only labels the runs; the indexes come from `--quickumls-index` and `--mantis-index`.

```console
$PY tools/compare/time_spacy.py pipeline --base sm --text medmentions --count 500 --size 0 --work $W/spacy --quickumls-index $QI --mantis-index $SI > $W/out/p7.jsonl
$PY6 tools/compare/time_spacy.py pipeline --base rush-context --text medmentions --count 500 --size 0 --work $W/spacy --quickumls-index $QI --mantis-index $SI > $W/out/p6.jsonl
$PY tools/compare/time_spacy.py split --text medmentions --count 500 --size 0 --work $W/spacy --mantis-index $SI > $W/out/p9.jsonl
$PY tools/compare/time_spacy.py batches --text medmentions --count 2000 --size 0 --work $W/spacy --mantis-index $SI > $W/out/batches.jsonl
```

These take about 6, 8, 3 and 47 minutes. `batches` runs `nlp.pipe` at batch sizes 1, 32, 128 and 1,000 (`--batch-sizes`) in both result types, one process each, and reports time and peak memory.

**At the new default threshold (M10b).** `agreement_umls.py` and `time_spacy.py` take `--threshold` for both engines (0.7 if omitted, the value of the committed M6 and M10a results). M10b repeated the agreement, the timings above and the M6 timings with `--threshold 0.9`; on UMLS each took a fifth of its time at 0.7 or less. Results: [umls-2026AB-agreement-j0.9.md](results/umls-2026AB-agreement-j0.9.md), [umls-2026AB-spacy-j0.9.md](results/umls-2026AB-spacy-j0.9.md) and [spacy-timing-j0.9.md](results/spacy-timing-j0.9.md). Each agreement run saves its threshold, and `compare` refuses two runs with different thresholds (runs saved before M10b count as 0.7). At 0.9 most differences get the label *threshold* (D12 item 4): QuickUMLS's SimString drops a candidate whose retrieval Jaccard is exactly the threshold.

**Profiling medspaCy's component (M10b).** `profile_medspacy.py` splits the time of medspaCy's component into `_match` and the work around it, in the P7 or P6 pipeline on MedMentions at Jaccard 0.9 (`--threshold`). It times the component as is, then a copy of its code with a timer around each part, checks that both give the same entities, and runs cProfile on the first 100 documents. That copy comes from medspacy_quickumls 3.2 and keeps its MIT notice. Each run takes about 2 minutes. Result: [umls-2026AB-spacy-j0.9.md](results/umls-2026AB-spacy-j0.9.md#where-medspacys-component-spends-its-time).

```console
$PY tools/compare/profile_medspacy.py --quickumls-index $QI --base sm > $W/out/profile-p7.txt
$PY6 tools/compare/profile_medspacy.py --quickumls-index $QI --base rush-context > $W/out/profile-p6.txt
```

**Before committing results**, check them for UMLS strings:

```console
$PY tools/compare/check_no_umls.py --meta 'D:\temp_umls\2026AB\META' <results and notes files>
```

It fails on any concept ID or semantic type code outside the synthetic ranges, and on any run of 3–12 words that is an English MRCONSO term.
