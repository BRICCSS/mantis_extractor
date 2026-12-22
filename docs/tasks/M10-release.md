# M10: First release on PyPI

**Status:** In progress (2026-12-22). The repository is public, M13 is done, and M12 moved to the next release. The maintainer accepted every recommendation under [Decisions to settle before starting](#decisions-to-settle-before-starting) (2026-12-22); decision 8 changed because the core crate is already on crates.io (see there). Parts 1–4 are the agent's. Part 5 runs on the maintainer's side.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R0.5, R1.1–R1.8, R6.1–R6.3, R12.1, and the first-release scope (the list above R12)
- [decisions.md](../decisions.md): D5, D11 (open; the maintainer's answers below settle it for this release), D12
- [notes/release-setup.md](../notes/release-setup.md): the PyPI pending trusted publisher, crates.io status, and how a release is cut now
- [tasks/M10c-release-wheels.md](M10c-release-wheels.md) and [notes/M10c-release-wheels.md](../notes/M10c-release-wheels.md): what `release.yml` already does
- [.github/workflows/release.yml](../../.github/workflows/release.yml), [ci.yml](../../.github/workflows/ci.yml) and [tools/release/release.py](../../tools/release/release.py)

## Goal

Publish Mantis Extractor to PyPI so that `pip install mantis-extractor` works on the four R1.2 platforms, with the supply-chain practice R1.7 and D11 ask for. M10c already builds, tests and checks the wheels and the sdist on every version tag, and attaches them to a draft GitHub Release. This task adds the rest:

1. a PyPI publish job, by trusted publishing, in the same `release.yml`;
2. build attestations;
3. dependency auditing for Rust and Python, and automatic update PRs;
4. package metadata and docs that read correctly on PyPI;
5. the maintainer's first publish, with a checklist.

Everything that touches an account, a secret, a tag or a registry is done by the maintainer. The agent writes the workflow, configuration and docs, and checks them locally.

## Prerequisites

**Moved to the next release (2026-12-22, maintainer):** [M12](M12-umls-sample.md), the UMLS sample data. The first release has no bundled index.

**Done:** [M13](M13-index-version.md), so that indexes are rebuilt only when necessary. It adds the move to index format 1 to part 5, step 5. Also M10a, M9a, M7a, M9b, M10b, M10c and U1 are complete, and so is the architecture documentation (R2.13). The default threshold is 0.9 (D12 item 6). U1's medspaCy fix is merged into its develop branch. No medspaCy release is needed before this one.

## Decisions to settle before starting

The agent doesn't guess these. Each has a recommendation.

1. **Repository visibility and owner at release.** GitHub's build attestations (`actions/attest-build-provenance`) need a public repository or GitHub Enterprise Cloud. The PyPI publisher is tied to the owner, repository, workflow and environment, so a move to another org means replacing the pending publisher first (release-setup note). *Recommended:* make the repository public under its final owner before the first PyPI publish. If it stays private, the GitHub attestations in part 2 are left out, and PyPI's own attestations (part 2) still apply.
2. **First PyPI version.** The workspace is at 0.0.2, already used for the draft GitHub release. *Recommended:* `0.1.0`, a fresh number for the first public release. Below 1.0, PyPI and pip treat it as an ordinary release, not a prerelease, unless the version says otherwise.
3. **A `pypi` environment with a required reviewer.** **Decided 2026-12-21: yes.** The publish job waits for the maintainer's approval in GitHub, after the draft release has been checked. The pending publisher on PyPI already uses `pypi` (release-setup note). The maintainer still has to create the environment in GitHub (part 5, step 3).
4. **A TestPyPI dry run.** *Recommended:* yes, once, before the first real publish. It needs a pending publisher on TestPyPI too (environment `testpypi`), and runs only by hand (`workflow_dispatch` with an input), never on a tag.
5. **Dependency auditing tools (D11).** *Recommended:*
   - Rust: `cargo-deny` in `ci.yml`, for advisories and licenses. It also replaces `cargo-audit`.
   - Python: `pip-audit` in `ci.yml`, on the locked dependencies exported from `uv.lock`.
   - Updates: Dependabot, for `github-actions`, `cargo` and `uv`, weekly, grouped. It is GitHub's own, so it needs no app install, unlike Renovate.
6. **A software bill of materials.** R1.7 says "possibly". *Recommended:* not in this release. Record it as a follow-up.
7. **The CLI in the first release.** The first-release scope includes matching from the Rust CLI. The CLI crate has `publish = false`, and M10c doesn't build CLI binaries. *Recommended:* ship the CLI as source for now, with `cargo install --path crates/cli` documented in the README. Prebuilt CLI binaries on the GitHub release become a follow-up.
8. **crates.io.** Deferred until the project is public (release-setup note). *Recommended:* if decision 1 makes the repository public, the maintainer publishes the core crate by hand after the PyPI release, and the agent prepares its metadata in part 4. Otherwise crates.io stays out of M10. **Overtaken (2026-12-22):** the maintainer published the core crate's 0.0.3 by hand to hold the name, with its metadata, and set up trusted publishing on crates.io (release-setup note). What's left for M10 is publishing the release's version to crates.io by hand (part 5, step 8). A crates.io job in `release.yml` needs `rust-lang/crates-io-auth-action`, which isn't on the allowed list, so it is a follow-up.
9. **D11's status after this task.** *Recommended:* the maintainer marks D11 decided with the answers above. Agents don't edit `decisions.md`.

## What to build

### 1. PyPI publish job in `release.yml`

The maintainer authorizes changing `release.yml` for this. Keep its existing jobs and checks unchanged.

- **New job `pypi`.** It runs only on a version tag, after the `release` job succeeded, in the `pypi` environment (decision 3). It downloads the same artifacts the release job attached. It checks them again with `tools/release/release.py check` against the tag's version, and publishes them with `pypa/gh-action-pypi-publish`, pinned by commit SHA.
- **Permissions:** only this job gets `id-token: write`, plus `contents: read`. No API token or password anywhere.
- **TestPyPI (decision 4):** a `workflow_dispatch` input, `publish-to`, either `none` (the default) or `testpypi`. With `testpypi`, a `testpypi` job publishes the tested artifacts to `https://test.pypi.org/legacy/` in the `testpypi` environment. It never runs on a tag.
- **Order:** the draft GitHub release is created first, and PyPI publishing waits for the environment approval. The release-setup note says the maintainer checks the draft before approving.
- **Never** publish from a pull request run, and never create, move or delete tags.
- Workflow security as in M10c: actions pinned by SHA with a version comment, `persist-credentials: false`, and no untrusted values interpolated into `run:` scripts.

### 2. Build attestations

- `pypa/gh-action-pypi-publish` uploads PEP 740 attestations by default under trusted publishing. Keep that on and say so in the notes.
- If decision 1 makes the repository public: in the `release` job, add `actions/attest-build-provenance`, pinned by SHA, over every wheel and the sdist. Give that job only the extra permissions it needs, `id-token: write` and `attestations: write`. Add a line to the release notes that `tools/release/release.py notes` writes, on how to check a file with `gh attestation verify <file> -R <owner>/<repo>`, and update its tests in `tools/release/tests`.
- If the repository stays private: leave GitHub attestations out, and write that in the notes and in release-setup.

### 3. Dependency auditing and updates (decision 5)

The maintainer authorizes changing `ci.yml` and adding the files below.

- **`deny.toml`** at the repository root, for `cargo-deny`.
  - Advisories: deny vulnerabilities and unmaintained crates. Ignore an advisory only with the maintainer's approval, and only with a comment giving the reason.
  - Licenses: allow the licenses the current dependency tree uses, all permissive. List them in the notes. If any is copyleft or unclear, stop and ask.
  - Bans: report duplicate versions as warnings only.
  - Sources: crates.io only.
- **`ci.yml`:** a job that runs `cargo-deny check` on every push and pull request. Install `cargo-deny` from a pinned version, either with `taiki-e/install-action` pinned by SHA, or with `cargo install --locked --version <x>`. Also a job that runs `pip-audit` on the requirements exported by `uv export --locked --all-groups --no-hashes`. Pin `pip-audit`'s version too.
- **`.github/dependabot.yml`:** `github-actions`, `cargo` and `uv`, weekly, one grouped PR per ecosystem.
- **`ci.yml` badge rule.** `ci.yml` fails unless the README has a status badge for every workflow. New jobs in `ci.yml` need no new badge. A new workflow file would need one, so prefer jobs in `ci.yml`.
- Run both audits locally, if the tools are already installed or can run through `uv run --with` without changing the project. Record the findings in the notes. If either reports a vulnerability today, stop and write it up for the maintainer. Don't upgrade dependencies in this task.

### 4. Metadata and docs for PyPI

The maintainer authorizes these `pyproject.toml` and Cargo manifest changes, and no others.

- **`[project.urls]`** in `pyproject.toml`: Homepage, Source, Issues, Documentation (the README's anchor or the docs folder on GitHub) and Changelog, for the owner in decision 1.
- **Classifiers:** add the operating systems (Windows, macOS, POSIX :: Linux) and the supported Python versions from 3.11 up. Keep "Development Status :: 2 - Pre-Alpha" unless the maintainer says otherwise.
- **The README on PyPI.** PyPI renders `README.md`, but relative links (`docs/...`, `tools/...`) and relative images break there. Make every link in the README absolute, to `https://github.com/<owner>/<repo>/blob/main/...`, or to the release tag if the maintainer prefers. Check that nothing in the README depends on GitHub-only rendering, such as Mermaid. If a diagram does, link to it instead of embedding it.
- **Install section.** Replace "Installing before the PyPI release" with "Installing": `pip install mantis-extractor` and `pip install "mantis-extractor[spacy]"`, the four supported platforms, and that the sdist needs a Rust toolchain. Keep a shorter note that each GitHub release also has the wheels.
- **CLI (decision 7):** a short "Command-line tool" install line, `cargo install --path crates/cli` from a clone, with the Rust version from `rust-toolchain.toml`.
- **`CHANGELOG.md`:** a new file with a 0.1.0 entry (or decision 2's version). Write it for users: what the package does, the four platforms, the default threshold and other deviations from QuickUMLS (link to D12, or better to the migration guide), and the spaCy component. Leave out internal milestones.
- **crates.io metadata (only if decision 8 says so):** add `repository`, `readme` and `keywords` or `categories` to `crates/core/Cargo.toml`, as `cargo package` asks. Run `cargo package -p mantis-extractor --list` and record the list in the notes. Never run `cargo publish`.
- **`docs/notes/release-setup.md`:** update the PyPI section (environment, TestPyPI, attestations), the "To cut a release" steps (including the approval step and checking PyPI afterwards), and crates.io (decision 8).
- **Other user docs** (`docs/guides/`, the GeoNames example's README): wherever they explain installing, point to the PyPI install. Leave milestone notes and task files as they are.

### 5. The first publish (maintainer)

Write this as a checklist in the notes. The agent runs none of it.

1. Merge this task's changes and confirm `ci.yml` and `release.yml` are green on `main`.
2. Make the repository public and move it if decision 1 says so. Then update or replace the pending publishers on PyPI and TestPyPI: owner, repository, `release.yml` and environments `pypi` and `testpypi`.
3. Create the `pypi` and `testpypi` environments in GitHub, with the maintainer as required reviewer.
4. Run `release.yml` by hand with `publish-to: testpypi` and approve it. Then, in a fresh per-user venv on Windows, install from TestPyPI with `pip install --index-url https://test.pypi.org/simple/ --no-deps mantis-extractor` and run `import mantis_extractor`.
5. Before setting the version, move indexes from index format 0, the pre-release format, to index format 1 ([M13](M13-index-version.md)). The layout stays the same.
   - Set `INDEX_FORMAT_VERSION` and `OLDEST_READABLE_FORMAT` to 1 in `crates/core/src/lib.rs`.
   - Add a `GOLDEN` and a `GOLDEN_HEADER` row for index format 1 in `crates/core/tests/index_file.rs`, and a `PINNED` row in `crates/core/src/normalize_fingerprint.rs`. Leave the format-0 rows alone.
   - Commit the `crates/core/tests/fixtures/index-format-1/` fixture, built once by the release, with a README like format 0's. Change the format-0 fixture's test to expect the "older" error.
   - Give format 0 its own "older" wording: `{path} was built by a pre-release version of mantis-extractor ({built_by}); rebuild the index with this version`. A comment in `format_message` (`crates/core/src/index/mod.rs`) marks the place.
   - Rebuild the bundled sample index (M12) and the maintainer's indexes, and update the README table of library versions and index formats.

   Then set the version (decision 2), cut the release as the release-setup note says, and check the draft GitHub release.
6. Approve the `pypi` job. When it's done, check the project page on PyPI: README, links, metadata and attestations. In fresh venvs, run `pip install mantis-extractor` on at least Windows and one Linux machine, and `pip install "mantis-extractor[spacy]"` once with the component in a pipeline.
7. Publish the draft GitHub release.
8. If decision 8 says so, publish the core crate to crates.io by hand, then set up trusted publishing on crates.io.

## Testing

Agents can't push, so the workflow changes are first tested when the maintainer pushes the branch.

- Run `actionlint` on the workflows if it's already installed. Don't install it.
- Check that `release.yml` still parses as before for pull requests, and that the new jobs can't run on a pull request.
- `uv run maturin build --release --locked` and `uv run maturin sdist` into a scratch folder, then `tools/release/release.py check` on them.
- Render the README the way PyPI does, with `uv run --with readme-renderer python -m readme_renderer README.md -o <scratch>/readme.html`, and check that it renders without errors. List any link that is still relative.
- The two audits from part 3, run locally.
- The nine AGENTS.md commands.

## Allowed dependencies

- GitHub Actions: those in `release.yml` today, plus `pypa/gh-action-pypi-publish`, `actions/attest-build-provenance`, and optionally `taiki-e/install-action`. All pinned by SHA.
- Tools run in CI only, not added to the project: `cargo-deny`, `pip-audit`.
- For local checks only, through `uv run --with`: `pip-audit`, `readme-renderer`.
- No new Rust crates, and no new Python runtime or `dev` dependencies.

If something else seems needed, stop and write the question.

## Out of scope

- Any publish, tag, release, account or repository-setting change. The maintainer does all of these (part 5).
- Prebuilt CLI binaries, and putting the CLI in the wheel (decision 7).
- A docs site (R0.5) and an SBOM (decision 6).
- Benchmarks in CI (R5.6, deferred until after the first release).
- M7b (CLI options for entry ranking and the invalid-middle rule).
- Library code, matching behavior, defaults and tests other than for the release tooling.
- Upgrading dependencies, even if an audit finds an old one. Report it instead.
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/` or `AGENTS.md`.

## Done when

- `release.yml` has the PyPI job (and TestPyPI, per decision 4) and the attestations per decision 1. `ci.yml` runs `cargo-deny` and `pip-audit`, and `dependabot.yml` exists.
- The package metadata, README, changelog and release-setup note are updated as in part 4. The README renders cleanly with absolute links.
- The local builds pass `release.py check`, both audits are clean or their findings are written up, and the nine AGENTS.md commands pass.
- The notes have the maintainer's first-publish checklist (part 5).

## Notes file

Write `docs/notes/M10-release.md`, with these sections:
- Summary
- Workflow changes
- Auditing (tools, versions, licenses allowed, findings)
- Metadata and docs
- Local checks
- First-publish checklist for the maintainer
- Questions

Then stop.

## Decisions

(For the maintainer's answers to the questions above.)
