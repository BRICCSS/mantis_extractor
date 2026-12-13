# PyRuSH logging: observations for an upstream PR

Draft for the maintainer, to set up a PR or issue on PyRuSH. Gathered from what X1 and X1a already found. **No new measurements were taken:** the speed cost has not been measured, and the work still to do is listed at the end. Everything below the line can be passed to whoever does the PyRuSH work.

**Status (2026-12-12): fixed on PyRuSH's main branch, not yet released.** Commit [5e12ff1](https://github.com/medspacy/PyRuSH/commit/5e12ff1c2490436715c08e6170ee7ed848d29946) in https://github.com/medspacy/PyRuSH, "Disable PyRuSH logging by default and stop logging token text", is merged. It covers suggested fixes 1–3 below:

- `PyRuSH/__init__.py` calls `logger.disable("PyRuSH")` at import, so nothing prints unless the application calls `logger.enable("PyRuSH")`. Worker processes import PyRuSH again, so this holds with `n_process > 1` too.
- `PyRuSH/StaticSentencizerFun.pyx` no longer has per-token or per-gap debug calls, including the `Token/tag mapping` dump. Per-document messages use `logger.opt(lazy=True)` and give only offsets, counts and sentence-start indices, never token text. One eager message per call is left (number of documents and `max_sentence_length`).
- New `tests/test_logging.py`: nothing printed by default, in the main process or with `n_process=2`, and no token text in PyRuSH's messages when logging is enabled. The commit says sentence boundaries are unchanged from 1.0.13.
- `__version__` goes from 1.0.13 to 1.0.14, and the README has a new "Logging" section and a "1.0.14 (unreleased)" entry.

What remains: the PyRuSH 1.0.14 release with wheels for every platform (fix 4), then the medspaCy release that requires it (see "Release order"). The medspacy/PyRuSH releases page had no releases on 2026-12-12. The speed measurement below is still not done.

---

## Summary

PyRuSH 1.0.13's Cython sentencizer (`PyRuSH/StaticSentencizerFun.pyx`) logs every document, and many individual tokens, at DEBUG level through loguru. That causes two problems:

1. **Token text from the input is written to stderr by default.** loguru's default handler writes DEBUG and above to stderr, and PyRuSH doesn't disable its logger. So a medspaCy pipeline with PyRuSH prints note text, token by token, unless the application calls `logger.remove()` or `logger.disable("PyRuSH")`. In clinical NLP that text is often protected health information. It ends up in console output, job logs and CI logs. This is the more serious problem.
2. **Probably a speed cost on every document,** even when nothing is printed. The log messages are eager f-strings, and some build a list over every token of the document. Python evaluates them before `logger.debug` is called, so the cost stays even after the handler is removed. Not measured yet.

`PyRuSH/RuSH.py` already does this the cheap way, with `self.logger.opt(lazy=True).debug(...)`. The Cython file doesn't.

## Environment where it was seen

- Windows 11, Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1, **PyRuSH 1.0.13** (`pyrush-1.0.13`, which requires `loguru`), from the `medspacy_pyrush` component in the default `medspacy.load()` pipeline.
- PyRuSH's main branch has since changed this (see the status at the top). No release after 1.0.13 yet.

## What was seen

- **X1 (MIMIC-IV throughput), while setting up the pipeline:** `medspacy.load()` with PyRuSH printed DEBUG lines for every document to stderr. The benchmark scripts call `loguru.logger.remove()` before running. See `tools/mimic/run.py` ("PyRuSH logs every token at DEBUG"). X1's measured runs then left PyRuSH out of the pipeline altogether, because the concept extractor doesn't need sentences.
- **X1a (`n_process` investigation):** a spawned worker process doesn't inherit `logger.remove()` from the parent. So with `nlp.pipe(n_process > 1)`, every worker logs to stderr again. A failing test's stderr showed lines like:

  ```
  DEBUG | PyRuSH... [cpredict_split_gaps|call_id=7] Token/tag mapping: [(Patient, True), (denies, False), (chest, False), (pain, False), (., False), ...]
  ```

  The text was synthetic, but the line format shows that real input text goes into the log. Calling `logger.remove()` in each worker isn't something users can easily do with `nlp.pipe`.

## Where the logging is (PyRuSH 1.0.13, installed source)

`PyRuSH/StaticSentencizerFun.pyx` has 19 `logger.debug(...)` calls, all eager f-strings (`from loguru import logger` on line 1). They are in `cpredict_merge_gaps` (from line 19) and `cpredict_split_gaps` (from line 108), inside the loop over documents, and many inside the loops over tokens and gaps. Examples:

| Line | Where | What it formats |
|---|---|---|
| 22 | once per call | `len(docs)`, `max_sentence_length` |
| 29 | once per document | every span's `(begin, end)`, as a list |
| 40, 52, 55, 69, 73, 79, 100 | per sentence start or gap token, `cpredict_merge_gaps` | the token's text (`'{token.text}'`) and offset |
| 104 | once per document | the index of every sentence start, as a list |
| 134–184 | per gap and per sentence-start token, `cpredict_split_gaps` | token text and offsets |
| 188 | once per document, `cpredict_split_gaps` | `str([(d, l) for d, l in zip(list(doc), doc_guesses)])`: **every token of the document with its tag** |

Line 188 alone builds a list of every token and turns it into one string, for every document, whatever the log level.

`PyRuSH/RuSH.py` (lines 79, 82, 154) uses `self.logger.opt(lazy=True).debug(...)`, so its messages are built only when a handler would print them.

## Suggested fix (for the PR to confirm)

1. **Stop the library from logging by default.** loguru's documentation tells libraries to call `logger.disable("<package>")` at import, so the application decides with `logger.enable("PyRuSH")`. In `PyRuSH/__init__.py`, add `logger.disable("PyRuSH")`. This fixes the text-in-stderr problem for every user, including in worker processes, because each worker imports PyRuSH again.
2. **Make the hot-path messages free when disabled.** In `StaticSentencizerFun.pyx`, take out the per-token and per-document f-strings, or move them behind a module-level flag such as `cdef bint _DEBUG = False`, or use `logger.opt(lazy=True).debug("... {}", lambda: ...)` as `RuSH.py` already does. `logger.disable()` alone stops the printing, but the f-strings are still evaluated before the call.
3. **Don't log input text, even at DEBUG.** Offsets and counts are enough to debug sentence boundaries. Token text in a log is easy to leak when the input is clinical notes. If the text is wanted for development, keep it behind an explicit opt-in.
4. **Rebuild the Cython extension and check the wheels.** The `.pyx` file compiles to `StaticSentencizerFun.cpp` and a `.pyd` or `.so`, so the change needs a new build and release on every platform PyRuSH ships wheels for.

## What still needs measuring (not done here)

- **Speed:** time `medspacy_pyrush` per document with and without the change, on short and long documents. Compare three settings: the default handler, `logger.remove()`, and the fixed build. The only PyRuSH timing on hand is from Speed Metal Oxide's M10a benchmark: about **43 ms per document** for PyRuSH in a `spacy.blank("en")` + PyRuSH + context pipeline, Python 3.12, spaCy 3.8.18 (`docs/notes/M10a-umls-benchmarks.md`, P6). That run didn't remove loguru's handler (`tools/compare/time_spacy.py` doesn't), so it includes the logging cost. How much of the 43 ms is logging is unknown.
- **Output:** check that sentence boundaries are identical before and after the change, on the same documents.
- **Upstream state:** fixed on main in commit 5e12ff1 (checked 2026-12-12). Check for the 1.0.14 release.
- **Other loguru users** in the medspaCy stack. Only PyRuSH was seen logging.

## Release order

The maintainer plans a medspaCy release that replaces the QuickUMLS component with Speed Metal Oxide, and Speed Metal Oxide's release waits for it. So the order is:

1. A PyRuSH release with this fix (merged on main; 1.0.14 not yet released).
2. A medspaCy release that requires it (`pyrush>=` the fixed version) and includes the lambda fix in [X1a-medspacy-issue-draft.md](X1a-medspacy-issue-draft.md).
3. Then Speed Metal Oxide's release.
