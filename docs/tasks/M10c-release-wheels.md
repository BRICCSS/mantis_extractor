# M10c: Build release wheels in CI and attach them to GitHub Releases

**Status:** Approved (2026-12-13). Not yet started.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R1.1–R1.8, R6.2, R12.1
- [decisions.md](../decisions.md): D5, D11
- [notes/release-setup.md](../notes/release-setup.md): the PyPI pending trusted publisher expects the workflow file `release.yml`
- [.github/workflows/wheel.yml](../../.github/workflows/wheel.yml) and [.github/workflows/ci.yml](../../.github/workflows/ci.yml): the existing workflows and their style

## Goal

Colleagues in three research groups, at different organizations and on different networks, need to install Speed Metal Oxide from Python before it is on PyPI. Many of them use Windows, have no MSVC Build Tools and can't install anything that needs admin rights. They install from a prebuilt wheel, so they need no compiler.

This task adds a GitHub Actions workflow that builds the R1.2 wheels and an sdist, and tests each wheel on its own platform. When the maintainer pushes a version tag, the workflow attaches the wheels and the sdist to a **draft** GitHub Release. The maintainer reviews the draft and publishes it. Users then run `pip install` on the wheel's URL, or on a downloaded file.

This is the build half of M10. PyPI publishing is added to the same workflow later, in M10. That is why the file is named `release.yml`.

All users so far use Python. The standalone CLI is not built or released here.

## What to build

### 1. Workflow file: `.github/workflows/release.yml`

The maintainer authorizes adding this file. Don't change `ci.yml` or `wheel.yml`.

**Triggers:**
- `push` of tags matching `v*`: build, test and create the draft release.
- `workflow_dispatch`: build and test only. Upload the files as workflow artifacts and don't create a release.
- `pull_request` with a `paths` filter, so the build is checked before anyone tags:
  - `.github/workflows/release.yml`
  - `pyproject.toml`, `Cargo.toml`, `Cargo.lock`
  - `crates/python/**`

  Build and test only, as for `workflow_dispatch`.

Don't run it on every push. `wheel.yml` already checks the Linux wheel on every push, and macOS and Windows runners cost more CI minutes.

**Build matrix (R1.2, R1.3):** one abi3 wheel per target, built with `PyO3/maturin-action`.

| Target | Runner | Notes |
|---|---|---|
| Linux x86_64 | `ubuntu-24.04` | manylinux **2_28** (glibc 2.28: RHEL 8, Ubuntu 20.04, Debian 11 and later; common on HPC clusters) |
| Linux aarch64 | `ubuntu-24.04-arm` | manylinux 2_28. See question 1 if this runner isn't available to the repo |
| macOS arm64 | `macos-15` | Keep maturin's default deployment target, and record it in the notes |
| Windows x64 | `windows-2025` | MSVC target. Don't link the C runtime statically; Python ships `vcruntime140.dll` |

No other targets (R1.2). Pin the runner images by version, not `-latest`, as the existing workflows do.

**sdist:** build one with `maturin sdist`, on Linux.

**Tests, per target, on that target's own runner, from the built wheel (not the source tree):**
1. Install the wheel with `--no-deps` into a fresh environment, on **Python 3.11** (the floor, R1.8). Run all of `tests/python` with `python -I -m pytest`, so the tests import the installed package and not `python/`. Install the test dependencies from the locked `dev` group, as `wheel.yml` does with `uv sync --locked --no-install-project`.
2. Install the same wheel into a fresh environment on the **newest stable Python** that `setup-uv` offers, and run `tests/python/test_smoke.py`. This checks that the abi3 wheel loads on a later Python.
3. If a test in `tests/python` can't run against an installed wheel on some platform (for example, it needs the repo layout or a tool that isn't there), stop and write the question. Don't skip or change tests to make them pass.

**Contents check (D5, R1.6).** List each wheel's files. Fail the job unless the wheel contains only:
- the Python package files;
- `_core` with its platform suffix;
- `_core.pyi` and `py.typed`;
- the license;
- the `.dist-info` metadata.

List the sdist's files too. Fail if it contains anything under `target/`, `.venv/`, `tools/*/results/` or `docs/`, or any file larger than 5 MiB. Write the final lists in the notes. If the sdist needs a `[tool.maturin] exclude` (or `include`) to meet this, **stop and ask**, because that changes `pyproject.toml`.

**Version check (tag runs only):** the tag must be `v` followed by the workspace version in `Cargo.toml`, and the built wheel filenames must carry that version. Fail before building anything if they disagree.

**Release job (tag runs only):**
- Runs after every build and test job has passed, and only then.
- Downloads all the wheels and the sdist and creates a **draft** release named after the tag, with `gh release create --draft`. Attach every file, plus a `SHA256SUMS` file covering them.
- Writes release notes with the install commands from step 3 below, for that version's file names. Leave the changelog to the maintainer.
- Never publishes the release, never pushes anything to PyPI or crates.io, and never creates or moves tags.

**Workflow security (D11):**
- Pin every action by full commit SHA, with a version comment, as `ci.yml` does.
- At the top, `permissions: contents: read`. Only the release job gets `contents: write`. No `id-token: write` anywhere in this task; M10 adds that for PyPI.
- `persist-credentials: false` on every checkout.
- Don't interpolate untrusted values (branch names, PR titles) into `run:` scripts. Pass them through `env:`.

### 2. README badge

`ci.yml` fails unless README has a status badge for every workflow. Add one for `release.yml` next to the existing badges.

### 3. Install instructions

Add a short **"Installing before the PyPI release"** section to README, for colleagues. Cover:
- Python 3.11 or later; no compiler, Rust or admin rights needed, because the wheels are prebuilt. Mention that a per-user Python install works, from python.org ("Install for me only") or `uv python install`.
- Making a venv and installing, either from the release URL with `pip install <URL>` or from a downloaded file with `pip install <file>`. Explain which file matches which platform. Add `pip install "<file>[spacy]"` for the spaCy component.
- That if the repository is private, pip can't fetch release URLs without a token. Users download the file from the release page while signed in, or use `gh release download`, and then install the local file.
- The sdist needs a Rust toolchain (and MSVC on Windows), so it isn't the normal path (R1.2).

Keep it short. Don't mention internal decisions or this task.

### 4. Release setup note

Add a short "GitHub Releases" section to [notes/release-setup.md](../notes/release-setup.md):
- what `release.yml` does now;
- how to cut a release: bump the workspace version, commit, push a tag `vX.Y.Z`, review the draft, publish;
- what M10 must add: the PyPI job, attestations and a `pypi` environment.

## Testing the workflow

Agents can't push, so the workflow first runs when the maintainer pushes the branch.

- If `actionlint` is already installed, run it on the new workflow and fix what it reports. Don't install it, or anything else, to do this.
- Build the Windows wheel and the sdist locally with `uv run maturin build --release --locked --out <scratch dir>` and `uv run maturin sdist --out <scratch dir>`. Run the same contents checks as the workflow on them.
- Run the nine AGENTS.md commands.
- In the notes, write exactly what the maintainer should check on the first runs:
  1. Push the branch and open a PR: every build and test job is green.
  2. After merging, run it by hand (`workflow_dispatch`): the artifacts appear.
  3. Push the first tag: a draft release appears with all the files.

  Then, on a Windows machine with no Build Tools and no admin rights: make a per-user venv, install the wheel from the draft's files, and run `import speed_metal_oxide`.

## Allowed dependencies

- GitHub Actions: `actions/checkout`, `actions/upload-artifact`, `actions/download-artifact`, `astral-sh/setup-uv`, `PyO3/maturin-action`. The `gh` CLI that comes on the runners.
- No new Rust crates and no new Python packages.

If something else seems needed, stop and write the question.

## Out of scope

- Publishing to PyPI or crates.io, trusted publishing, a `pypi` environment, build attestations, an SBOM, and dependency auditing (all M10, D11).
- A GitHub Pages package index (a possible later task).
- Building or releasing the CLI binary, and putting the CLI in the wheel.
- Targets beyond R1.2 (macOS x86_64, Windows arm64, musllinux, 32-bit).
- Changes to `ci.yml`, `wheel.yml`, `pyproject.toml`, Cargo manifests, the workspace version, or any library code.
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.
- Any git commit, push, tag, branch or release. The maintainer does all of these.

## Questions to settle before or during the work

Stop and write each one in the notes if it comes up. Don't guess.

1. **Linux arm64 runner.** `ubuntu-24.04-arm` may not be available, for example to a private repository. If so, propose cross-compiling in `maturin-action`'s manylinux container on x86_64, and either testing under QEMU or skipping the aarch64 tests, and wait for the maintainer's choice.
2. **Repository visibility at first release.** If the repository is still private, the README's install section leads with the download-then-install path; if it's public, with `pip install <URL>`. Ask the maintainer which, if the task file's "Decisions" section doesn't say.
3. **Prerelease flag.** Whether the draft release should be marked as a prerelease while the version is below 1.0. The default is yes, and the maintainer can change it when publishing.

## Done when

- `.github/workflows/release.yml` exists and meets every point above. The README badge, the install section and the release-setup note are written.
- The local Windows wheel and sdist pass the contents checks, and the nine AGENTS.md commands pass.
- The notes list the wheel and sdist contents and the maintainer's checklist for the first runs.

## Notes file

Write `docs/notes/M10c-release-wheels.md`, with these sections: Summary, Workflow, Contents checks, Local checks, First-run checklist for the maintainer, Questions. Then stop.

## Decisions

(For the maintainer's answers to the questions above.)
