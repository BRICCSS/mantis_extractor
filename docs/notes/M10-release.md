# M10 notes: first release on PyPI

Task: [tasks/M10-release.md](../tasks/M10-release.md). Parts 1–4, done 2026-12-22 on the maintainer's machine. Part 5 is the maintainer's checklist at the end.

## Decisions

The maintainer accepted every recommendation in the task (2026-12-22):

1. The repository is public under `BRICCSS`, so GitHub build attestations are in.
2. The first PyPI version is `0.1.0`.
3. A `pypi` environment with a required reviewer (decided earlier).
4. One TestPyPI dry run before the real publish.
5. `cargo-deny` and `pip-audit` in `ci.yml`, and Dependabot.
6. No separate SBOM in this release. Maturin already puts a CycloneDX SBOM of the Rust dependencies in every wheel (`*.dist-info/sboms/mantis-extractor-python.cyclonedx.json`).
7. The CLI ships as source, installed with `cargo install --path crates/cli`.
8. Overtaken: the core crate's 0.0.3 is already on crates.io, published by hand to hold the name, with trusted publishing set up there. The release's version is published to crates.io by hand (part 5).
9. The maintainer marks D11 decided. Agents don't edit `decisions.md`.

M12 (the UMLS sample data) moved to the next release, so this release bundles no index.

## What changed

### 1. PyPI publishing (`release.yml`)

- **`pypi` job.** It runs only on a pushed `v*` tag (`github.event_name == 'push' && github.ref_type == 'tag'`), after the `release` job has created the draft GitHub release, in the `pypi` environment. It downloads the same tested artifacts, runs `release.py check --wheels 4` on them again, and publishes with `pypa/gh-action-pypi-publish` v1.14.3, pinned by SHA. It has only `contents: read` and `id-token: write`. There is no token or password anywhere.
- **`testpypi` job.** It runs only when the workflow is run by hand with the new `publish-to` input set to `testpypi`, never on a tag, in the `testpypi` environment. It publishes to `https://test.pypi.org/legacy/`. The input's default is `none`, so a run by hand still only builds and tests.
- Neither job can run on a pull request: one needs a pushed tag, the other a manual run.
- The existing jobs are unchanged, apart from the `release` job's attestation step below.

### 2. Attestations

- `pypa/gh-action-pypi-publish` uploads PEP 740 attestations by default under trusted publishing; the job leaves that on.
- The `release` job attests every wheel and the sdist with `actions/attest-build-provenance` v4.2.2, pinned by SHA, before creating the draft release. The job gained `id-token: write` and `attestations: write`.
- `tools/release/release.py notes` adds a paragraph on checking a file with `gh attestation verify <file> -R <owner>/<repo>`, with a new test (13 tests now).

### 3. Dependency auditing and updates

- **`deny.toml`:** every advisory is an error, including unmaintained crates (`unmaintained = "all"`) and yanked ones. There are no ignores. Duplicate versions are warnings. Sources are crates.io only. The CLI and Python crates are skipped for licenses, as unpublished.
- **Licenses allowed** are exactly those the tree needs today, all permissive: `Apache-2.0`, `Apache-2.0 WITH LLVM-exception` (`target-lexicon`, which offers nothing else), `BSD-3-Clause` (`deunicode`), `MIT` and `Unicode-3.0` (`unicode-ident`, `unicode-normalization`). Other licenses in the tree only appear as alternatives in OR expressions, next to MIT or Apache-2.0: LGPL-2.1-or-later (`r-efi`), Unlicense (`csv`, `memchr`), BSL-1.0 (`ryu`) and Zlib (`tinyvec`). None is copyleft-only.
- **`ci.yml`:** two new jobs. `cargo-deny` installs cargo-deny 0.22.3 with `taiki-e/install-action` v2.91.6, pinned by SHA, and runs `cargo deny check`. `pip-audit` exports the locked requirements with `uv export --locked --all-groups --all-extras --no-hashes --no-emit-project` and runs `pip-audit` 2.10.1 on them through `uvx`. No new workflow file, so the README badge rule is unaffected.
- **`.github/dependabot.yml`:** weekly, one grouped PR each for GitHub Actions, Cargo and uv, for the repository root only. The benchmark tools' own lockfiles (`tools/*/Cargo.lock`) are left out on purpose.

### 4. Metadata and docs

- **`pyproject.toml`:** `[project.urls]` (Homepage, Source, Issues, Documentation, Changelog), the three operating systems, and Python 3.11 to 3.14 as classifiers. 3.14 is the newest stable CPython today. "Development Status :: 2 - Pre-Alpha" stays. `uv lock --check` passes; the lockfile doesn't change.
- **README:** "Installing before the PyPI release" became "Installing": `pip install mantis-extractor`, the spaCy extra, the four platforms, and that other platforms build the sdist and need Rust. A note says each GitHub release has the wheels too. There are new short sections for the command-line tool (`cargo install --path crates/cli`, Rust 1.85 or later) and the Rust crate. All 25 relative links are now absolute GitHub links: `blob/main` for files and `tree/main` for folders, with anchors kept. There is no Mermaid or other GitHub-only rendering in the README.
- **`CHANGELOG.md`** (new): a 0.1.0 entry for users, dated "unreleased". It covers the install, the platforms, the features, index format 0, which indexes from 0.0.3 on already have, and the differences from QuickUMLS, with links to the threshold and migration guides.
- **Other docs:** the migration guide now says to install the spaCy extra from PyPI. The worked examples don't explain installing, so they are unchanged.
- **`docs/notes/release-setup.md`:**
  - how the `pypi` job uses the pending publisher
  - the environments and the TestPyPI publisher still to set up
  - running TestPyPI
  - attestations
  - the new "To cut a release" steps, with the approval and the PyPI check
  - crates.io: the CI job is a follow-up
  - a new "Dependency auditing" section
- **Plan and tasks:** M13 is marked done and approved, M12 moved to the next release, and M10 is in progress with the decisions above.

## Checks run here

- The nine AGENTS.md commands all pass: 158 Rust tests and 146 Python tests (1 skipped). `uv run pytest tools/release` passes 13 tests, and `uv run pyright tools/release` is clean.
- **pip-audit** on the 175 locked requirements: "No known vulnerabilities found" (2026-12-22).
- **cargo-deny was not run locally.** It isn't installed and the task doesn't allow installing it, so its first CI run, on this change's pull request, was its test.
  - That run passed bans, licenses and sources. It failed advisories on two advisories against `serde_json` 1.0.156: [RUSTSEC-2026-0649](https://rustsec.org/advisories/RUSTSEC-2026-0649) (a `RawValue` deserialized from a `Map` skips validation) and [RUSTSEC-2026-0650](https://rustsec.org/advisories/RUSTSEC-2026-0650) (parsing a `Value` from crafted input can overflow the stack). Both are fixed in 1.0.157.
  - Only the CLI depends on `serde_json`, and it only writes JSON (`serde_json::to_writer`); it never parses or deserializes any. So neither advisory affected it in practice, and the core crate and the Python package don't use `serde_json` at all.
  - With the maintainer's approval, `cargo update -p serde_json` moved `Cargo.lock` to 1.0.157 and changed nothing else. Clippy and the 158 Rust tests pass with it. No advisory is ignored in `deny.toml`.
- **actionlint was not run;** it isn't installed. The three YAML files parse. Each job's `if`, `permissions` and environment were checked: only `release`, `pypi` and `testpypi` get `id-token: write`, and only the publish jobs use an environment.
- **Packages:** `maturin build --release --locked` and `maturin sdist` into a scratch folder, then `release.py check --version 0.0.3` pass. The wheel's METADATA has the new URLs and classifiers.
- **README as PyPI renders it** (`readme_renderer` with its Markdown extra): renders without errors, with no relative links left.
- **On this machine,** uv could no longer create its launchers in throwaway environments partway through the session ("Failed to update Windows PE resources"), so the YAML and README checks ran in a scratch `python -m venv` instead. This only affects local checks, not CI.

## Follow-ups and questions for the maintainer

- **crates.io in CI.** A crates.io job in `release.yml` needs `rust-lang/crates-io-auth-action`, which isn't on this task's allowed list. Until it exists, the trusted publisher on crates.io goes unused, and each release's crate is published by hand with the API token.
- **The release notes' private-repository paragraph.** `release.py notes` still says what to do "if the repository is private". That's harmless now that it's public, but it could go.
- **GitHub marks 0.x releases as prereleases** (M10c); PyPI treats 0.1.0 as an ordinary release. Say if the GitHub release should be marked as a full release.
- **Prebuilt CLI binaries** (decision 7) and a fuller SBOM (decision 6) remain follow-ups.

## Part 5: the first publish (maintainer)

The agent runs none of this.

**Done (2026-12-22): 0.1.0 is released.** Steps 6–11 are done: the `v0.1.0` tag (on the PR #8 merge), the draft release with its attestations, the approved `pypi` job, [PyPI](https://pypi.org/project/mantis-extractor/), a test install on a minimal, locked-down Windows machine, the [GitHub release](https://github.com/BRICCSS/mantis_extractor/releases/tag/v0.1.0), 0.1.0 on crates.io, and D11 marked decided. The release went ahead after the maintainer's decision to keep index format 0, which replaced the earlier plan to wait for the paper's experiments.

**Progress before the release (2026-12-22):**
- Step 1 is done: parts 1–4 merged in PR #4, with every check green.
- Step 3 is done: both environments exist, with required reviewers.
- Steps 2 and 4, TestPyPI, are skipped for 0.1.0, because test.pypi.org was down (maintainer's decision; see the release-setup note).
- **Step 5 is dropped** (maintainer, 2026-12-22): the first release keeps index format 0, so existing indexes, including the paper experiments' provisional ones, need no rebuild, and the release doesn't wait for the experiments. Code comments, two test names, the format-0 fixture's README, the README's table and `CHANGELOG.md` now call format 0 the first release's format. The behavior is unchanged.

1. Merge this change. Confirm `ci.yml` is green on `main`, including the first runs of `cargo-deny` and `pip-audit`. The pull request also runs `release.yml`'s build and test jobs, because it touches the workflow; they should pass, and no publish job should appear.
2. The repository is already public under `BRICCSS`, and the PyPI pending publisher matches it (release-setup note). Add the TestPyPI account and its pending publisher, with environment `testpypi`.
3. Create the `pypi` and `testpypi` environments in GitHub, with yourself as required reviewer.
4. Run `release.yml` by hand on `main` with `publish-to: testpypi`, and approve it. TestPyPI gets the current version, 0.0.3. In a fresh per-user venv on Windows, run `pip install --index-url https://test.pypi.org/simple/ --no-deps mantis-extractor` and `python -c "import mantis_extractor"`.
5. ~~Move indexes to index format 1.~~ Dropped: 0.1.0 keeps index format 0.
6. Set the version to `0.1.0`: in the root `Cargo.toml`, both places, then `cargo check` and `uv sync`. Date the `CHANGELOG.md` entry. Commit, push, and wait for CI. Tag `v0.1.0` and push the tag.
7. When the draft release appears, check its files (four wheels, the sdist and `SHA256SUMS`) and its notes. Then approve the `pypi` job.
8. Check the project page on PyPI: the README, the links, the metadata and the attestations. In fresh venvs, run `pip install mantis-extractor` on Windows and on at least one Linux machine, and `pip install "mantis-extractor[spacy]"` once with the component in a pipeline.
9. Publish the draft GitHub release.
10. Publish the core crate's 0.1.0 to crates.io by hand: `cargo publish -p mantis-extractor`.
11. Mark D11 decided in `decisions.md` (decision 9), and M10 done in the plan.
