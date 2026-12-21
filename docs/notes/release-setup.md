# Release setup

A running note of account and registry setup done outside the repo for publishing (R0.5, R1.7, D11). M10 (release) must match what is recorded here.

## PyPI

**To do (maintainer, 2026-12-21):** the pending trusted publisher set up on 2026-12-10 uses the project's earlier name and repository, so PyPI would reject an upload. Remove it and add one with these settings. Nothing is published yet.

Settings for the new **pending trusted publisher**:

| Setting | Value |
|---|---|
| Project name | `mantis-extractor` |
| Publisher | GitHub |
| Repository | `BRICCSS/mantis_extractor` |
| Workflow | `release.yml` |
| Environment | none (shown as "Any") |

What this means for M10:

- The publishing workflow must be `.github/workflows/release.yml` in that repository, or PyPI rejects the upload.
- With no environment set, any job in `release.yml` can publish. A named environment (for example `pypi`, with required reviewers in GitHub) is tighter and fits D11. Changing it means updating the publisher on PyPI too.
- A pending publisher doesn't fully reserve the name: if someone else uploads `mantis-extractor` first, it stops working.
- If the public repo moves to another GitHub org, remove this pending publisher and add one for the new owner, repository, workflow and environment before the first release.

## crates.io

Not done on purpose. Publishing the core crate makes its source public and can't be undone, so it waits until the project goes public, possibly under a different GitHub org. crates.io can't reserve a name without publishing.

When it's time:

- `cargo publish -p mantis-extractor` publishes only `crates/core`. The CLI and Python crates have `publish = false`.
- `crates/core/Cargo.toml` still needs `repository` (or `homepage`/`documentation`) and `readme` metadata; `cargo package` warns about this.
- The first publish is manual with an API token. Trusted publishing on crates.io can only be set up after the crate exists.

## GitHub Releases

Added in M10c ([task](../tasks/M10c-release-wheels.md), [notes](M10c-release-wheels.md)). `.github/workflows/release.yml` builds abi3 wheels for Linux x86_64 and aarch64 (manylinux 2_28), macOS arm64 and Windows x64, plus an sdist. It tests each wheel on its own platform: the Python tests on 3.11, and the smoke test on the newest stable Python. It checks what each file contains. It runs on `v*` tags, by hand (`workflow_dispatch`), and on pull requests that touch packaging files. Only a tag creates a release, and the release is always a **draft**. Versions below 1.0 are marked as prereleases.

To cut a release:

1. Set the new version in the root `Cargo.toml`, in both `[workspace.package] version` and the `mantis-extractor` entry under `[workspace.dependencies]`. Run `cargo check` so `Cargo.lock` follows, then `uv sync` so `uv.lock` does.
2. Commit and push to `main`.
3. Tag that commit `vX.Y.Z` (the same version) and push the tag. The workflow fails before building if the tag and the version disagree.
4. When the workflow finishes, open the draft release on GitHub. Check that it has the four wheels, the `.tar.gz` and `SHA256SUMS`, edit the notes, and publish.

What M10 still adds to `release.yml`: the PyPI publish job with `id-token: write`, ideally behind a `pypi` environment (and the matching change to the pending publisher above); build attestations (`actions/attest-build-provenance`, which needs a public repository or GitHub Enterprise Cloud); and dependency auditing (D11).
