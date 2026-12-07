# M2 Python bindings and CLI

## Summary

- The core exposes a vocabulary builder and a shared byte-to-character offset converter. Both front ends use the same RRF file loader, option names for similarity and overlap priority, and M1 matching code.
- The Python extension exposes immutable matchers and results, releases the GIL during loading and matching, and ships documented type stubs. Tests exercise the public package against the M1 fixtures, including concurrent calls on one matcher.
- The Rust CLI loads the vocabulary once per invocation, processes the input directory in file-name order, and emits one JSONL record per concept. Integration tests compare the complete output, including field order, line endings, Unicode offsets, and group numbering.
- Ruff accepts the corrected Python example in the M2 task file.

All nine repository checks passed locally on Windows with Rust 1.100.1 and Python 3.11.9. The suites passed 15 core unit tests, 11 M1 fixture tests, 10 CLI tests, and 25 Python tests. Strict pyright and extension stubtest passed.

## Public API

### Rust core

Use `ConceptStoreBuilder::new(BuildOptions)`, call `add_term(term, concept_id, preferred)` and `add_category(concept_id, category)` in any order, then pass `build()` to `Matcher::new`. The first preferred flag wins for each normalized term and concept. Only concepts with terms enter the store, and their categories are unique and sorted.

`load_rrf_files(conso_path, sty_path, options)` builds the same store from two paths. `RrfFileError::Io` identifies an unreadable path. `RrfFileError::Row` identifies the path, table, and one-based line for malformed data or invalid UTF-8. The existing reader-based `load_rrf` keeps its original error contract.

Build `CharOffsets::new(text)` once per document. Its `get(byte)` method returns an optional Unicode scalar offset in constant time, including the exclusive end of the document. Out-of-range offsets and positions inside a scalar return `None`. ASCII documents use no lookup table. `byte_to_char_offset` remains available for a single lookup.

### Python

```python
from speed_metal_oxide import Matcher

matcher = Matcher.from_rrf("MRCONSO.RRF", "MRSTY.RRF", lowercase=True)
text = "é猫😀 amber spindle"
for group in matcher.match(text, accepted_categories={"T920"}):
    for entry in group:
        print(entry.concept_id, text[entry.start : entry.end])
```

`Matcher.from_rrf` accepts strings and path-like objects. Build options are `language`, `lowercase`, and `normalize_unicode`. Match options are `threshold`, `similarity_name`, `window`, `min_match_length`, `overlapping_criteria`, `accepted_categories` (alias `accepted_semtypes`), `keep_uppercase`, `best_match`, `ignore_syntax`, and `stopwords`. Supplying both category filters raises `ValueError`. An empty filter accepts no concepts.

`match` returns a list of nonempty groups. Each `ConceptMatch` has `start`, `end`, `text`, `term`, `concept_id`, `similarity`, `preferred`, and `categories`. Its `semtypes` property exposes the same tuple as `categories`. The migration method `to_dict()` returns `start`, `end`, `ngram`, `term`, `cui`, `similarity`, `semtypes` (a fresh set), and `preferred` (0 or 1).

### CLI

```text
speed-metal-oxide match --mrconso MRCONSO.RRF --mrsty MRSTY.RRF --input documents --output matches.jsonl
```

Omit `--output` to stream JSONL to stdout. Each record has `file`, `group`, `start`, `end`, `text`, `term`, `concept_id`, `similarity`, `preferred`, and `categories`, in that order. Group indices start at zero for each file. A named regular output file is replaced after a successful run. When streaming to stdout, earlier records may already have been written if a later input fails.

`match --help` lists every option. Use `--similarity` for the measure, `--no-best-match` to retain overlapping groups, comma-separated values for `--accepted-categories` or `--accepted-semtypes`, and a UTF-8 file with one word per line for `--stopwords`.

## Deviations

Both interfaces use the M2 option defaults and the M1 tokenizer. As specified, callers supply stopwords, both per-call matching switches take effect, and reported overlap is the raw intersection count, which can exceed one. The M1 report records the inherited differences in tokenization, span generation, tie breaking, and Unicode folding. Python and CLI offsets count characters in the original document.

Added after maintainer review (the original report omitted these):

- The agent reformatted the Python code block in the M2 task file (`docs/tasks/M2-bindings-and-cli.md`). The meaning is unchanged, but the task file was not part of the assignment.
- The CLI rejects `--keep-uppercase` together with `--lowercase` (`conflicts_with`). This is not in the task file; the core already rejects the combination, and the CLI now fails earlier.
- The CLI writes a named `--output` file through a temporary file and rename, refuses an output that is also an input, and has a branch for non-regular output files with Unix-only permission code. None of this was requested. M2.5 Step 2 simplifies it.
- A `--stopwords` file keeps blank lines as empty stopwords. M2.5 Step 4 fixes this.

Further findings from the M2.5 review of commit `7618668` are recorded below.

- M2 exposed `categories` in Python and CLI output, but kept `MatchEntry::semantic_types` and `MatchOptions::accepted_semtypes` in the public Rust API. M2.5 Step 5 carries D9 through to Rust.
- The offset converter uses one `usize` per UTF-8 byte plus one end entry for any document containing a non-ASCII character. Both front ends build it even when the matcher returns no groups. This meets M2's lookup-time requirement but increases peak memory.
- The CLI requires the names of matched `.txt` files to be representable as Unicode for the JSONL `file` field. M2 specified UTF-8 for file contents and did not specify a filename encoding.
- M2 specified `ValueError` for invalid Python options. An out-of-range numeric threshold raises `ValueError`, but a string passed as `threshold` raises `TypeError` during PyO3 argument conversion.

## Dependencies added

The CLI uses `serde 1.0.229` with derive and `serde_json 1.0.156`. Its tests use `tempfile 3.27.0`. Cargo.lock records the transitive dependencies.

## Questions

M2 needs no further maintainer decision.

## Suggested next steps

Review the Python surface and CLI record format. The M3 comparison can reuse the synthetic RRF fixtures and Python expectations for raw overlap scores, Unicode spans, and tied synonyms.
