# Release setup

A running note of account and registry setup done outside the repo for publishing (R0.5, R1.7, D11). M10 (release) must match what is recorded here.

## PyPI

Set up 2026-12-21 as a **pending trusted publisher** (nothing published yet). It replaces the one from 2026-12-10, which used the project's earlier name and repository.

| Setting | Value |
|---|---|
| Project name | `mantis-extractor` |
| Publisher | GitHub |
| Repository | `BRICCSS/mantis_extractor` |
| Workflow | `release.yml` |
| Environment | `pypi` |

What this means for M10:

- The publishing workflow must be `.github/workflows/release.yml` in that repository, or PyPI rejects the upload.
- The publishing job must run in the GitHub environment `pypi`, or PyPI rejects the upload. The maintainer creates that environment in the repository's settings, ideally with a required reviewer (D11).
- A pending publisher doesn't fully reserve the name: if someone else uploads `mantis-extractor` first, it stops working.
- If the public repo moves to another GitHub org, remove this pending publisher and add one for the new owner, repository, workflow and environment before the first release.

## crates.io

**Published 2026-12-22: `mantis-extractor` 0.0.3**, by hand with an API token, from `main`. It holds the name. The first PyPI release (M10) is still planned as 0.1.0; crates.io versions don't have to be consecutive, so the crate can move to 0.1.0 at the same time.

- `cargo publish -p mantis-extractor` publishes only `crates/core`. The CLI and Python crates have `publish = false`.
- `crates/core` has its own `LICENSE` (a copy of the root one) and a Rust-focused `README.md`. The workspace sets `repository`; the core crate sets `readme`, `keywords` and `categories`.
- The published package has 34 files: `Cargo.toml`, `Cargo.toml.orig`, `Cargo.lock`, `.cargo_vcs_info.json`, `LICENSE`, `README.md`, the sources in `src/`, the integration tests in `tests/` and their synthetic fixtures (`MRCONSO.RRF`, `MRSTY.RRF`, `geonames.txt`). Check `cargo package -p mantis-extractor --list` before each publish.
- A published version can be yanked but not removed; its source stays downloadable.

Still to do after the first publish:

- [x] Set up trusted publishing on crates.io (2026-12-22): owner `BRICCSS`, repository `mantis_extractor`, workflow `release.yml`. crates.io warned that `release.yml` was not found, though it is on `main`; most likely it can't read a private repository. The publisher saved anyway. M10 adds the publish job that uses it, with `rust-lang/crates-io-auth-action`.
- [ ] Revoke the API token once M10's publish job has published through CI. Until then it is the only way to publish a fix by hand.
- [x] Add a second owner (2026-12-22): `nwokaA`, a BRICCSS team member, as a person owner, with the same rights as the first owner, including adding and removing owners. Check with `cargo owner --list mantis-extractor`.
- [x] Check that docs.rs built the API documentation (2026-12-22): <https://docs.rs/mantis-extractor/0.0.3>.

## GitHub Releases

Added in M10c ([task](../tasks/M10c-release-wheels.md), [notes](M10c-release-wheels.md)). `.github/workflows/release.yml` builds abi3 wheels for Linux x86_64 and aarch64 (manylinux 2_28), macOS arm64 and Windows x64, plus an sdist. It tests each wheel on its own platform: the Python tests on 3.11, and the smoke test on the newest stable Python. It checks what each file contains. It runs on `v*` tags, by hand (`workflow_dispatch`), and on pull requests that touch packaging files. Only a tag creates a release, and the release is always a **draft**. Versions below 1.0 are marked as prereleases.

To cut a release:

1. Set the new version in the root `Cargo.toml`, in both `[workspace.package] version` and the `mantis-extractor` entry under `[workspace.dependencies]`. Run `cargo check` so `Cargo.lock` follows, then `uv sync` so `uv.lock` does.
2. Commit and push to `main`.
3. Tag that commit `vX.Y.Z` (the same version) and push the tag. The workflow fails before building if the tag and the version disagree.
4. When the workflow finishes, open the draft release on GitHub. Check that it has the four wheels, the `.tar.gz` and `SHA256SUMS`, edit the notes, and publish.

What M10 still adds to `release.yml`: the PyPI publish job with `id-token: write`, in the `pypi` environment that the pending publisher above expects; build attestations (`actions/attest-build-provenance`, which needs a public repository or GitHub Enterprise Cloud); and dependency auditing (D11).
