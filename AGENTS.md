# Instructions for coding agents

These instructions apply to every coding agent working in this repo (Claude, OpenAI Codex, GitHub Copilot and others). Agent-specific files (`CLAUDE.md`, `.github/copilot-instructions.md`) only point here.

## What this project is

Speed Metal Oxide is fast concept extraction from text: finding mentions of vocabulary terms (for example UMLS concepts) in unstructured text, including approximate matches. It's a new implementation inspired by QuickUMLS and SimString. The core is Rust; Python users get it through a thin PyO3 layer with no native build steps.

## Read before working

1. [docs/requirements.md](docs/requirements.md): what the project must do. Source of truth.
2. [docs/decisions.md](docs/decisions.md): design decisions, open and settled.
3. [docs/plan.md](docs/plan.md): milestones.
4. The task file for your assignment in [docs/tasks/](docs/tasks/).
5. For matching behavior: [docs/reference/quickumls-behavior.md](docs/reference/quickumls-behavior.md).

## Git rules (strict)

- **Never run `git commit` or `git push`**, and never amend, rebase, merge, tag or reset. The maintainer reviews and commits every change.
- **Never create or switch branches**, and never open pull requests or issues.
- You may run read-only git commands (`git status`, `git diff`, `git log`, `git show`), stage files (`git add`) and stash changes (`git stash`) when needed.
- Never add agent attribution anywhere: no `Co-Authored-By` lines, no "Generated with" lines, no agent names in commit message drafts, code comments or file headers. If you draft a commit message for the maintainer, it contains only a plain description of the change.
- Work only in local mode on the maintainer's machine. Don't hand work to a cloud mode that commits or pushes.

## Scope rules

- Do only the assigned task. Each task file lists what is out of scope; treat that list as binding.
- If the task seems to need something out of scope, a new dependency not on the task's allowed list, or a change to an open decision, **stop and write the question** in the task's notes file instead of guessing.
- Don't edit `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or this file unless the maintainer asks you to.
- Don't change CI workflows, `pyproject.toml` or workspace-level `Cargo.toml` settings unless the task says to.
- When the task is done, write the notes file it asks for, then stop. Don't start the next milestone.

## Hard requirements to keep in mind

- No network access from library or CLI code (R12.1). No input text in logs, errors or panics (R12.2).
- Results must be deterministic (R8.6): never let hash-map iteration order affect output.
- No C or C++ dependencies (R1.1, R1.5). Prefer pure-Rust crates.
- No UMLS files, indexes or vocabulary tables in the repo (D5), except NLM's public training sample and the index built from it (M12). Results may name CUIs and semantic types, with counts and a CUI's preferred name, but nothing that rebuilds part of UMLS. Tests use synthetic fixtures with made-up concept IDs (`C9000001`–`C9999999`).
- The core crate must not depend on PyO3 or spaCy (R2.2, R3.2).
- Python 3.11 is the lowest supported version (R1.8).

## Repo layout

```
crates/core/     Rust library: all matching logic (crate speed-metal-oxide)
crates/python/   PyO3 bindings, built by maturin into speed_metal_oxide._core
crates/cli/      Rust command-line tool
python/speed_metal_oxide/   Python package (pure-Python layer, stubs, py.typed)
tests/python/    Python tests (pytest)
docs/            requirements, decisions, plan, task files, notes, reference
```

## Commands

Run all of these from the repo root before saying a task is done. All must pass.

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

`uv sync` builds the Rust extension and installs it into `.venv`. Run it again after changing Rust code that the Python package uses.

## Code style

- Rust: edition 2024, `rustfmt` defaults, clippy clean with `-D warnings`. Document public items. Return errors with `Result`; don't panic on bad input.
- Python: formatted and linted by ruff, strict pyright. Type every public function.
- Tests: every behavior gets a test. For matching behavior, say in a comment which section of the reference document the expected result comes from.
- Keep changes small and focused. Don't reformat or reorganize code outside the task.
