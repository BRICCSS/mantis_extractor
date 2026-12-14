# M10c notes: release wheels in CI

Task: [tasks/M10c-release-wheels.md](../tasks/M10c-release-wheels.md).

## Summary

- **New workflow `.github/workflows/release.yml`.** It builds the four R1.2 abi3 wheels and an sdist and tests each wheel on its own platform. On a `v*` tag, it attaches them, with `SHA256SUMS` and generated install notes, to a **draft** GitHub Release.
- **New helper `tools/release/release.py`,** standard library only, with 12 tests in `tools/release/tests/`. The workflow uses it for:
  - the tag and version check;
  - the wheel and sdist contents checks;
  - choosing the newest stable Python;
  - the release notes.

  Putting this logic in a script, not in YAML, made it testable locally.
- **README:** a "Release wheels" badge, and a new "Installing before the PyPI release" section.
- **Release setup note:** a new "GitHub Releases" section in [release-setup.md](release-setup.md), covering how to cut a release and what M10 still adds.
- **Unchanged:** no library code, `pyproject.toml`, Cargo manifests, `ci.yml` or `wheel.yml`.

The workflow hasn't run on GitHub yet, because agents can't push. The [first-run checklist](#first-run-checklist-for-the-maintainer) says what to check.

## Workflow

**Triggers:**
- `v*` tags;
- `workflow_dispatch`;
- pull requests that touch the workflow, `pyproject.toml`, `Cargo.toml`, `Cargo.lock`, `crates/python/**` or `tools/release/**`.

`tools/release/**` is in the list because the workflow runs that code. Only tag runs create a release.

**Jobs:**

| Job | Runs on | What it does |
|---|---|---|
| `version` | `ubuntu-24.04` | Reads `[workspace.package] version`. On a tag, fails unless the tag is `v` followed by it. Every other job waits for this one, so a mismatch stops the run before anything is built |
| `wheel` (4×) | `ubuntu-24.04`, `ubuntu-24.04-arm`, `macos-15`, `windows-2025` | Builds with `PyO3/maturin-action` (`--release --locked`, manylinux 2_28 on Linux), using the maturin version locked in `uv.lock` (1.16.0). Then: checks contents and version; on Python 3.11, installs the locked dev group with `uv sync --locked --no-install-project`, installs the wheel with `--no-deps` and runs all of `tests/python` with `python -I -m pytest`; installs the same wheel into a fresh venv on the newest stable Python and runs `test_smoke.py` with the locked pytest. Uploads the wheel |
| `sdist` | `ubuntu-24.04` | `maturin sdist`, contents and version check, upload |
| `release` | `ubuntu-24.04` | Tag runs only, after every other job has passed. Downloads everything and checks it again, requiring exactly 4 wheels and 1 sdist. Writes `SHA256SUMS` and creates the draft with `gh release create --draft --verify-tag`, adding `--prerelease` while the version starts with `0.` |

**Security (D11):**
- Every action is pinned by commit SHA:
  - `actions/checkout` v7.0.1, `actions/upload-artifact` v7.0.2 and `astral-sh/setup-uv` v10.4.0, the same SHAs as `ci.yml`;
  - `actions/download-artifact` v8.0.2 (`9000827c…`);
  - `PyO3/maturin-action` v1.51.0, at the commit its annotated tag points to (`e83996d1…`), not the tag object.
- Permissions: `contents: read` at the top. Only `release` gets `contents: write`. There is no `id-token` anywhere.
- `persist-credentials: false` on every checkout.
- The tag name, repository and version reach scripts only through `env:`.

**Details worth knowing:**
- **Windows line endings.** The `awk` that reads the locked versions from `uv.lock` strips a trailing `\r`, because Windows runners check files out with CRLF line endings. I tested it on a CRLF copy of the lock file.
- **Tests that need extra tools skip themselves on the runners**, as they're written to. `test_cli_config_equals_python_extractor` looks for a CLI built under `target/`; none is built there, so it skips. The spaCy equivalence test runs `cargo run --example match_tokens` if `cargo` is on `PATH`. GitHub's images have Rust, so expect it to compile the CLI crate once per platform, which adds a few minutes. No test was changed or skipped by hand.
- **Newest Python.** "Newest stable" is chosen at run time from `uv python list --only-downloads`, skipping prereleases and free-threaded builds. It was 3.14.5 when I ran it locally.

## Contents checks

`release.py check` fails if:

**A wheel:**
- holds anything other than:
  - the package's `.py` files;
  - exactly one `_core` (`_core.pyd`, or `_core.abi3.so`);
  - `_core.pyi` and `py.typed`;
  - `.dist-info/*`;
- or lacks `__init__.py`, `_core.pyi`, `py.typed`, `_core` or the license.

**An sdist** has any path under `target/`, `.venv/`, `docs/`, `data/` or `tools/*/results/`, or any file over 5 MiB.

**Any file name** doesn't carry the expected version.

`data/` is one more than the task listed, because it's where benchmark downloads go (`.gitignore`).

The wheel and sdist built locally pass. Their contents, as built on Windows with maturin 1.16.0:

**`speed_metal_oxide-0.0.1-cp311-abi3-win_amd64.whl`** (838 KiB):
```
speed_metal_oxide/__init__.py
speed_metal_oxide/_core.pyd
speed_metal_oxide/_core.pyi
speed_metal_oxide/py.typed
speed_metal_oxide/spacy_component.py
speed_metal_oxide-0.0.1.dist-info/METADATA
speed_metal_oxide-0.0.1.dist-info/WHEEL
speed_metal_oxide-0.0.1.dist-info/entry_points.txt
speed_metal_oxide-0.0.1.dist-info/licenses/LICENSE
speed_metal_oxide-0.0.1.dist-info/sboms/speed-metal-oxide-python.cyclonedx.json
speed_metal_oxide-0.0.1.dist-info/RECORD
```
maturin 1.16 adds the CycloneDX SBOM (`sboms/`) by itself. It lists the Rust crates compiled into `_core`. D11 counts an SBOM as optional, so this file covers part of it for free. The check allows it because it sits under `.dist-info`.

**`speed_metal_oxide-0.0.1.tar.gz`** (128 KiB):
- `PKG-INFO`, `Cargo.toml`, `Cargo.lock`, `LICENSE`, `README.md`, `pyproject.toml`;
- `crates/core/` (sources and tests, including the three synthetic fixtures `MRCONSO.RRF`, `MRSTY.RRF` and `geonames.txt`, all with made-up IDs);
- `crates/python/`;
- `python/speed_metal_oxide/`.

There is no `target/`, `docs/`, `tools/` or CLI crate, and the largest file is 52 KiB. No `exclude` was needed, so `pyproject.toml` is unchanged.

## Local checks

On the maintainer's Windows machine:
- **The nine AGENTS.md commands pass:** Python tests 135 passed, 1 skipped. I ran `ruff format` on the two new tool files.
- **The tool tests pass:** `uv run pytest tools/release` (12 passed). Pyright on `tools/release` is clean too, although it's outside pyright's configured scope.
- **The workflow's Windows steps, run by hand:**
  - a fresh Python 3.11 environment from `uv.lock` (`--no-install-project`);
  - the locally built wheel installed with `--no-deps`;
  - `python -I -m pytest`: 135 passed, 1 skipped, importing from `site-packages` and not `python/`;
  - a fresh 3.14.5 venv with the wheel and pytest 9.2.0: `test_smoke.py` 2 passed.
- **The helper's subcommands on the real files:** `version --tag v0.0.1` passes and `--tag v0.0.2` fails; `check` passes; `notes` prints the expected install command.
- **`actionlint` isn't installed**, so I didn't run it (the task says not to install it). I read the YAML through by hand.

## First-run checklist for the maintainer

1. **Open a PR from this branch.** The PR touches the workflow, so the workflow runs. Check:
   - all four `wheel` jobs and `sdist` are green;
   - each `wheel` job's "newest Python" line shows the expected version;
   - the macOS wheel's name ends in `macosx_11_0_arm64.whl`, as the README says. maturin's default deployment target for arm64 is 11.0. If the name differs, the README table needs that one cell changed.
2. **If `linux-aarch64` fails at "Waiting for a runner"** (or is refused), the arm runner isn't available to this repository. See question 1.
3. **After merging, run "Release wheels" by hand** from the Actions tab. Check that the five artifacts appear (`wheel-*` and `sdist`).
4. **Cut the first release** as described in [release-setup.md](release-setup.md#github-releases): tag `v0.0.1` on `main` and push the tag. Check that a draft, prerelease release appears with 4 wheels, the `.tar.gz`, `SHA256SUMS` and install notes.
5. **The real test, on a Windows machine with no Build Tools and no admin rights:**
   - install Python per user (or `uv python install 3.12`);
   - `python -m venv .venv`;
   - `pip install` the `win_amd64` wheel downloaded from the draft;
   - `python -c "import speed_metal_oxide; print(speed_metal_oxide.__version__)"`.

   Also on one Linux cluster node: `ldd --version` should show glibc 2.28 or later before installing.

## First run: macOS test fix

The first manual run failed only on macOS: `test_file_errors_raise_oserror_and_bad_indexes_valueerror` (133 passed). The failure was in the test, not the wheel.

The test plants `"private vocabulary text"` in a file and asserts that the word `private` isn't in the error (R12.2). The error correctly names the file's path, and macOS temp paths start with `/private/var/`, so the word appeared through the path.

Two Rust tests had the same flaw. CI hadn't caught them, because it runs `cargo test` only on Linux:
- `crates/core/tests/index_file.rs`: the word `private`;
- `crates/core/tests/mapping.rs`: the words `private` and `secret`.

With the maintainer's approval (2026-12-13), all three now check for the whole planted text instead: `"private vocabulary text"`, `"private vocabulary term"`, and the cells `"privateplace"` and `"secrettown"`. That's what the other privacy tests already do. The planted text still can't appear, and a path can no longer match by accident. No library code changed. The nine checks pass.

## First release: v0.0.2

- **The `v0.0.1` tag was never released.** The maintainer created it on `c8aaf91`, which didn't have the macOS test fix above.
- **Rejected by the tag check:** a `v0.0.2` tag on `f8b6b76`, where the version was still 0.0.1. The `version` job is meant to stop exactly this.
- **The version moved to 0.0.2** with the maintainer's approval (2026-12-13), in both entries in `Cargo.toml` and in `Cargo.lock`. `uv.lock` doesn't record the version, because it's dynamic. `tools/index-eval/Cargo.lock` was left as it was: it's out of date with the core crate beyond the version number.
- **Side effect:** indexes built with 0.0.1 no longer open (R2.10) and must be rebuilt. No index files are committed.
- **The tag run on `731507a` passed:** all jobs green, and a draft prerelease with the 4 wheels, the sdist and `SHA256SUMS`.
- **Still to do:** the clean-Windows install test (step 5 of the checklist), after the draft is published.

## Questions

All three have defaults in place, so nothing is blocked. Answer in the task's "Decisions" section to change any of them.

1. **Linux arm64 runner.** The workflow uses `ubuntu-24.04-arm`. I couldn't check from here whether this repository may use it (`gh` isn't installed, and the answer depends on the account and the repository's visibility). If the first run shows it isn't available, the fallback is to build aarch64 on `ubuntu-24.04` in maturin-action's cross container. Then either test it under QEMU (slow, but it tests) or skip the aarch64 tests (fast, untested). Which do you want?
2. **Repository visibility.** It's still unknown, so the README's install section **leads with download-then-install, which works either way**. It says `pip install <URL>` also works once the repository is public, and the generated release notes give the URL for each wheel. If the repository will be public when colleagues install, the section can lead with the URL instead.
3. **Prerelease flag.** The default is in place: versions below 1.0 are marked as prereleases. You can untick it when you publish the draft.
