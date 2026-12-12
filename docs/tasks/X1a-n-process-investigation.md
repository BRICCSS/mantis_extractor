# X1a: Why `nlp.pipe(n_process > 1)` fails with medspaCy (investigation)

**Status:** Investigation, follows X1. Not part of the release plan. Changes no library code.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [notes/X1-mimic-iv-throughput.md](../notes/X1-mimic-iv-throughput.md): "Scaling and determinism", where the failure was found

## Background

In X1, `nlp.pipe(n_process=N)` on a `medspacy.load()` pipeline failed on Windows. The run raised `PicklingError ... <lambda> on medspacy._extensions`, and at `n_process=24` the run hung until it was stopped. The same check on `spacy.blank("en")` with the Speed Metal Oxide component worked, and it matched the worker pool. X1 reported this as a finding for users without finding the cause.

The maintainer is one of medspaCy's developers. They want to know the current state before reaching a conclusion: is this a medspaCy problem, a spaCy problem, a Python problem, or a mix? What has each project already done about it? What would fix it?

## Goal

Find the cause, and say which project owns each part of it. Every claim needs a reproduction or a cited source. Record everything learned, so the maintainer can follow up with medspaCy, spaCy, or both.

## Constraints

- **Synthetic text only.** No MIMIC, no UMLS, no Speed Metal Oxide index. The failure doesn't need them.
- **Every loop or child process has a time limit,** because one of the failures is a hang.
- **Read upstream code and issues, and cite them.** Don't comment on, open or edit anything upstream: the maintainer decides what to file.
- **Mark untested claims.** Anything this machine can't test (Linux, macOS, other Python versions) is marked as inferred, with its source.
- Stop only processes this task started.

## Questions to answer

1. **What exactly fails, and in which process?** The parent, the children, or both, and at what point.
2. **Is medspaCy needed to trigger it?** Does plain spaCy fail the same way with a lambda extension getter? Does a module-level getter work? Does importing medspaCy, with no medspaCy component in the pipeline, already trigger it?
3. **Which medspaCy code causes it?** Is it the extension registrations, the components, or both? Does it still apply on medspaCy's default branch?
4. **What causes the hang?** Is it medspaCy, spaCy or Python, and when does it happen?
5. **Which platforms are affected?** Windows, macOS and Linux, and which Python versions.
6. **What has upstream done?** List the medspaCy and spaCy issues and pull requests, their state, and what the maintainers said.
7. **What would fix it?** A user-side workaround that can be shown to work, and the change medspaCy or spaCy could make.

## Deliverables

- `tools/mimic/n_process_repro.py`: one script that reproduces every case, runs each case in its own process with a time limit, and prints one line per case. It must pass ruff.
- `docs/notes/X1a-n-process-investigation.md`: answers to the questions above, the measured results, sources, and suggested follow-ups for medspaCy and spaCy.
- A correction to the X1 notes, if this investigation changes what they say.

## Out of scope

- Changing medspaCy, spaCy or this repo's library code.
- Filing issues or pull requests upstream.
- Linux or macOS runs (no WSL on this machine). Record them as follow-ups instead.
- Speed Metal Oxide's own pickling. X1 showed that the component works with `n_process` on a blank pipeline.
