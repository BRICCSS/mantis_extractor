# M7a Part C: Start offsets after invisible formatting characters

## Summary

Fixed. A span from the built-in tokenizer that began with an invisible formatting character after a space reported its start at the space, one character before its text. Now a candidate span's interval is trimmed together with its text, so `text[start:end]` always equals the reported text.

- The cause was in span generation (`SpanRules::visit_spans` in `crates/core/src/spans.rs`), not the tokenizer or the bindings.
- Token boundaries are unchanged, and so is the index.
- The new tests failed before the fix and pass after it: two in Rust at the matcher level, one at the span level, and 19 parametrized cases in Python.
- On the UMLS machine, M7's whole-corpus check now finds 0 mismatches, where it found 1 before. That check covers every entry, Mantis Extractor's own tokenizer, all 4,392 MedMentions documents, Jaccard 0.7, no type filter.

## Cause

`SimpleTokenizer` splits text at UAX #29 word boundaries. Rule WB4 attaches format characters (Word_Break `Format`, `Extend` and `ZWJ`) to the character before them, including a space.

So in `"a ‎using b"` the segments are `"a"`, `" ‎"`, `"using"` and `"b"`. The second segment isn't all whitespace, so it becomes a token whose text starts with a space, rather than whitespace after `"a"`.

`visit_spans` built a span from that token as:
- start: the token's start, which is the space;
- end: the last token's end;
- text: the span's text with `trim()` applied, which removed the space.

The text and the interval no longer agreed. The bindings convert the byte interval to character offsets correctly; they just received an interval one character wide of the text.

Characters affected, from the tests:
- U+200C, U+200D, U+200E, U+200F, U+2060, U+FEFF, U+00AD and U+061C after a space.
- Not U+200B. Its Word_Break value isn't one that WB4 attaches, so it stays its own segment.
- With best match on, the plain span without the mark usually wins, which hides the bug. That is why M7 saw it once in 11.3 million entries.

Combining marks after a space (Word_Break `Extend`, for example U+0301) form the same kind of token. The fix covers them by construction; they aren't in the test list.

## Fix

In `visit_spans`, unless `ignore_syntax` is set, the interval `[first.start, last.end)` is trimmed of leading and trailing whitespace before anything else:
- The span's `start`, `end`, text and `char_length` all come from the trimmed interval.
- A span that is all whitespace is skipped.
- The determiner case (`pos == "DET"`) keeps its joined text and uses the same trimmed interval.
- With `ignore_syntax`, nothing changes. The text there was never trimmed, so its interval and text already agreed.

When no span starts or ends with whitespace inside a token, nothing changes. That covers every spaCy token and every built-in token except the ones above. The full Rust and Python suites pass unchanged.

## Tests

- `crates/core/src/spans.rs`, `interval_is_trimmed_with_the_text`:
  - The built-in tokenizer yields `" ‎"` as one token.
  - Every span's interval slices to its text, and its `char_length` matches.
  - The M7 case is (2, 12), not (1, 12).
  - Syntax-blind spans keep the untrimmed interval and text.
- `crates/core/tests/core_matcher.rs`:
  - `offsets_cover_the_reported_text_after_invisible_characters`: nine characters × eight contexts, with best match on and off. The contexts are after one space, after two spaces, at the start of the text, after a comma, inside brackets, before a two-word term, inside a two-word term, and after a word. Every entry's byte interval must slice to its span text.
  - `span_after_space_and_mark_starts_at_the_mark`: the exact intervals for the M7 case.
- `tests/python/test_matcher.py`:
  - `test_offsets_slice_to_text_after_invisible_characters`: the same characters and six of the contexts, in Python string indices, with best match on and off.
  - `test_span_after_space_and_mark_starts_at_the_mark`: the exact character offsets for the M7 case.
- **Before the fix:** both Rust matcher tests and 9 of the Python cases failed. U+200B passed throughout, and so did every case with best match on. The only wrong value in each failure was `start`, one before the text.
- **Whole-corpus check:** M7's scan from the notes, rerun with this build through `uv run`, found 0 mismatches in 104 s with 8 worker processes.
- **Checks:** all nine AGENTS.md commands and `uv run pytest tools/accuracy` pass (Rust 127 tests, Python 125 passed and 1 skipped).

## Deviations

1. **`char_length` and `end` are trimmed too, not only the start.** The task said to fix the reported start. Trimming only the start would leave `char_length` counting a space that isn't in the span, and would leave the same bug in place at the end for any supplied token with trailing whitespace.
   - `char_length` feeds `min_match_length` and the `length` overlap criterion, so for the affected spans those now count the span's own characters.
   - No other span changes.
2. **The scan in step 4 ran through `uv run`**, with the package built from this branch, rather than in the `mantis-compare` environment, which still has M7's wheel. It needs only the matcher and the MedMentions texts.

## Questions

1. **Should `SimpleTokenizer` stop attaching format characters to whitespace?** For example, it could move the leading whitespace of such a segment into the previous token's `whitespace_after`. That would give cleaner tokens, but it changes token boundaries, which the task ruled out (D2). Nothing found here needs it.
