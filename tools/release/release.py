"""Checks and helpers for the release workflow (task M10c), standard library only.

Subcommands:

- ``version [--tag vX.Y.Z]``: print the workspace version from ``Cargo.toml``; with ``--tag``,
  fail unless the tag is ``v`` followed by that version.
- ``check DIR [--version X.Y.Z] [--wheels N]``: list every wheel and sdist in DIR and fail if
  one holds a file it shouldn't (D5, R1.6), lacks a required file, or carries another version.
  With ``--wheels``, also require exactly N wheels and one sdist.
- ``newest-python``: read ``uv python list --only-downloads --output-format json`` on stdin and
  print the newest stable CPython version.
- ``notes DIR --tag vX.Y.Z --repo OWNER/NAME``: print release notes with install commands for
  the files in DIR.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tarfile
import tomllib
import zipfile
from collections.abc import Sequence
from pathlib import Path

PACKAGE = "mantis_extractor"
ROOT = Path(__file__).resolve().parents[2]

# The compiled extension: `_core.pyd` on Windows, `_core.abi3.so` on Linux and macOS.
CORE = re.compile(rf"{PACKAGE}/_core(\.abi3)?\.(pyd|so)")
# The bundled UMLS training sample (M12), listed by exact path. A pattern such as *.mantisdata
# could let a full UMLS index through (D5).
SAMPLE_FILES = tuple(
    f"{PACKAGE}/samples/{name}"
    for name in (
        "__init__.py",
        "README.md",
        "MRCONSO.RRF",
        "MRSTY.RRF",
        "umls_sample.mantis",
        "umls_sample.mantisdata",
    )
)
REQUIRED_IN_WHEEL = (
    f"{PACKAGE}/_core.pyi",
    f"{PACKAGE}/py.typed",
    f"{PACKAGE}/__init__.py",
    *SAMPLE_FILES,
)
# Paths that must be in the sdist, relative to its top folder.
REQUIRED_IN_SDIST = tuple(f"python/{path}" for path in SAMPLE_FILES)

# Paths that must never be in the sdist, relative to its top folder.
SDIST_FORBIDDEN = (
    re.compile(r"target/"),
    re.compile(r"\.venv/"),
    re.compile(r"docs/"),
    re.compile(r"data/"),
    re.compile(r"tools/[^/]+/results/"),
)
MAX_SDIST_FILE = 5 * 1024 * 1024

# Platform tags of the R1.2 wheels, for the release notes.
PLATFORMS = (
    ("win_amd64", "Windows x64"),
    ("macosx", "macOS arm64 (Apple silicon)"),
    ("manylinux_2_28_x86_64", "Linux x86_64 (glibc 2.28 or later)"),
    ("manylinux_2_28_aarch64", "Linux aarch64 (glibc 2.28 or later)"),
)


def workspace_version(cargo_toml: Path = ROOT / "Cargo.toml") -> str:
    """The version in ``[workspace.package]``."""
    with cargo_toml.open("rb") as file:
        return str(tomllib.load(file)["workspace"]["package"]["version"])


def tag_problem(tag: str, version: str) -> str | None:
    """Why the tag doesn't name the version, or None if it does."""
    if tag != f"v{version}":
        return f"tag {tag!r} doesn't match the workspace version (expected 'v{version}')"
    return None


def wheel_problems(name: str, files: Sequence[str]) -> list[str]:
    """What is wrong with a wheel's file list."""
    problems: list[str] = []
    dist_info = re.compile(rf"{PACKAGE}-[^/]+\.dist-info/.+")
    python_file = re.compile(rf"{PACKAGE}/(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_]*\.py")
    for file in files:
        if CORE.fullmatch(file) or dist_info.fullmatch(file) or python_file.fullmatch(file):
            continue
        if file in REQUIRED_IN_WHEEL:
            continue
        problems.append(f"{name}: unexpected file {file}")
    if sum(1 for file in files if CORE.fullmatch(file)) != 1:
        problems.append(f"{name}: expected exactly one compiled _core module")
    for required in REQUIRED_IN_WHEEL:
        if required not in files:
            problems.append(f"{name}: missing {required}")
    if not any(re.fullmatch(r"[^/]+\.dist-info/licenses/LICENSE", file) for file in files):
        problems.append(f"{name}: missing the license")
    return problems


def sdist_problems(name: str, members: Sequence[tuple[str, int]]) -> list[str]:
    """What is wrong with an sdist's (path, size) list; paths include the top folder."""
    problems: list[str] = []
    inners: set[str] = set()
    for path, size in members:
        inner = path.split("/", 1)[1] if "/" in path else ""
        inners.add(inner)
        if any(pattern.match(inner) for pattern in SDIST_FORBIDDEN):
            problems.append(f"{name}: forbidden path {inner}")
        if size > MAX_SDIST_FILE:
            problems.append(f"{name}: {inner} is {size} bytes, over {MAX_SDIST_FILE}")
    for required in REQUIRED_IN_SDIST:
        if required not in inners:
            problems.append(f"{name}: missing {required}")
    return problems


def version_problem(name: str, version: str) -> str | None:
    """Why the file name doesn't carry the version, or None if it does."""
    if name.startswith(f"{PACKAGE}-{version}-") or name == f"{PACKAGE}-{version}.tar.gz":
        return None
    return f"{name}: doesn't carry version {version}"


def wheel_files(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as wheel:
        return [info.filename for info in wheel.infolist() if not info.is_dir()]


def sdist_members(path: Path) -> list[tuple[str, int]]:
    with tarfile.open(path) as sdist:
        return [(member.name, member.size) for member in sdist.getmembers() if member.isfile()]


def check(folder: Path, version: str | None, wheels: int | None) -> list[str]:
    """Print each distribution's files and return every problem found."""
    problems: list[str] = []
    wheel_paths = sorted(folder.glob("*.whl"))
    sdist_paths = sorted(folder.glob("*.tar.gz"))
    if not wheel_paths and not sdist_paths:
        problems.append(f"no wheel or sdist in {folder}")
    for path in wheel_paths:
        files = wheel_files(path)
        print(path.name)
        for file in files:
            print(f"  {file}")
        problems += wheel_problems(path.name, files)
    for path in sdist_paths:
        members = sdist_members(path)
        print(path.name)
        for member, size in members:
            print(f"  {member} ({size} bytes)")
        problems += sdist_problems(path.name, members)
    if version is not None:
        for path in [*wheel_paths, *sdist_paths]:
            if (problem := version_problem(path.name, version)) is not None:
                problems.append(problem)
    if wheels is not None:
        if len(wheel_paths) != wheels:
            problems.append(f"expected {wheels} wheels, found {len(wheel_paths)}")
        if len(sdist_paths) != 1:
            problems.append(f"expected 1 sdist, found {len(sdist_paths)}")
    return problems


def newest_python(downloads: list[dict[str, object]]) -> str:
    """The newest stable default-build CPython in ``uv python list`` JSON output."""
    stable = [
        str(entry["version"])
        for entry in downloads
        if entry.get("implementation") == "cpython"
        and entry.get("variant") == "default"
        and re.fullmatch(r"\d+\.\d+\.\d+", str(entry.get("version")))
    ]
    if not stable:
        raise ValueError("no stable CPython in the list")
    return max(stable, key=lambda version: tuple(int(part) for part in version.split(".")))


def release_notes(names: Sequence[str], tag: str, repo: str) -> str:
    """Install instructions for the release's files."""
    base = f"https://github.com/{repo}/releases/download/{tag}"
    lines = [
        "Prebuilt wheels for Python 3.11 and later. Installing a wheel needs no compiler, "
        "Rust or admin rights.",
        "",
        "Make a virtual environment, then install the wheel for your platform:",
        "",
    ]
    wheels = sorted(name for name in names if name.endswith(".whl"))
    for platform, label in PLATFORMS:
        for name in wheels:
            if platform in name:
                lines += [f"**{label}**", "```", f"pip install {base}/{name}", "```", ""]
    lines += [
        'Add the spaCy component with `pip install "<wheel>[spacy]"`.',
        "",
        "If the repository is private, `pip install <URL>` can't sign in. Download the file "
        "from this page while signed in to GitHub (or with `gh release download "
        f"{tag} -R {repo} -p '<wheel>'`), then run `pip install <file>`.",
        "",
        "The `.tar.gz` is the source distribution. Building it needs a Rust toolchain (and the "
        "MSVC Build Tools on Windows); use a wheel instead. `SHA256SUMS` lists each file's "
        "checksum.",
        "",
        "Each wheel and the sdist has a build provenance attestation from this repository's "
        "release workflow. With the GitHub CLI, check a downloaded file with "
        f"`gh attestation verify <file> -R {repo}`.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Checks and helpers for the release workflow.")
    commands = parser.add_subparsers(dest="command", required=True)
    version_command = commands.add_parser("version")
    version_command.add_argument("--tag")
    check_command = commands.add_parser("check")
    check_command.add_argument("folder", type=Path)
    check_command.add_argument("--version")
    check_command.add_argument("--wheels", type=int)
    commands.add_parser("newest-python")
    notes_command = commands.add_parser("notes")
    notes_command.add_argument("folder", type=Path)
    notes_command.add_argument("--tag", required=True)
    notes_command.add_argument("--repo", required=True)
    args = parser.parse_args(argv)

    if args.command == "version":
        version = workspace_version()
        if args.tag is not None and (problem := tag_problem(args.tag, version)) is not None:
            print(problem, file=sys.stderr)
            return 1
        print(version)
        return 0
    if args.command == "check":
        problems = check(args.folder, args.version, args.wheels)
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        return 1 if problems else 0
    if args.command == "newest-python":
        print(newest_python(json.load(sys.stdin)))
        return 0
    names = [path.name for path in sorted(args.folder.iterdir())]
    print(release_notes(names, args.tag, args.repo), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
