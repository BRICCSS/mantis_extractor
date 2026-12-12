# Draft spaCy issue: `nlp.pipe(n_process > 1)` hangs at exit when a worker can't be started

Draft for the maintainer to file on https://github.com/explosion/spaCy/issues. Not filed. The background is in [X1a-n-process-investigation.md](X1a-n-process-investigation.md). The medspaCy issue in [X1a-medspacy-issue-draft.md](X1a-medspacy-issue-draft.md) is about one trigger. This issue is about the hang, which any trigger causes. Everything below the line is the issue text. Instructions for whoever receives this draft are in [Handing off the issue drafts](X1a-n-process-investigation.md#handing-off-the-issue-drafts).

---

## Title

`nlp.pipe(n_process > 1)` raises and then the process never exits when a worker can't be started (queued batches block interpreter exit)

## Summary

`Language.pipe(n_process > 1)` can fail to start a worker process. For example, under spawn or forkserver the worker's arguments must be pickled, and a component or extension getter that holds a lambda can't be pickled. When that happens, spaCy raises the error correctly. But the batches it has already put on the workers' `multiprocessing.Queue`s are never read. A process that has put items on a `multiprocessing.Queue` waits at exit until its feeder thread has flushed them to the pipe. So whenever the queued text is larger than the pipe buffer, **the interpreter blocks forever at exit, after the exception has been handled**.

- **Short texts** fit in the pipe buffer, and the process exits normally.
- **Document-sized texts** (clinical notes, articles) don't fit, and the process hangs. A script then looks stuck, and a job in a batch system runs until it is killed.

The error itself is correct. Only the hang after it is the bug.

## Environment

- Windows 11 Pro, Python 3.12.16, spaCy 3.8.18.
- The reproduction forces spawn, so it should behave the same on Linux and macOS. Not tested there.
- Checked by reading spaCy's `master` `spacy/language.py` (2026-12-11): `_multiprocessing_pipe` still has no error handling around `proc.start()`, and no `cancel_join_thread` or `terminate`.

## Reproduce

```python
"""spaCy: nlp.pipe(n_process > 1) raises, then the process never exits."""

import multiprocessing as mp
import time

import spacy
from spacy.tokens import Token

if __name__ == "__main__":
    mp.set_start_method("spawn", force=True)
    Token.set_extension("x", getter=lambda t: t.text)  # can't be pickled for the workers
    nlp = spacy.blank("en")
    texts = ["word " * 4000] * 2000  # 20,000 characters each
    t = time.perf_counter()
    try:
        list(nlp.pipe(texts, n_process=2, batch_size=64))
    except Exception as e:
        print(f"raised after {time.perf_counter() - t:.1f} s: {type(e).__name__}")
    print("leaving main")
    # The interpreter now blocks at exit and never returns.
```

**Actual:** prints `raised after 0.9 s: PicklingError` and `leaving main`, then never exits. I killed it at 60 s. After `main` returns, `threading.enumerate()` shows one `QueueFeederThread` per worker still alive.

**Expected:** the same two lines, then the process exits with code 0.

The same hang happens with a component that can't be pickled instead of an extension. This is a component whose instance holds a lambda, added with `nlp.add_pipe`. It raises `AttributeError: Can't pickle local object` or `PicklingError`, then hangs. Changing `["word " * 4000] * 2000` to 100-character texts makes the process exit normally at both `n_process=2` and `n_process=24`.

## Cause

In `Language._multiprocessing_pipe` (`spacy/language.py`), the order is:

1. Create one `mp.Queue` per worker: `texts_q`.
2. `sender.send()` twice: this puts the first `2 × n_process` batches on the queues before any worker exists. Each queue gets two batches of `batch_size` texts.
3. Create the `mp.Process` objects, then `for proc in procs: proc.start()`.
4. Only after that, the `try:` / `finally:` that puts the sentinel, closes the queues and joins the workers.

Under spawn and forkserver, `proc.start()` pickles the process arguments in the parent: `self._ensure_doc_with_context`, `pipes`, the channels and `Underscore.get_state()`. If any of these can't be pickled, `start()` raises in step 3. The `finally:` in step 4 never runs, and nothing reads the batches put in step 2.

The Python docs explain the rest ([programming guidelines, "Joining processes that use queues"](https://docs.python.org/3/library/multiprocessing.html#programming-guidelines)):

> a process that has put items in a queue will wait before terminating until all the buffered items are fed by the "feeder" thread to the underlying pipe. (The child process can call the Queue.cancel_join_thread method of the queue to avoid this behaviour.)

The parent is that process. At interpreter exit, `multiprocessing` joins each queue's feeder thread. The feeder thread is blocked writing to a pipe whose reader never started, so the join never returns. With less data than the pipe buffer holds, the feeder thread finishes, and the process exits.

**Other failures could hang the same way.** Anything that raises between `sender.send()` and the `try:` would leave the same queued data behind. I tested only failures in `proc.start()`.

## Fix

If starting the workers fails, clean up the queues and any workers that did start, then re-raise. The diff is against 3.8.18; line numbers on `master` may differ.

```diff
--- a/spacy/language.py
+++ b/spacy/language.py
@@ -1684,8 +1684,21 @@ class Language:
             )
             for rch, sch in zip(texts_q, bytedocs_send_ch)
         ]
-        for proc in procs:
-            proc.start()
+        try:
+            for proc in procs:
+                proc.start()
+        except BaseException:
+            # A worker could not be started (for example, its arguments could not be
+            # pickled). Nothing will read the batches already queued for the workers,
+            # so don't let the queues' feeder threads block interpreter exit.
+            for q in texts_q:
+                q.cancel_join_thread()
+                q.close()
+            for proc in procs:
+                if proc.pid is not None:
+                    proc.terminate()
+                    proc.join()
+            raise
 
         # Close writing-end of channels. This is needed to avoid that reading
         # from the channel blocks indefinitely when the worker closes the
```

Notes for whoever implements it:

- **`cancel_join_thread()` drops the queued batches.** That is the intent: no worker will read them, and the call is about to raise.
- **`proc.pid is not None`** picks out the workers that did start before the failure. With spawn, a worker that started reads the rest of its pickle, so it may be blocked on the queue or may have already exited with `EOFError: Ran out of input`. `terminate()` and `join()` cover both.
- **`BaseException`** covers `KeyboardInterrupt` during start-up too.
- **A wider alternative:** move the start-up loop into the existing `try:`, and make the `finally:` able to handle workers that never started. That also covers any other error raised between `sender.send()` and the loop. The diff above is the smallest change that fixes the reported case.
- **A clearer error (optional, separate):** under spawn, the error names only the function and module, such as `Can't pickle <function <lambda>>: attribute lookup <lambda> on medspacy._extensions failed`. It doesn't say which extension or component failed, or that `n_process` is the reason. spaCy could check each `Underscore` extension and each pipe with `pickle.dumps` before starting workers, then raise one error naming the extension or component and explaining that `n_process > 1` needs them to be picklable (module-level functions, not lambdas or local functions). On Linux with fork this would be an unnecessary check, so it should apply only when the start method isn't fork.

## Test

This test fails on 3.8.18 (timeout at 60 s) and passes with the fix (about 2 s). It runs the failing pipe in a fresh interpreter, so a hang shows up as `TimeoutExpired` instead of blocking the test suite.

```python
import subprocess
import sys
import textwrap


def test_pipe_exits_when_worker_cannot_start():
    code = textwrap.dedent(
        """
        import multiprocessing as mp
        import spacy
        from spacy.tokens import Token
        if __name__ == "__main__":
            mp.set_start_method("spawn", force=True)
            Token.set_extension("unpicklable", getter=lambda t: t.text)
            nlp = spacy.blank("en")
            texts = ["word " * 4000] * 500  # more than a pipe buffer per worker queue
            try:
                list(nlp.pipe(texts, n_process=2, batch_size=64))
            except Exception as e:
                print("raised", type(e).__name__)
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=60
    )
    assert "raised PicklingError" in result.stdout
    assert result.returncode == 0
```

The test registers an extension on the global `Token` class, but only inside the child interpreter, so it doesn't affect other tests.

## Verified

All runs were on Windows 11, Python 3.12.16, spaCy 3.8.18, with spawn forced. "With the fix" means the diff above applied to the installed `Language._multiprocessing_pipe` at run time, from its source.

| Case | 3.8.18 | With the fix |
|---|---|---|
| Lambda extension getter, 2,000 × 20,000-character texts, `n_process=2` | raised `PicklingError` after 0.9 s, then hung (killed at 60 s) | raised `PicklingError`, exited in 3 s |
| Component holding a lambda, same texts | raised `AttributeError` immediately, then hung (killed at 60 s) | raised the same error, exited in 1 s |
| Lambda extension getter, 2,000 × 100-character texts, `n_process=2` and `24` | raised, exited in 2 s (no hang) | not run |
| The test above | failed (`TimeoutExpired` at 60 s) | passed in 2.1 s |

Not verified:
- Linux with forkserver (Python 3.14 default), and macOS. Both should behave the same, since the queue rules don't depend on the OS.
- Linux with fork: no pickling happens, so this failure doesn't occur there.
- spaCy `master` itself. The missing error handling was checked by reading the source.

## Related

- #4903 and #5006: why `Underscore.get_state()` is passed to workers, so extension getters must be picklable under spawn.
- #9232, "n_process > 1 causes pipeline to hang on Windows 7": a different symptom (workers repeatedly spawned and killed), closed by its author.
- #8798, "nlp.pipe(..., n_process>1) won't return if wrapped by tqdm() and zip()": still open. It may share the queue-flushing cause, but I haven't checked.
- medspaCy issue (to be filed): medspaCy registers 11 extension getters as lambdas at import time, so `import medspacy` triggers this error, and this hang, for every pipeline in the process.
