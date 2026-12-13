# X1a notes: why `nlp.pipe(n_process > 1)` fails with medspaCy

Task: [docs/tasks/X1a-n-process-investigation.md](../tasks/X1a-n-process-investigation.md). Reproduction script: [tools/mimic/n_process_repro.py](../../tools/mimic/n_process_repro.py). Investigated 2026-12-11.

## Summary

There are two separate problems. Each project owns a different part.

- **The error comes from medspaCy.** medspaCy registers 11 extension getters as lambdas, and it does this when the package is imported. spaCy's `nlp.pipe(n_process > 1)` pickles every registered extension and sends it to each child process. A lambda can't be pickled when the child is started with spawn or forkserver. **Any pipeline in a process that has imported medspaCy fails**, even `spacy.blank("en")` with no medspaCy component. medspaCy's components themselves are fine: with the 11 lambdas replaced by module-level functions, the full default `medspacy.load()` pipeline (PyRuSH, target matcher, ConText, sectionizer) runs with `n_process=2` and gives the same output as a serial run.
- **The hang comes from spaCy.** It happens with any extension that can't be pickled, with no medspaCy at all. When a child fails to start, spaCy raises the error but leaves the text batches it already queued for the children. Python then can't exit, because a process doesn't finish until its queued data is flushed to the pipe, and no one reads that pipe. Short texts fit in the pipe buffer and the process exits. Clinical-note-sized batches don't fit, and the process hangs forever after printing the error.
- **Where:** on any platform whose start method is spawn or forkserver. That is Windows and macOS on every Python version we use. Linux has forkserver as the default from Python 3.14, so it is likely affected there too (inferred from the Python docs, not tested). Linux on Python 3.13 or older uses fork, which doesn't pickle the extensions. That matches medspaCy issue #36, where a maintainer reported that it "passed under linux" but "Still has some issue under windows".
- **Current state upstream:** medspaCy's default branch (`master`, version 1.3.1) still has all 11 lambdas, and #36 is closed. spaCy's `_multiprocessing_pipe` on `master` still has no error handling around `proc.start()`. No upstream issue found names either cause.

## Setup

- Windows 11 Pro (10.0.26300), i9-12900K. Environment `smo-compare-p6`: Python 3.12.16, spaCy 3.8.18, medspaCy 1.3.1. Start method `spawn` (the Windows default).
- Synthetic text only: three made-up clinical sentences, 40 documents per case, `n_process=2`, `batch_size=4`. The hang case uses 2,000 documents of 20,000 characters (`"word word …"`).
- `python tools/mimic/n_process_repro.py --all [--patch]` runs each case in its own process with a 90-second limit. The tests compare tokens, sentences and section spans from a serial run with the parallel run.

## Results

| Case | What is registered | Without patch | With `--patch` |
|---|---|---|---|
| `blank` | nothing | ok, same as serial | ok, same as serial |
| `lambda` | one lambda Token getter, no medspaCy | `AttributeError: Can't get local object …<lambda>` in the parent | same error (the patch replaces only medspaCy's lambdas) |
| `named` | one module-level Token getter, no medspaCy | ok, same as serial | ok, same as serial |
| `import-medspacy` | `import medspacy`, pipeline is `spacy.blank("en")` | `PicklingError: Can't pickle <function <lambda>>: attribute lookup <lambda> on medspacy._extensions failed` | ok, same as serial |
| `medspacy-trimmed` | `medspacy.load()` with PyRuSH, target matcher, ConText | same `PicklingError` | ok, same as serial |
| `medspacy-full` | the above plus the sectionizer | same `PicklingError` | ok, same as serial (sections included) |
| `hang` | one lambda getter, 2,000 × 20,000-character texts | error raised after 0.1 s, then the process **doesn't exit**: TIMEOUT at 90 s | same |

More results, from scratch versions of the same cases:

- **Short texts don't hang.** With the lambda getter and 2,000 texts of 100 characters, the error was raised and the process exited in 2 s at both `n_process=2` and `n_process=24`. With 20,000-character texts it hung at both. After the error, the main thread had returned, and one `QueueFeederThread` per child was still alive.
- **The children die with `EOFError: Ran out of input`.** The parent fails partway through writing a child's start-up data, so the child reads an incomplete pickle. These are the "children die" messages seen in X1.
- **A workaround has to be importable by the children.** My first patch created the replacement getters at run time in `__main__`. The parent could pickle them, but every child failed with `EOFError`, because a spawned child re-imports `__main__` and the functions didn't exist there yet. Plain functions defined at module level (as in the script) work. The same rule applies to a fix in medspaCy: plain module-level functions, or `functools.partial` around one.

## Answers to the task's questions

### 1. What fails, and where

Under spawn, `multiprocessing.Process.start()` pickles the process's arguments **in the parent**. spaCy's `Language._multiprocessing_pipe` passes `Underscore.get_state()` among those arguments: the token, span and doc extension dictionaries, including each getter. Pickling stores a function by module and name. A lambda's name is `<lambda>`, which can't be looked up, so `start()` raises `PicklingError` in the parent while it starts the first child. That child gets an incomplete pickle and exits with `EOFError`. `pickle.dumps(Underscore.get_state())` fails the same way on its own, on any operating system, so the problem doesn't depend on Windows itself, only on the start method.

### 2. Is medspaCy needed to trigger it?

No. A single lambda getter in plain spaCy fails the same way, and a module-level getter works. medspaCy triggers it for everyone who imports it, because `medspacy/__init__.py` ends with a bare `set_extensions()` call. So **any** spaCy pipeline in a process that has imported medspaCy can't use `n_process > 1` under spawn, including pipelines with no medspaCy component.

### 3. Which medspaCy code

Only the extension registrations in `medspacy/_extensions.py`. Seven are `Span` getters (`section`, `section_span`, `section_category`, `section_title`, `section_body`, `section_parent`, `section_rule`, each `lambda x: x[0]._.<name>`). Four are `Doc` getters (`ent_data`, `section_data`, `doc_data`, `context_data`, each `lambda doc: get_data(doc, "<kind>")`). The `Token` extensions have none. The components pickle: the original #36 errors (`can not serialize 'ConTextGraph' object` and similar for the sectionizer and target rules) are gone in 1.3.1, consistent with the 1.0.0 release notes ("Serialization has been enabled across medspacy components").

The default branch, `master` (`_version.py` = `1.3.1`), has the same 11 lambdas and the same call at import time. Source: https://raw.githubusercontent.com/medspacy/medspacy/master/medspacy/_extensions.py and `.../medspacy/__init__.py`.

### 4. The hang

This is spaCy's problem, with Python's queue rules as the mechanism. Before starting the children, `_multiprocessing_pipe` puts two rounds of batches on each child's `multiprocessing.Queue` (`sender.send()` twice). Each `Queue` flushes to its pipe from a background feeder thread. Python's docs say a process that has put items on a queue "will wait before terminating until all the buffered items are fed by the 'feeder' thread to the underlying pipe", unless it calls `Queue.cancel_join_thread()`. When `proc.start()` raises, nothing reads those pipes. spaCy's cleanup (`finally:` puts a sentinel, closes the queues and joins the processes) comes later in the function and doesn't run on this path, and the function has no `cancel_join_thread` or `terminate`. So the error is raised, but the interpreter blocks at exit whenever the queued text is larger than the pipe buffer.

In X1 the batches were up to 64 MIMIC notes each, so the process was certain to hang. X1's notes say the parent "hung with no children and no error". The error was probably printed before the hang and missed in the log. The pipe-check log wasn't kept, so I couldn't check.

### 5. Platforms

From the Python docs (https://docs.python.org/3/library/multiprocessing.html#contexts-and-start-methods):

- spawn is "The default on Windows and macOS".
- forkserver became "the default start method on POSIX platforms" in Python 3.14.
- fork "is no longer the default start method on any platform" from 3.14.

| Platform | Python | Default start method | Affected |
|---|---|---|---|
| Windows | every version | spawn | yes (tested) |
| macOS | 3.8 and later | spawn | yes (inferred) |
| Linux | 3.13 and older | fork | no (inferred; matches medspaCy #36) |
| Linux | 3.14 and later | forkserver | yes (inferred: forkserver pickles the process arguments like spawn) |

The project's lowest supported version is 3.11 (R1.8), so our Linux users hit this once they move to 3.14. Users on any platform can also ask for spawn themselves, for example with `multiprocessing.set_start_method("spawn")`, which some CUDA setups need.

### 6. What upstream has done

**medspaCy** (titles and states from the issue lists, bodies read where noted):

- **#34**, "Can't run spacy efficiently with sectionizer turned on" (2020, closed). Read in full. `PicklingError: Can't pickle <function …> attribute lookup on medspacy.section_detection.sectionizer failed`, the same class of error in an older layout. It was closed in favour of #36. The workaround offered was "multiple instances of the pipeline where n_process=1".
- **#36**, "Enable multiprocessing in all core components of medspaCy" (opened 2020, closed as completed 2025-03-19, with no linked PR or closing comment). Read in full. The last comment (2025-03-18) shows `nlp.pipe(texts*4, n_process=2)` that "is passed under linux", then says "Still has some issue under windows although", and points to `tests/scaling` on `develop`, whose code has the comment "# Use a single process for Windows compatibility". **This Windows issue is the one this note explains. It was left open when #36 was closed.**
- **PR #310**, "Simple scale" (merged to `develop` 2024-11-22): "add demo for multithreading and multiprocessing".
- **PR #326**, "Release: CI/CD Improvements and Scaling Features" (merged to `master` 2026-03-27). Its description says "Multiprocessing: Added support and tests for parallel processing using Python's multiprocessing module", plus threading support and benchmark notebooks in `tests/scaling/` and `notebooks/benchmark_scaling/`. It moved CI to `windows-latest`. From the page alone I couldn't tell whether the tests use `nlp.pipe(n_process)` or their own pool. **Not yet released:** the latest release is still 1.3.1, and `master` still says 1.3.1. PyPI's page couldn't be read (bot challenge).

**spaCy:**

- **PR #5006**, "load Underscore state when multiprocessing" (merged 2020-02-25). This added `Underscore.get_state()` to the child arguments, fixing **#4903** "Multiprocessing in pipe() not working with custom attributes" (Windows, spawn). In #4903 the maintainers said the problem was "really an issue with spawn and spacy's global variables" and "You can see the same behavior in linux if you use spawn instead of fork". Lambdas weren't mentioned. This fix is what makes extensions pickle, and so what exposes medspaCy's lambdas.
- **#9232**, "n_process > 1 causes pipeline to hang on Windows 7" (2021, closed by its author, labels `windows`, `scaling`). It was a different hang (children respawning). A maintainer guessed "running out of memory". It wasn't this cause.
- **#8798**, "nlp.pipe(..., n_process>1) won't return if wrapped by tqdm() and zip()" (2021, appears open). Possibly related to queue flushing; not read.
- No spaCy issue found about lambda extension getters, or about the hang after a failed `proc.start()`.
- spaCy `master` `language.py`: `Underscore.get_state()` is still passed to `mp.Process`, with no `try` around `proc.start()`, and no `cancel_join_thread` or `terminate` in the function.

### 7. Fixes

- **medspaCy (the actual fix, small):** replace the 11 lambdas with module-level functions. The issue draft uses 11 small private functions. `functools.partial` around a module-level function also works, for example `functools.partial(get_data, dtype="ents")`, which I checked pickles. A test could assert `pickle.dumps(Underscore.get_state())` after `import medspacy`, which fails today on every OS, so it would catch a regression even in Linux-only CI. A test that runs `nlp.pipe(n_process=2)` with `multiprocessing.get_context("spawn")` forced, or on the `windows-latest` CI runner from PR #326, would cover the whole path.
- **spaCy (suggestions to file):** (a) pickle `Underscore.get_state()` once before starting children, and raise an error that names the extension that can't be pickled. Today's message names only `<lambda>` and a module. (b) On failure, terminate the started children and call `cancel_join_thread()` on the queues, so the error doesn't turn into a hang at exit.
- **Users today:** re-register the 11 getters with module-level functions after `import medspacy` (as `patch_medspacy()` in the script does), or use their own process pool with one pipeline per worker, as X1 did. That approach also avoids sending every Doc back to the parent, which made `nlp.pipe` slower in X1 (176 s against 62 s).

## Handing off the issue drafts

The maintainer is a medspaCy maintainer, not a spaCy one. Two of the drafts are on the release path and one is not.

- **[X1a-medspacy-issue-draft.md](X1a-medspacy-issue-draft.md)** goes to a coding agent or developer in the medspaCy repository. It's planned for the next medspaCy release, the one that replaces the QuickUMLS component.
- **[X1a-pyrush-logging-observations.md](X1a-pyrush-logging-observations.md)** goes to the PyRuSH repository. Fixed on PyRuSH's main branch (commit 5e12ff1; checked 2026-12-12), waiting for the 1.0.14 release. The speed cost isn't measured yet.
- **[X1a-spacy-issue-draft.md](X1a-spacy-issue-draft.md)** is for spaCy, a different project and community from medspaCy. It is optional and doesn't block any release: not Speed Metal Oxide's, medspaCy's or PyRuSH's. The medspaCy fix removes the only trigger medspaCy and Speed Metal Oxide users hit, and the hang needs no user documentation here, because it happens with any unpicklable extension getter in plain spaCy. Don't give it to the agent working in the medspaCy repository. File it, hand it to someone who works on spaCy, or drop it, as the maintainer decides.

Instructions for whoever receives a draft:

1. **Reproduce first.** Run the draft's "Reproduce" script in a fresh environment with the versions in its "Environment" section, and check that the output matches "Actual". Then check the current default branch: line numbers and code may have changed since 2026-12-11.
2. **Apply the "Fix" diff** to the current default branch. Adjust it if the code has moved, but keep what the "Notes for whoever implements it" require. For medspaCy: the getters must be module-level functions with fixed names. For spaCy, if the draft is taken up: clean up the queues and the workers that started, then re-raise.
3. **Add the draft's tests** in the project's own test layout. Check that they fail before the fix and pass after it, as the draft's "Verified" table records.
4. **Run the project's own test suite and CI checks.** Fill in the draft's "Not verified" items where you can: Linux with fork, Linux with forkserver (Python 3.14), macOS.
5. **Don't file, push or open pull requests** unless the person who handed you the draft asks for it. Filing is the maintainer's decision.
6. **Report back** with what matched the draft, what had changed upstream, and any results for the "Not verified" items, so this note can be updated.

## Deviations

- X1's notes are corrected to match: the error is raised, then the process can't exit.
- Upstream issue and PR bodies were read only for medspaCy #34, #36, #310 and #326 and spaCy #4903 and #9232. The other items are from the search listings (titles, states, dates).

## Suggested follow-ups

1. **medspaCy:** a PR replacing the 11 lambdas, with the pickling test. The issue is drafted in [X1a-medspacy-issue-draft.md](X1a-medspacy-issue-draft.md), with a diff and two tests. On a patched copy of 1.3.1, both tests failed before the fix and passed after it.
2. **spaCy:** one issue for the hang on a failed start, with the clearer error as an option. Drafted in [X1a-spacy-issue-draft.md](X1a-spacy-issue-draft.md), with a diff and a test. With the fix applied to the installed spaCy at run time, the test went from a 60 s timeout to passing in 2 s.
3. **PyRuSH logging** (seen during X1 and X1a, not measured): it logs input text at DEBUG by default, in every worker process too, and formats every token even when nothing prints. Observations for a PR are in [X1a-pyrush-logging-observations.md](X1a-pyrush-logging-observations.md). Fixed on PyRuSH's main branch (commit 5e12ff1; not yet released as of 2026-12-12). The plan's U1 makes the PyRuSH fix and the medspaCy lambda fix part of the next medspaCy release, before Speed Metal Oxide's release.
4. **Linux check:** run `n_process_repro.py --all` on Linux with Python 3.13 (fork: expect every case to pass, `lambda` and `hang` included, since fork pickles nothing) and 3.14 (forkserver: expect the same results as Windows). Also run it on macOS.
5. **Check PR #326's `tests/scaling`** on `master`, to see whether medspaCy's own multiprocessing tests run on Windows CI and how they avoid this.
6. **Speed Metal Oxide's M6.5 migration guide** (X1 question 1): point to this note, and recommend a worker pool for Windows and macOS users until a medspaCy release fixes it.
