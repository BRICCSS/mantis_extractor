# Draft medspaCy issue: lambda extension getters break `nlp.pipe(n_process > 1)` under spawn

Draft for the maintainer to file on https://github.com/medspacy/medspacy/issues. Not filed. The background is in [X1a-n-process-investigation.md](X1a-n-process-investigation.md). Everything below the line is the issue text. Instructions for whoever receives this draft are in [Handing off the issue drafts](X1a-n-process-investigation.md#handing-off-the-issue-drafts).

---

## Title

`import medspacy` breaks `nlp.pipe(n_process > 1)` on Windows and macOS (lambda extension getters can't be pickled)

## Summary

`medspacy/_extensions.py` registers 11 extension getters as lambdas, and `medspacy/__init__.py` registers them at import time. spaCy's `nlp.pipe(n_process > 1)` pickles every registered extension and sends it to each worker process. A lambda can't be pickled, so `nlp.pipe` raises `PicklingError` wherever worker processes are started with **spawn** or **forkserver**:

- Windows and macOS, every Python version (spawn is the default);
- Linux from Python 3.14 (forkserver became the default);
- anywhere `multiprocessing.set_start_method("spawn")` is used, for example with CUDA.

It affects **every spaCy pipeline in a process that has imported medspaCy**, including `spacy.blank("en")` with no medspaCy component. medspaCy's components are fine. With only the 11 lambdas replaced by module-level functions, the full default `medspacy.load()` pipeline (PyRuSH, target matcher, ConText, sectionizer) runs with `n_process=2` and gives the same output as a serial run.

This is the Windows problem left in #36. Its last comment says the scaling test "is passed under linux" but has "Still has some issue under windows although". Linux up to Python 3.13 starts workers with fork, which pickles nothing, so Linux CI didn't show it.

## Environment

- Windows 11 Pro, Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1 (from PyPI).
- On `master`, `medspacy/_extensions.py` has the same 11 lambdas, and `_version.py` says 1.3.1, as of 2026-12-11.
- The reproduction forces spawn, so it gives the same result on Linux and macOS.

## Reproduce

```python
"""medspaCy: nlp.pipe(n_process > 1) fails when processes are started with spawn."""

import multiprocessing as mp
import pickle

import spacy
from spacy.tokens.underscore import Underscore

import medspacy  # registers medspaCy's extensions at import time

TEXTS = ["Patient denies chest pain. History of diabetes."] * 8

if __name__ == "__main__":
    mp.set_start_method("spawn", force=True)
    print("medspacy", medspacy.__version__, "spacy", spacy.__version__)

    # 1. The cause, with no multiprocessing at all.
    try:
        pickle.dumps(Underscore.get_state())
        print("extension state pickles: yes")
    except Exception as e:
        print(f"extension state pickles: no ({type(e).__name__}: {e})")

    # 2. The symptom. Any pipeline fails, even one with no medspaCy component.
    nlp = spacy.blank("en")
    try:
        docs = list(nlp.pipe(TEXTS, n_process=2, batch_size=2))
        print("nlp.pipe(n_process=2): ok,", len(docs), "docs")
    except Exception as e:
        print(f"nlp.pipe(n_process=2): {type(e).__name__}: {e}")
```

**Actual (1.3.1):**

```
medspacy 1.3.1 spacy 3.8.18
extension state pickles: no (PicklingError: Can't pickle <function <lambda> at 0x...>: attribute lookup <lambda> on medspacy._extensions failed)
nlp.pipe(n_process=2): PicklingError: Can't pickle <function <lambda> at 0x...>: attribute lookup <lambda> on medspacy._extensions failed
```

The worker process that was starting also prints `EOFError: Ran out of input` on stderr: it received an incomplete pickle.

**Expected (with the fix below):**

```
medspacy 1.3.1 spacy 3.8.18
extension state pickles: yes
nlp.pipe(n_process=2): ok, 8 docs
```

## Cause

1. `medspacy/__init__.py` ends with a bare `set_extensions()` call. Every `Token`, `Span` and `Doc` extension in `_extensions.py` is registered as soon as `medspacy` is imported.
2. Eleven of those getters are lambdas:
   - In `_span_extensions`: `section`, `section_span`, `section_category`, `section_title`, `section_body`, `section_parent` and `section_rule`, each `lambda x: x[0]._.<name>`.
   - In `_doc_extensions`: `ent_data`, `section_data`, `doc_data` and `context_data`, each `lambda doc: get_data(doc, "<kind>")`.
   - The `Token` extensions have none.
3. In `Language._multiprocessing_pipe`, spaCy passes `Underscore.get_state()` to each `mp.Process`. That is every registered extension dictionary, getters included. spaCy added this in explosion/spaCy#5006 to fix explosion/spaCy#4903, where custom attributes were missing in spawned workers.
4. Under spawn and forkserver, `Process.start()` pickles its arguments in the parent. Pickle stores a function by module and qualified name, and `<lambda>` can't be looked up, so `start()` raises.

Plain spaCy behaves the same way with any lambda getter, and a module-level getter works. So the fix belongs in medspaCy's registrations, not in its components.

## Fix

Replace the 11 lambdas with module-level functions. The diff is against 1.3.1; line numbers on `master` may differ.

```diff
--- a/medspacy/_extensions.py
+++ b/medspacy/_extensions.py
@@ -241,4 +241,61 @@ def get_data(doc, dtype=None, attrs=None, as_rows=False):
 
 
+# Extension getters are module-level functions, not lambdas, so that spaCy can pickle them
+# when nlp.pipe(n_process > 1) starts its worker processes with spawn or forkserver.
+def _span_section(span):
+    """Get `span._.section` from the span's first token."""
+    return span[0]._.section
+
+
+def _span_section_span(span):
+    """Get `span._.section_span` from the span's first token."""
+    return span[0]._.section_span
+
+
+def _span_section_category(span):
+    """Get `span._.section_category` from the span's first token."""
+    return span[0]._.section_category
+
+
+def _span_section_title(span):
+    """Get `span._.section_title` from the span's first token."""
+    return span[0]._.section_title
+
+
+def _span_section_body(span):
+    """Get `span._.section_body` from the span's first token."""
+    return span[0]._.section_body
+
+
+def _span_section_parent(span):
+    """Get `span._.section_parent` from the span's first token."""
+    return span[0]._.section_parent
+
+
+def _span_section_rule(span):
+    """Get `span._.section_rule` from the span's first token."""
+    return span[0]._.section_rule
+
+
+def _doc_ent_data(doc):
+    """Get `doc._.ent_data`: `get_data(doc, "ents")`."""
+    return get_data(doc, "ents")
+
+
+def _doc_section_data(doc):
+    """Get `doc._.section_data`: `get_data(doc, "section")`."""
+    return get_data(doc, "section")
+
+
+def _doc_doc_data(doc):
+    """Get `doc._.doc_data`: `get_data(doc, "doc")`."""
+    return get_data(doc, "doc")
+
+
+def _doc_context_data(doc):
+    """Get `doc._.context_data`: `get_data(doc, "context")`."""
+    return get_data(doc, "context")
+
+
 def data_to_rows(data):
     """Unzip column-wise data from doc._.data into rows"""
@@ -285,11 +342,11 @@ _span_extensions = {
     "context_attributes": {"getter": get_context_attributes},
     "any_context_attributes": {"getter": any_context_attribute},
-    "section": {"getter": lambda x: x[0]._.section},
-    "section_span": {"getter": lambda x: x[0]._.section_span},
-    "section_category": {"getter": lambda x: x[0]._.section_category},
-    "section_title": {"getter": lambda x: x[0]._.section_title},
-    "section_body": {"getter": lambda x: x[0]._.section_body},
-    "section_parent": {"getter": lambda x: x[0]._.section_parent},
-    "section_rule": {"getter": lambda x: x[0]._.section_rule},
+    "section": {"getter": _span_section},
+    "section_span": {"getter": _span_section_span},
+    "section_category": {"getter": _span_section_category},
+    "section_title": {"getter": _span_section_title},
+    "section_body": {"getter": _span_section_body},
+    "section_parent": {"getter": _span_section_parent},
+    "section_rule": {"getter": _span_section_rule},
     "contains": {"method": span_contains},
     "target_rule": {"default": None},
@@ -307,8 +364,8 @@ _doc_extensions = {
     "get_data": {"method": get_data},
     "data": {"default": None},
-    "ent_data": {"getter": lambda doc: get_data(doc, "ents")},
-    "section_data": {"getter": lambda doc: get_data(doc, "section")},
-    "doc_data": {"getter": lambda doc: get_data(doc, "doc")},
-    "context_data": {"getter": lambda doc: get_data(doc, "context")},
+    "ent_data": {"getter": _doc_ent_data},
+    "section_data": {"getter": _doc_section_data},
+    "doc_data": {"getter": _doc_doc_data},
+    "context_data": {"getter": _doc_context_data},
     "to_dataframe": {"method": to_dataframe},
 }
```

Notes for whoever implements it:

- **The getters must be defined at module level, under a fixed name.** A worker re-imports `medspacy._extensions` and looks each getter up by name. Functions created inside another function, or added to `globals()` at run time, pickle in the parent but fail in the worker with `EOFError` or `AttributeError`.
- **`functools.partial` also works** if the wrapped function is at module level, for example `functools.partial(get_data, dtype="ents")`. I checked that it pickles. I used named functions because they match the file's existing style and read better in tracebacks.
- **The private names avoid confusion** with existing public functions such as `get_section_spans` and `get_section_title_spans`. They add nothing to the public API.
- **Search the rest of the package.** Other modules may register extensions or keep lambdas in component state, for example with `grep -rn "lambda" medspacy/`. In 1.3.1 these 11 were the only ones that blocked `nlp.pipe(n_process=2)` with the default `medspacy.load()` pipeline plus the sectionizer.
- **Optional, for users with their own extensions:** say in the docs that custom extension getters must be module-level functions for `n_process > 1`.

## Tests

Both tests fail on 1.3.1 and pass with the fix. The first catches a regression even in Linux-only CI, because it doesn't depend on the start method. The second covers the whole path in a fresh interpreter with spawn forced.

```python
# tests/test_multiprocessing_pickle.py
import pickle
import subprocess
import sys
import textwrap

import medspacy  # noqa: F401  (registers the extensions)
from spacy.tokens.underscore import Underscore


def test_extensions_pickle():
    # spaCy pickles every registered extension for nlp.pipe(n_process > 1) under spawn
    # and forkserver, so a lambda getter breaks every pipeline in the process.
    pickle.dumps(Underscore.get_state())


def test_pipe_n_process_with_spawn():
    # Runs in a fresh interpreter with spawn forced, so this also covers Linux CI.
    code = textwrap.dedent(
        """
        import multiprocessing as mp
        import medspacy
        if __name__ == "__main__":
            mp.set_start_method("spawn", force=True)
            nlp = medspacy.load()
            texts = ["Patient denies chest pain. History of diabetes."] * 8
            serial = [[(s.start, s.end) for s in d.sents] for d in nlp.pipe(texts)]
            parallel = [[(s.start, s.end) for s in d.sents] for d in nlp.pipe(texts, n_process=2, batch_size=2)]
            assert serial == parallel
            print("ok")
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=300
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.strip().endswith("ok")
```

On failure, the second test's stderr ends with PyRuSH's DEBUG log lines from the workers, so the `PicklingError` may be further up. If that makes failures hard to read, search `result.stderr` for `PicklingError` in the assertion message.

## Verified

All runs were on Windows 11, Python 3.12.16, spaCy 3.8.18, with a copy of medspaCy 1.3.1 patched as in the diff. The patched copy was placed first on `PYTHONPATH`, with the `resources/` folder copied next to it.

| Check | 1.3.1 | With the fix |
|---|---|---|
| `pickle.dumps(Underscore.get_state())` after `import medspacy` | `PicklingError` | ok |
| `spacy.blank("en")` with `n_process=2`, after `import medspacy` | `PicklingError` | ok, same as serial |
| `medspacy.load()` with PyRuSH, target matcher and ConText, `n_process=2` | `PicklingError` | ok, same as serial |
| The above plus the sectionizer, `n_process=2` (sentences and section spans compared) | `PicklingError` | ok, same as serial |
| The 7 `Span` section getters on a sectioned note, compared as strings | | identical to 1.3.1 |
| The two tests above | 2 failed | 2 passed |

Not verified:
- Linux on Python 3.13 or older (fork, expected to pass before and after the fix).
- Linux on Python 3.14 (forkserver, expected to fail before the fix and pass after).
- macOS.
- The `master` branch itself. The 11 lambda lines were checked on `master` by reading the file.

## Related

- #34, "Can't run spacy efficiently with sectionizer turned on": the same class of `PicklingError`, closed in favour of #36.
- #36, "Enable multiprocessing in all core components of medspaCy": closed 2025-03-19, with the last comment saying it "passed under linux" but has "Still has some issue under windows".
- PR #310 ("Simple scale") and PR #326 ("Release: CI/CD Improvements and Scaling Features"): multiprocessing tests and notebooks, and CI on `windows-latest`. Worth checking whether `tests/scaling` uses `nlp.pipe(n_process > 1)` on Windows. Its code comment "# Use a single process for Windows compatibility" suggests it avoids this.
- explosion/spaCy#5006 and #4903: why spaCy pickles the extension state.

**A separate spaCy problem, not part of this fix.** When a worker fails to start, `nlp.pipe` raises, but the text batches it has already queued for the workers stay in `multiprocessing.Queue` buffers. The interpreter then can't exit, because a process waits at exit until its queued data is flushed, and no worker reads it. With short texts the data fits in the pipe buffer and the process exits normally. With clinical-note-sized batches it hangs after printing the error. It happens with any getter that can't be pickled, with no medspaCy at all, so it belongs in a spaCy issue. This fix removes medspaCy's trigger for it.
