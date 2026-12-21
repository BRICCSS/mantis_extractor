# Tokenizer evidence for D2 (M3.5)

Measures how the built-in tokenizer (**B**, `SimpleTokenizer`, UAX #29) and Hugging Face pre-tokenizers (**A**) agree with spaCy `en_core_web_sm` on MedMentions text, and how the differences change what the Rust matcher finds. It reports numbers only; the decision is the maintainer's (D2). Results: [results/report.md](results/report.md). Findings: [docs/notes/M3.5-tokenizer-evidence.md](../../docs/notes/M3.5-tokenizer-evidence.md).

Nothing here is shipped. The Rust crate in this folder is a standalone package with its own `Cargo.lock` and an empty `[workspace]` table. It is not a member of the repository workspace, and it is not in wheels, the sdist or published crates. It is the only place `tokenizers` is used.

## Candidates

| Name | What runs |
|---|---|
| `spacy` | spaCy 3.8.7, `en_core_web_sm` 3.8.0, full pipeline (tokens, POS tags, lemmas) |
| `spacy-nopos` | The same spaCy tokens with POS tags removed and lowercased text as lemma, to separate the effect of POS tags from the effect of tokens |
| `b` | `mantis_extractor::SimpleTokenizer` |
| `a-whitespace` | `tokenizers` 0.23.2 `Whitespace` pre-tokenizer (`\w+\|[^\w\s]+`) |
| `a-bert` | `tokenizers` 0.23.2 `BertPreTokenizer` (split on whitespace, then isolate every punctuation character) |

The A candidates' spans become core `Token`s with the same flag rules as `SimpleTokenizer` (`src/main.rs`, `from_spans`). A test checks that rebuilding B's own spans this way gives B's tokens field for field. So A and B differ only in where they cut. Neither B nor A has POS tags or lemmas.

`tokenizers` is built with `default-features = false` and `features = ["fancy-regex"]`. Check that no C or C++ is compiled:

```console
cargo tree --manifest-path tools/tokenizer-eval/Cargo.toml -e normal,build | grep -E " (cc|cmake|onig|onig_sys|esaxx-rs) "
```

The only match is `esaxx-rs`, a required dependency of `tokenizers`. Its build script compiles C++ only with its `cpp` feature, which `esaxx_fast` turns on and which is off here. `cc` is not in the graph.

## Reproduce

Use PowerShell from the repository root. You need the M3 conda environment ([../compare/README.md](../compare/README.md)), unchanged; on Windows, create it in an x64 Visual Studio developer prompt. You also need the repository's Rust toolchain on PATH. Only step 1 uses the network.

```powershell
mamba env create -f tools/compare/environment.yml   # once
conda activate mantis-compare

# 1. Corpus: pinned commit, SHA-256 checked, into tools/medmentions/data (git-ignored)
python tools/medmentions/fetch.py

# 2. Sample, spaCy tokens and timing, gold mentions, vocabulary with made-up IDs, options
python tools/tokenizer-eval/prepare.py target/m35

# 3. B and A: tokens, timing and matches
cargo run --release --manifest-path tools/tokenizer-eval/Cargo.toml -- `
  --documents target/m35/documents.json --vocabulary target/m35/vocabulary `
  --options target/m35/options.json --output target/m35

# 4. spaCy tokens through the M3 match_tokens example, with and without POS
foreach ($t in 'spacy', 'spacy-nopos') {
  cargo run --release -p mantis-extractor-cli --example match_tokens -- `
    --vocabulary target/m35/vocabulary --tokens target/m35/tokens.$t.json `
    --options target/m35/options.json --output target/m35/matches.$t.json
}

# 5. Report (standard library only)
python tools/tokenizer-eval/analyze.py target/m35 tools/tokenizer-eval/results
```

Step 2 takes about 20 seconds. Step 3 takes about 40 seconds and step 4 about 25 seconds on the maintainer's machine. Nearly all of that is matching against the 74,259-term vocabulary, not tokenization. Before the CPMerge retriever (M8a), steps 3 and 4 took about 35 and 20 minutes; the outputs are identical. Every number except the timings is deterministic, so a rerun reproduces `report.md` and `summary.json` apart from the speed table.

`target/m35/` holds MedMentions annotations and the mapping from real CUIs to made-up IDs (`cui_map.tsv`). It stays out of git. Only `results/` is committed. It contains counts, the sampled PubMed IDs, short CC0 text snippets and made-up IDs.

## Inputs and settings

- **Sample:** 500 documents drawn with `random.Random(35).sample` from all 4,392 PubMed IDs sorted numerically. The IDs are in [results/sample.json](results/sample.json).
- **Vocabulary:** every distinct `st21pv` mention string in the whole corpus becomes a term of each concept it annotates. Each real CUI is replaced by a made-up ID from `C9000001` upward in sorted CUI order. A concept's most frequent string (ties: the smallest) is preferred. Every concept gets the placeholder category `SYN`. The result is 25,419 concepts and 74,259 MRCONSO rows. Gold CUIs and UMLS names don't enter the repository (D5).
- **Build:** `ENG`, lowercase, Unicode normalization on.
- **Match options:** QuickUMLS defaults: Jaccard, threshold 0.7, window 5, `min_match_length` 3, `overlapping_criteria` score and `best_match`. Uppercase is not kept. `stop_at_invalid_middle` is on, the product default (D12).
- **Stopwords:** the M3 list (NLTK English plus the QuickUMLS domain stopwords, 199 words), read from `tools/compare/results/raw.zip`. It is identical to what NLTK 3.10.4 and medspacy-quickumls 3.2 give in the environment today.
- **Runs:** `syntax` applies the syntax rules (`ignore_syntax` false), and `ignore-syntax` sets it to true. B and A have no POS tags, so in `syntax` the POS rules (ADP, DET and CONJ are never span edges, and DET is dropped from the span text) cannot fire for them. Only the stopword, punctuation and number rules apply. The `spacy-nopos` run shows the same situation with spaCy's tokens.
- **Gold:** `st21pv` mentions with made-up IDs for recall, and both `full` and `st21pv` spans for boundary alignment.

## Metrics

- **Tokens and boundaries:** spaCy's non-space tokens against each candidate's, in character offsets. *Boundaries* are token starts and ends. *Internal* boundaries have non-whitespace characters on both sides, so they leave out the cuts every tokenizer makes at whitespace.
- **Gold alignment:** the share of gold mentions whose start is a token start and whose end is a token end. A mention that isn't aligned can't be matched exactly.
- **Disagreement categories:** each whitespace-separated chunk is compared. Every internal boundary that only one side has gets a label from the characters around it (`analyze.py`, `classify`) and the side that cuts.
- **Matching:** groups keyed by character span. *Equal* means the same span and concept set. Gold recall counts a gold mention when a group has its exact span and contains its made-up ID. It shows how tokenization limits matching. It is **not** a benchmark of the product, because the vocabulary is made from the gold strings.
- **Speed:** tokenization only, one warm-up pass, then one timed pass, one thread. It is a rough single-run measure. spaCy is timed in Python (`nlp.tokenizer`), and the Rust candidates in a release build.

## Tests

```console
cargo test --manifest-path tools/tokenizer-eval/Cargo.toml
cargo clippy --manifest-path tools/tokenizer-eval/Cargo.toml --all-targets -- -D warnings
cargo fmt --manifest-path tools/tokenizer-eval/Cargo.toml --check
uv run pytest tools/tokenizer-eval tools/medmentions
```
