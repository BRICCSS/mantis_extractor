# M1: Core matcher in Rust (in memory)

**Assigned to:** whichever agent the maintainer chooses (expected: OpenAI Codex, local mode).
**Read first:** [AGENTS.md](../../AGENTS.md), [requirements.md](../requirements.md), [decisions.md](../decisions.md), and especially [reference/quickumls-behavior.md](../reference/quickumls-behavior.md).

## Goal

A pure-Rust library in `crates/core` that loads a small UMLS-style vocabulary from RRF files, builds an **in-memory** index, and finds concept matches in text the same way QuickUMLS does (reference sections 1–7), using its own simple tokenizer instead of spaCy.

## Out of scope for M1

Do not do any of these. If you think one is needed, stop and write it under "Questions" in the notes file.
- Python bindings, the CLI, or the spaCy component (crates `python` and `cli` stay as they are).
- Any on-disk index format, memory mapping or serialization (D4 is open).
- Several sources in one extractor (D1 is open). Build for one source, but don't hard-code UMLS names into general types (D9).
- CPMerge or Faerie optimizations. A simple exact retrieval algorithm is enough (R5.2 comes later).
- Benchmarks, MedMentions, GeoNames, real UMLS data of any kind.
- Changes to CI, `pyproject.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `AGENTS.md`, or the README.
- Any git commit, push or branch (see AGENTS.md).

## Allowed new dependencies (core crate only)

- `unicode-normalization` (NFKD)
- `deunicode` (ASCII folding, the Rust equivalent of Python's `unidecode`)
- `unicode-segmentation` (word boundaries for the simple tokenizer)
- `thiserror` (error types)

Anything else: stop and ask. Dev-dependencies for tests are fine if they are pure Rust and widely used (for example `pretty_assertions`), but list them in the notes file.

## Design constraints

- **Offsets:** byte offsets into the original `&str` inside Rust. Expose a helper that converts byte offsets to character offsets (Python string indices); M2 will need it.
- **Lengths:** `min_match_length` is measured in **characters** (Unicode scalar values), as in Python. N-grams are built over characters, not bytes.
- **Determinism (R8.6):** no `HashMap` iteration order may affect results. Where QuickUMLS's order depends on SimString's return order, break ties by (similarity + preferred) descending, then concept ID ascending, then term ascending. Write each such rule in a doc comment.
- **Privacy (R12):** no network access, no logging or printing of input text, no input text in error messages.
- **No panics on input:** malformed RRF lines return an error with the line number, not a panic. Empty text returns no matches.
- **Public API:** keep it small and documented (`#![warn(missing_docs)]` is already on). Prefer plain structs and enums.

## Steps

Do them in order. After each step, run the checks under "Done when" and fix failures before moving on.

### Step 1: Normalization (`normalize.rs`)
- NFKD normalization.
- ASCII folding with `deunicode`, matching `unidecode` closely enough for Latin text. Record any known differences in the notes.
- Python-style `isupper()`: true if the string has at least one cased character and all cased characters are uppercase.
- The query normalization pipeline in reference section 4, driven by index flags (lowercase, normalize Unicode) and `keep_uppercase`. Return an error if `keep_uppercase` is used with a lowercase index.

### Step 2: N-grams and similarity (`ngrams.rs`, `similarity.rs`)
- SimString-style n-grams (reference section 2): n = 3, no begin/end marks, right-padding with U+0001 for short strings, multiset with numeric suffixes for repeats.
- QuickUMLS-style rescoring n-grams (reference section 3): set, no padding, whole string if shorter than 3.
- A `Measure` enum: Jaccard, Dice, Cosine, Overlap. Retrieval similarity uses the section 2 formulas. Reported similarity uses section 3, including QuickUMLS's raw-count overlap. Keep both, clearly named, and note the overlap issue in a doc comment.
- Unit tests with hand-computed values, including short strings, repeated n-grams and non-ASCII text.

### Step 3: Vocabulary loading (`rrf.rs`, `store.rs`)
- Read MRCONSO and MRSTY from any `BufRead` (not only file paths), following reference section 1: column positions, language filter, strip, lowercase, ASCII folding, preferred flag, (CUI, term) de-duplication with first row winning, NFKD before storing.
- A concept store: term → list of (concept ID, preferred), concept ID → semantic types. Use interned IDs (integers) internally.
- Build options: language (default `ENG`), lowercase, normalize Unicode. Store them with the store so queries can apply the same normalization (R8.4).

### Step 4: Candidate retrieval (`retrieve.rs`)
- A `CandidateRetriever` trait: given a normalized query string, a measure and a threshold, return every stored term whose retrieval similarity (section 2) is at or above the threshold.
- One implementation: an inverted index from n-gram to term IDs plus each term's n-gram count, with exact counting. It must return exactly the same set as a brute-force scan; add a test that checks this on the fixtures for all four measures and several thresholds.

### Step 5: Tokens and tokenizer (`tokens.rs`)
- A `Token` struct with: byte start and end, text, whitespace after, `is_punct`, `is_space`, `is_bracket`, `like_num`, optional part-of-speech tag, optional lemma.
- A `Tokenizer` trait and one simple implementation built on `unicode-segmentation` word boundaries. Explain its rules in doc comments. It sets no part-of-speech tags or lemmas. D2 is open; this tokenizer is a placeholder that must be easy to replace.
- spaCy tokens will come in through the same `Token` struct in M2, so don't make the matcher depend on how tokens were produced.

### Step 6: Candidate spans (`spans.rs`)
- Implement reference section 5a (`ignore_syntax = false`) and 5b (`ignore_syntax = true`) over a slice of `Token`s.
- Stopwords, negations and valid punctuation are inputs, not hard-coded. Provide the QuickUMLS negations and dash set as public constants. Do not ship a stopword list (R8.2 is open); tests pass their own.
- When a token has no part-of-speech tag, POS checks are false. When it has no lemma, use its lowercased text for the negation check. Document both.
- For the `invalid_mid` behavior (reference 5a note), implement the **intended** behavior (an invalid middle token stops the span), put it behind a clearly named option that defaults to intended behavior, and write the difference in the notes.

### Step 7: Matcher (`matcher.rs`)
- `MatchOptions` with every option in R8.8 and QuickUMLS's defaults: threshold 0.7, Jaccard, window 5, min_match_length 3, overlapping_criteria score, accepted_semtypes none (accept all), keep_uppercase false, best_match true, ignore_syntax false.
- Reference sections 6 and 7: per-span candidates, semantic-type filter, one entry per concept keeping the highest similarity, group sorting, and best-match selection with half-open interval overlap.
- Two entry points: one that takes text and `Token`s, and one that takes text and uses the simple tokenizer.
- Output: match groups, each with entries holding start, end (bytes), span text, matched term, concept ID, similarity, semantic types and preferred flag.

### Step 8: Fixtures and end-to-end tests
- Create `crates/core/tests/fixtures/synthetic/MRCONSO.RRF` and `MRSTY.RRF`. Use made-up concept IDs in the range `C9000001`–`C9999999` and term strings you write yourself. Do not copy rows from any real UMLS release. Include: multi-word terms, a concept with several synonyms, one term shared by two concepts, preferred and non-preferred rows, a non-English row, duplicate rows, non-ASCII terms (accents), an all-caps abbreviation, and concepts with two semantic types.
- End-to-end tests over short sentences that exercise: each similarity measure, thresholds, window limits, min_match_length, stopwords at span edges, negation words at the start, determiners inside spans, dashes inside spans, `keep_uppercase`, the semantic-type filter, both overlapping criteria, best_match on and off, and ignore_syntax on and off.
- For each end-to-end test, write the expected result by following the reference document by hand, and say which sections in a comment.

## Done when

All of these pass from the repo root:
```
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace --exclude speed-metal-oxide-python
```
And the Python checks still pass (they shouldn't be affected):
```
uv sync
uv run ruff format --check
uv run ruff check
uv run pyright
uv run pytest
uv run python -m mypy.stubtest speed_metal_oxide._core
```

## Notes file

Write `docs/notes/M1-core-matcher.md` with these sections:
- **Summary:** what was built, module by module, in a few lines each.
- **Public API:** the main types and functions.
- **Deviations from the reference:** every place the behavior differs from QuickUMLS on purpose or by necessity, and why.
- **Dependencies added:** with versions.
- **Questions:** anything that needs a maintainer decision.
- **Suggested next steps.**

Then stop. Don't start M2.
