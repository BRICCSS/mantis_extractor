# Release setup

A running note of account and registry setup done outside the repo for publishing (R0.5, R1.7, D11). M10 (release) must match what is recorded here.

## PyPI

**Published 2026-12-22: `mantis-extractor` 0.1.0**, the first release, by the `pypi` job of `release.yml` after the maintainer's approval: <https://pypi.org/project/mantis-extractor/>. The first upload turned the pending trusted publisher below into the project's regular trusted publisher, and the project now holds the name. A test install from PyPI worked on a minimal, locked-down Windows machine.

The publisher was set up 2026-12-21 as a **pending trusted publisher**, replacing the one from 2026-12-10, which used the project's earlier name and repository.

| Setting | Value |
|---|---|
| Project name | `mantis-extractor` |
| Publisher | GitHub |
| Repository | `BRICCSS/mantis_extractor` |
| Workflow | `release.yml` |
| Environment | `pypi` |

How `release.yml` uses it (M10):

- The `pypi` job publishes, by trusted publishing with no token, after the `release` job has created the draft GitHub release. It runs only on a pushed `v*` tag, in the GitHub environment `pypi`, and waits there for the maintainer's approval. It publishes the same tested files the draft release has, after checking them again.
- `pypa/gh-action-pypi-publish` uploads PEP 740 attestations with each file by default. PyPI shows them on the project's files page.
- The workflow must stay `.github/workflows/release.yml` and the job must run in the environment `pypi`, or PyPI rejects the upload.
- A pending publisher doesn't fully reserve the name: if someone else uploads `mantis-extractor` first, it stops working.
- If the repository moves to another GitHub org, remove this pending publisher and add one for the new owner, repository, workflow and environment before the first release.

Still to set up by the maintainer before the first publish:

- [x] The `pypi` environment in GitHub (**Settings → Environments**), with the maintainer as required reviewer (M10 decision 3), limited to `v*` tags (2026-12-22).
- [x] The `testpypi` environment, the same way, limited to `main` (2026-12-22).
- [ ] A TestPyPI account (separate from PyPI) and a pending trusted publisher there: project `mantis-extractor`, owner `BRICCSS`, repository `mantis_extractor`, workflow `release.yml`, environment `testpypi`. **Skipped for 0.1.0 (2026-12-22, maintainer):** test.pypi.org was down. The first real publish is then the first test of the `pypi` job. A trusted-publisher mismatch fails at the token exchange, before any file is uploaded. Set this up for a later release if wanted.

### TestPyPI

Run `release.yml` by hand (**Actions → Release wheels → Run workflow**) on `main` with `publish-to: testpypi`. The `testpypi` job publishes the tested files to TestPyPI after approval in the `testpypi` environment. It never runs on a tag, and nothing a pull request runs can publish. TestPyPI refuses a version it already has, so a second dry run needs a new version.

## crates.io

**Published 2026-12-22: `mantis-extractor` 0.0.3**, by hand with an API token, from `main`, to hold the name. **0.1.0 followed the same day,** also by hand, after the PyPI release of the same version.

- `cargo publish -p mantis-extractor` publishes only `crates/core`. The CLI and Python crates have `publish = false`.
- `crates/core` has its own `LICENSE` (a copy of the root one) and a Rust-focused `README.md`. The workspace sets `repository`; the core crate sets `readme`, `keywords` and `categories`.
- The published package has 34 files: `Cargo.toml`, `Cargo.toml.orig`, `Cargo.lock`, `.cargo_vcs_info.json`, `LICENSE`, `README.md`, the sources in `src/`, the integration tests in `tests/` and their synthetic fixtures (`MRCONSO.RRF`, `MRSTY.RRF`, `geonames.txt`). Check `cargo package -p mantis-extractor --list` before each publish.
- A published version can be yanked but not removed; its source stays downloadable.

Still to do after the first publish:

- [x] Set up trusted publishing on crates.io (2026-12-22): owner `BRICCSS`, repository `mantis_extractor`, workflow `release.yml`. crates.io warned that `release.yml` was not found, though it is on `main`; most likely it can't read a private repository. The publisher saved anyway. The `crates-io` job in `release.yml` uses it (added 2026-12-22, after 0.1.0): on a pushed `v*` tag, after the `pypi` job succeeds, it gets a short-lived token with `rust-lang/crates-io-auth-action` and runs `cargo publish --locked -p mantis-extractor`. It has no environment of its own; the approval of the `pypi` job gates it. The first release to use it is the one after 0.1.0.
- [ ] Revoke the API token once the `crates-io` job has published a release. Until then, keep it to publish by hand if the job fails.
- [x] Add a second owner (2026-12-22): `nwokaA`, a BRICCSS team member, as a person owner, with the same rights as the first owner, including adding and removing owners. Check with `cargo owner --list mantis-extractor`.
- [x] Check that docs.rs built the API documentation (2026-12-22): <https://docs.rs/mantis-extractor/0.0.3>.

## GitHub Releases

Added in M10c ([task](../tasks/M10c-release-wheels.md), [notes](M10c-release-wheels.md)). `.github/workflows/release.yml` builds abi3 wheels for Linux x86_64 and aarch64 (manylinux 2_28), macOS arm64 and Windows x64, plus an sdist. It tests each wheel on its own platform: the Python tests on 3.11, and the smoke test on the newest stable Python. It checks what each file contains. It runs on `v*` tags, by hand (`workflow_dispatch`), and on pull requests that touch packaging files. Only a tag creates a release, and the release is always a **draft**. Versions below 1.0 are marked as prereleases on GitHub; on PyPI they are ordinary releases.

On a tag, the `release` job also attests every wheel and the sdist with `actions/attest-build-provenance` (M10), which needs the repository to be public. Check a file with `gh attestation verify <file> -R BRICCSS/mantis_extractor`; the release notes say so too.

To cut a release:

1. Set the new version in the root `Cargo.toml`, in both `[workspace.package] version` and the `mantis-extractor` entry under `[workspace.dependencies]`. Run `cargo check` so `Cargo.lock` follows, then `uv sync` so `uv.lock` does. Give `CHANGELOG.md`'s entry the version and the date.
2. If this release changes the index format (`INDEX_FORMAT_VERSION`), run `uv run python tools/release/sample_index.py` and commit the result: the UMLS sample index bundled in the package (M12). `uv run python tools/release/sample_index.py --check` says whether it is needed, and `test_umls_sample.py` fails until it is done. A version bump alone doesn't need it.
3. Commit and push to `main`, and wait for CI to pass.
4. Tag that commit `vX.Y.Z` (the same version) and push the tag. The workflow fails before building if the tag and the version disagree.
5. When the `release` job finishes, open the draft release on GitHub. Check that it has the four wheels, the `.tar.gz` and `SHA256SUMS`, and edit the notes. Leave it a draft for now.
6. Approve the waiting `pypi` job (**Actions →** the run **→ Review deployments**). When it finishes, check the project page on PyPI: the README, the links, the metadata and the attestations. Install from PyPI in a fresh virtual environment.
7. Publish the draft release on GitHub.
8. Check that the `crates-io` job published the same version of the core crate to crates.io, and that docs.rs built it. If the job failed, publish by hand with `cargo publish -p mantis-extractor` (crates.io section).

## Dependency auditing

Added in M10 (D11). `ci.yml` runs `cargo deny check` (cargo-deny 0.22.3, rules in `deny.toml`) and `pip-audit` (2.10.1) on the dependencies `uv.lock` pins, on every push and pull request. Dependabot (`.github/dependabot.yml`) opens one grouped pull request a week each for GitHub Actions, Cargo and uv.
