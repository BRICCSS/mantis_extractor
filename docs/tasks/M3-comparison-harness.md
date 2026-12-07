# M3: Comparison harness against QuickUMLS

**Assigned to:** whichever agent the maintainer chooses (local mode).
**Read first:** [AGENTS.md](../../AGENTS.md), [requirements.md](../requirements.md) (R8.1, R8.8, R8.9), [decisions.md](../decisions.md) (D2, D5, D9), [reference/quickumls-behavior.md](../reference/quickumls-behavior.md) (all of it), and the M1 and M2 reports in [notes/](../notes/).

## Goal

Measure how close Speed Metal Oxide is to real QuickUMLS (the `medspacy-quickumls` package), and explain every difference (R8.9). This is an analysis tool, not part of the product. Nothing in `tools/` is shipped: it must not end up in wheels, the sdist, or the published crates.

## How the comparison is made fair

QuickUMLS runs on spaCy tokens (text, character offset, POS, lemma, punctuation, bracket, number and whitespace flags; reference §5). The core already has `Matcher::match_tokens` that takes tokens with exactly these fields. So the harness feeds **the same spaCy tokens** to both sides:

1. A Python script in a conda environment runs spaCy once per document, saves the tokens to JSON, and runs QuickUMLS on the same `Doc`.
2. A Rust example reads the tokens JSON and runs `match_tokens` with the same options.
3. A comparison script reads both outputs and reports overlap and differences.

No Python API change is needed, and none is allowed in M3 (see below). Tokenization differences between spaCy and our built-in tokenizer are not part of this milestone; D2 stays open.

## Decisions already made

- **Environment:** a conda environment described by `tools/compare/environment.yml`, created with `mamba` (or `conda`), as the medspaCy README describes for QuickUMLS. Pin versions of Python, spaCy, the spaCy model, `medspacy-quickumls` and `medspacy-simstring`. **Do not use Docker.** If the environment cannot be built on this Windows machine (for example, `medspacy-simstring` has no wheel or conda package for Windows and a C++ compiler is not available), stop and write the exact error and the options under "Questions". Options to list: WSL, or a Linux GitHub Actions job later. Don't pick one yourself.
- **Isolated dependencies:** anything installed for the comparison lives only in that conda environment. Don't add to `pyproject.toml`, to `uv.lock`, or to any Cargo manifest except as allowed below.
- **Data:** synthetic only (D5): the M1 fixtures in `crates/core/tests/fixtures/synthetic/` plus new text under `tools/compare/data/` with made-up content and concept IDs `C9000001`–`C9999999`. No UMLS and no MedMentions in M3.
- **Not in M3:** the spaCy component, accepting tokens in the Python API, an on-disk index format, performance or speed measurement, GitHub Actions workflow changes, MedMentions (M7).

## Allowed changes outside `tools/compare/`

- `crates/cli/examples/match_tokens.rs`: the Rust example. It may use `serde`, `serde_json` and `clap`, which the CLI crate already has. No new dependencies.
- If root `uv run ruff check`, `ruff format --check` or `pyright` fail on the new Python files, make the smallest `pyproject.toml` change that excludes `tools/compare` (or keep the code clean for both tools). Report exactly what you changed. That is the only allowed `pyproject.toml` change.
- Nothing in `crates/core`, `crates/python`, or `python/`. If matching behavior seems wrong, don't fix it: record it (see Step 6).

## Steps

### Step 1: Environment

- Write `tools/compare/environment.yml` and `tools/compare/README.md`: how to create the environment with mamba, how to run each script, and which versions were used. Record the real versions you installed.
- Verify that `import quickumls`, the spaCy model and the QuickUMLS install command work. If not, see "Environment" above.

### Step 2: Test corpus

- Write a small set of synthetic documents in `tools/compare/data/`, and a vocabulary: reuse the M1 `MRCONSO.RRF` and `MRSTY.RRF` and add rows in a separate pair of files if more variety is needed. Cover: exact matches; one-character typos; multi-word terms; overlapping and nested candidates; synonyms of one concept; several concepts for one term; negation words; stopwords; punctuation and brackets inside spans; dashes; upper-case text; non-ASCII text with emoji and CJK before matches; terms shorter than three characters; and a term whose similarity falls just above and just below the threshold.
- Document each case in one line in the README so a reader knows what it tests.

### Step 3: QuickUMLS runner

- `tools/compare/run_quickumls.py`: builds the QuickUMLS index from the RRF pair with the same options as the Rust side (language, lowercase, Unicode normalization), runs spaCy once per document, then writes two JSON files per run: the tokens (with character offsets and all fields the core `Token` needs) and the QuickUMLS matches (`start`, `end`, `ngram`, `term`, `cui`, `similarity`, `semtypes`, `preferred`, with the group structure kept).
- Use the real spaCy POS tags and lemmas from the pinned model. Use QuickUMLS's own `match` through the spaCy pipeline component or the class, whichever lets you set `best_match`, `ignore_syntax`, threshold, similarity and window correctly. Reference §8 item 1 says `QuickUMLS.match` ignores `best_match` and `ignore_syntax`; make sure the runner really exercises each option, and write down how you did it.
- A run is described by a small options file (JSON) shared with the Rust side, so both sides get identical settings.

### Step 4: Rust token matcher

- `crates/cli/examples/match_tokens.rs`: reads the vocabulary RRF pair, the options file and the tokens JSON, calls `Matcher::match_tokens`, and writes matches as JSON in the same shape as the runner's output, with character offsets (convert from the core's byte offsets; the tokens JSON carries character offsets, so convert in the example and check that the conversion round-trips).
- Don't duplicate matching logic. The example only parses, calls the core and serializes.

### Step 5: Comparison script

- `tools/compare/compare.py` reads both outputs and writes a JSON file and a Markdown report.
- Metrics per document and in total: number of match groups on each side; groups whose (start, end, CUI set) are equal; matched spans with different CUI sets; spans only in one side; for matched (span, CUI) pairs the maximum and mean absolute difference in similarity; ordering differences inside a group.
- Run a grid of configurations: all four similarity measures; two or three thresholds (for example 0.5, 0.7, 0.9); `best_match` on and off; `ignore_syntax` on and off; both `overlapping_criteria`; two window sizes; with and without an accepted-category filter. Keep the run time short.

### Step 6: Explain every difference

For every difference in the report, classify it with one label and a one-line reason:
- `known-bug`: caused by a QuickUMLS bug listed in reference §8 and handled as the reference says (including the overlap raw-count decision, D3).
- `retrieval`: the SimString multiset-with-padding retrieval versus ours (reference §2). Include an example.
- `scoring`: the rescoring rules (reference §3).
- `ordering`: ties and sort stability (reference §6 and §7).
- `normalization`: Unicode or case handling (reference §4).
- `unexplained`: you can't explain it yet.

The reference file asks specifically that the `invalid_mid` behavior in §5a be checked against real QuickUMLS output. Do that with a test document where a span would cross a disallowed token, and write the result in the report. Do not edit `docs/reference/`; put proposed corrections in the notes under "Questions".

Do not change core matching to remove a difference. A difference caused by our code is a finding for the maintainer: describe the smallest example in the notes.

## Done when

- The nine commands in AGENTS.md still pass from the repo root.
- From a clean checkout, the README commands recreate the environment and produce the report. The report and the raw outputs for the committed configurations are saved under `tools/compare/results/`, small enough to commit.
- `docs/notes/M3-comparison-harness.md` has: **Summary** (headline numbers: how many groups and spans agree, by configuration), **Differences** (a table by label with counts and one example each), **Unexplained** (anything left, with minimal reproductions), **Reference corrections proposed**, **Deviations** (check `git diff` against this file), **Dependencies and versions**, **Questions**, **Suggested next steps**.

Then stop. Don't start M4.
