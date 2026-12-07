# M2: Python bindings and basic CLI

**Assigned to:** whichever agent the maintainer chooses (expected: OpenAI Codex, local mode).
**Read first:** [AGENTS.md](../../AGENTS.md), [requirements.md](../requirements.md), [decisions.md](../decisions.md), [reference/quickumls-behavior.md](../reference/quickumls-behavior.md), and the M1 report in [notes/M1-core-matcher.md](../notes/M1-core-matcher.md).

## Goal

Make the M1 core matcher usable from Python and from the command line:
- a typed Python API in `speed_metal_oxide` that loads RRF files and matches text, returning character offsets;
- a Rust CLI that matches a directory of `.txt` files and writes JSONL;
- a small public core API for building a concept store from any vocabulary, which the RRF loader then uses.

Matching behavior does not change. Every M1 test must still pass unchanged.

## Decisions already made for M2

These were settled by the maintainer. Follow them; don't reopen them.

- **Result type:** one frozen Python class per match with general field names (below), plus a `to_dict()` that returns QuickUMLS's keys for people migrating scripts. No vocabulary-specific metadata dictionary yet; it can be added later as a new field without breaking anyone.
- **Semantic types (D9):** the field is `categories`; `semtypes` is an alias that returns the same value. The same applies to the filter option: `accepted_categories`, with `accepted_semtypes` as an alias.
- **Overlap score:** keep QuickUMLS's behavior. The reported overlap similarity is the raw intersection count and can exceed 1 (reference §3, §8 item 3). Do not "fix" it. Say so in the docstring of `similarity`.
- **GIL (R2.7):** release the GIL while loading and while matching.
- **CLI:** minimal. Load RRF, match a directory of `.txt` files, write JSONL. No other formats or subcommands yet.
- **Store builder:** add a public builder to the core so non-RRF vocabularies can be loaded later (R3.1). Python only gets the RRF loader in M2.

## Out of scope for M2

Do not do any of these. If you think one is needed, stop and write it under "Questions" in the notes file.
- The spaCy/medspaCy component, or accepting spaCy (or any caller-supplied) tokens from Python. M2 matches plain text with the built-in tokenizer.
- Any on-disk index format, memory mapping or serialization (D4 is open). The CLI rebuilds the index from RRF on each run.
- Several sources in one extractor (D1 is open).
- A default stopword list (R8.2 is open). Stopwords stay caller-supplied and empty by default.
- Making `Matcher` generic over `CandidateRetriever`, CPMerge, or other performance work (M8).
- Exposing the store builder in Python.
- Other vocabulary loaders (GeoNames, SKOS).
- Changes to matching behavior or to M1 tests.
- Changes to CI, `pyproject.toml`, workspace-level `Cargo.toml`, `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `AGENTS.md`, or the README.
- Wheels, release or publishing work.
- Any git commit, push or branch (see AGENTS.md).

## Allowed new dependencies

- `crates/cli`: `serde` (with `derive`) and `serde_json`.
- Dev-dependencies, any crate: `tempfile`.
- `crates/python`: none beyond the existing `pyo3`.
- `crates/core`: none.
- Python: no new runtime dependencies. No new dev dependencies.

Anything else: stop and ask. Add crate dependencies in the crate's own `Cargo.toml`, not the workspace manifest.

## Design constraints

- **Offsets:** Python and CLI output use character offsets (Python string indices), converted from the core's byte offsets at the boundary. Converting all offsets for one document must take time linear in the text length (plus sorting), not one scan from the start of the text per offset. Add the converter to the core so both the bindings and the CLI use it, and test it on non-ASCII text.
- **Thin bindings:** no matching logic in `crates/python` or `crates/cli`. They convert options, call the core and convert results.
- **Determinism (R8.6):** output order is the core's order. The CLI processes files in sorted file-name order.
- **Privacy (R12):** no network access. Errors and logs never contain input text or vocabulary text. File paths and line numbers are fine. The CLI's JSONL output contains span text by design; that's output, not logging.
- **No panics on input:** bad options, unreadable files, malformed RRF and non-UTF-8 text return errors (Python exceptions, or a CLI message and nonzero exit).
- **Types:** strict pyright must pass on the package and tests. Stubs in `_core.pyi` must match the extension exactly (stubtest).

## Steps

Do them in order. After each step, run the checks under "Done when" and fix failures before moving on.

### Step 1: Store builder (core)

- Add a public builder, for example `ConceptStoreBuilder`, created from `BuildOptions`, with methods to add a term for a concept (term text, concept ID, preferred flag) and a category for a concept, and a `build()` that returns a `ConceptStore`.
- The builder applies the same index normalization as the RRF loader (`BuildOptions::index_term`) and the same de-duplication: a (concept ID, normalized term) pair is stored once and the first preferred flag wins (reference §1).
- Categories for a concept with no terms are ignored, as in the RRF loader.
- Rewrite `load_rrf` on top of the builder. Its behavior and errors must not change; the M1 tests prove that.
- Name things generally (concept ID, category). Don't use UMLS names in the builder (D9).
- Add unit tests for the builder on its own, including de-duplication and the first-preferred rule.

### Step 2: Offset converter (core)

- Add a public helper that converts many byte offsets in one text to character offsets efficiently (for example, a struct built once per text, or a function over a sorted list of offsets). Keep `byte_to_char_offset` for single lookups.
- Offsets that are out of range or inside a scalar value are an error or `None`, never a panic.
- Unit tests with ASCII, accented Latin, CJK and emoji text.

### Step 3: Python bindings (`crates/python`)

Expose in `speed_metal_oxide._core`, re-export from `speed_metal_oxide`, and add to `_core.pyi`:

```python
class ConceptMatch:  # frozen
    start: int            # character offset, inclusive
    end: int              # character offset, exclusive
    text: str             # span text before normalization (QuickUMLS "ngram")
    term: str             # matched vocabulary term
    concept_id: str
    similarity: float     # reported score; overlap is a raw count (reference §3)
    preferred: bool
    categories: tuple[str, ...]   # sorted
    @property
    def semtypes(self) -> tuple[str, ...]: ...   # alias of categories
    def to_dict(self) -> dict[str, object]: ...  # QuickUMLS keys, see below

class Matcher:  # frozen; safe to share across threads
    @staticmethod
    def from_rrf(
        mrconso: str | os.PathLike[str],
        mrsty: str | os.PathLike[str],
        *,
        language: str = "ENG",
        lowercase: bool = False,
        normalize_unicode: bool = False,
    ) -> Matcher: ...

    def match(
        self,
        text: str,
        *,
        threshold: float = 0.7,
        similarity_name: Literal["jaccard", "dice", "cosine", "overlap"] = "jaccard",
        window: int = 5,
        min_match_length: int = 3,
        overlapping_criteria: Literal["score", "length"] = "score",
        accepted_categories: Iterable[str] | None = None,
        accepted_semtypes: Iterable[str] | None = None,  # alias; error if both are given
        keep_uppercase: bool = False,
        best_match: bool = True,
        ignore_syntax: bool = False,
        stopwords: Iterable[str] | None = None,
    ) -> list[list[ConceptMatch]]: ...
```

- The exact stub syntax is yours to choose (for example `@final` classes and read-only properties) as long as pyright strict and stubtest pass. Keep the names, defaults and return shapes above.
- Option names and defaults follow QuickUMLS (R8.8). `similarity_name` and `overlapping_criteria` are strings as in QuickUMLS; invalid values raise `ValueError`.
- `match` returns match groups in core order: a list of groups, each a non-empty list of `ConceptMatch`.
- `to_dict()` returns exactly QuickUMLS's keys and types: `start`, `end` (int), `ngram` (str), `term` (str), `cui` (str), `similarity` (float), `semtypes` (`set[str]`), `preferred` (int, 0 or 1).
- Release the GIL while reading RRF files and building the index, and while matching (PyO3 0.30: `Python::detach`). `Matcher` must be usable from several Python threads at once.
- Errors: unreadable files raise `OSError`; malformed RRF raises `ValueError` naming the file and line; invalid options raise `ValueError`. Messages never include text from the input or the vocabulary.
- Docstrings on every public class, method and attribute, in the stubs as well.

### Step 4: Python tests (`tests/python`)

Use the M1 fixtures in `crates/core/tests/fixtures/synthetic/` by path; don't copy them. Cover:
- loading, and at least the M1 end-to-end cases that don't need caller-supplied tokens, with the same expected results (cite the reference sections, as in M1);
- character offsets on text with accented letters, CJK and emoji before the match, checked with `text[m.start:m.end]`;
- `semtypes` equals `categories`; `accepted_semtypes` and `accepted_categories` filter the same; passing both raises `ValueError`;
- `to_dict()` keys and value types;
- overlap similarity above 1 is returned as-is;
- invalid option values, a missing file and a malformed RRF row raise the right exceptions, and their messages don't contain the bad row's text;
- several threads matching with one `Matcher` give the same results as one thread (correctness only; no timing).

### Step 5: CLI (`crates/cli`)

Add a `match` subcommand:

```
speed-metal-oxide match --mrconso PATH --mrsty PATH --input DIR [--output FILE]
    [--language ENG] [--lowercase] [--normalize-unicode]
    [--threshold 0.7] [--similarity jaccard|dice|cosine|overlap] [--window 5]
    [--min-match-length 3] [--overlapping-criteria score|length]
    [--accepted-categories T1,T2]   (alias: --accepted-semtypes)
    [--keep-uppercase] [--no-best-match] [--ignore-syntax]
    [--stopwords FILE]   (one stopword per line)
```

- Reads every `*.txt` file directly inside `--input` (not recursive), in sorted file-name order, as UTF-8.
- Writes JSONL to `--output` or stdout: one line per match entry, with `file` (file name), `group` (group index within that file, from 0), `start`, `end` (character offsets), `text`, `term`, `concept_id`, `similarity`, `preferred`, `categories`. Key order is fixed.
- Defaults match the Python API and QuickUMLS.
- A file that isn't valid UTF-8, or can't be read, stops the run with a message naming the file (not its contents) and a nonzero exit code. Same for RRF errors.
- `speed-metal-oxide --version` keeps working as today.
- Tests in `crates/cli/tests/`: run the binary on a temporary directory with two small text files and the M1 fixtures; check the JSONL lines exactly, including character offsets on non-ASCII text, file order, and an error case.

## Done when

All of these pass from the repo root:
```
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace --exclude speed-metal-oxide-python
uv sync
uv run ruff format --check
uv run ruff check
uv run pyright
uv run pytest
uv run python -m mypy.stubtest speed_metal_oxide._core
```

Run `uv sync` again after every change to Rust code the Python package uses.

## Notes file

Write `docs/notes/M2-bindings-and-cli.md` with these sections:
- **Summary:** what was built, crate by crate.
- **Public API:** the new core types and functions, the Python API and the CLI usage.
- **Deviations:** any place the Python API or CLI differs from this task file or from QuickUMLS's options, and why.
- **Dependencies added:** with versions.
- **Questions:** anything that needs a maintainer decision.
- **Suggested next steps.**

Then stop. Don't start M3.
