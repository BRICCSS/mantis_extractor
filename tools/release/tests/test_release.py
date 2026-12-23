"""release.py (task M10c): contents checks, version checks and release notes, on made-up files."""

import io
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from release import (
    SAMPLE_FILES,
    check,
    newest_python,
    release_notes,
    sdist_problems,
    tag_problem,
    version_problem,
    wheel_problems,
    workspace_version,
)

GOOD_WHEEL = [
    "mantis_extractor/__init__.py",
    "mantis_extractor/_core.pyd",
    "mantis_extractor/_core.pyi",
    "mantis_extractor/py.typed",
    "mantis_extractor/spacy_component.py",
    *SAMPLE_FILES,
    "mantis_extractor-0.0.1.dist-info/METADATA",
    "mantis_extractor-0.0.1.dist-info/licenses/LICENSE",
    "mantis_extractor-0.0.1.dist-info/sboms/mantis-extractor-python.cyclonedx.json",
    "mantis_extractor-0.0.1.dist-info/RECORD",
]


def test_a_complete_wheel_passes() -> None:
    assert wheel_problems("w", GOOD_WHEEL) == []


def test_the_linux_and_macos_extension_name_passes() -> None:
    files = [f.replace("_core.pyd", "_core.abi3.so") for f in GOOD_WHEEL]
    assert wheel_problems("w", files) == []


def test_unexpected_wheel_files_fail() -> None:
    for extra in (
        "mantis_extractor/index.mantis",
        "MRCONSO.RRF",
        "mantis_extractor/data/x.txt",
        # M12: only the sample's own files, by exact path, never another index or RRF file.
        "mantis_extractor/samples/umls.mantisdata",
        "mantis_extractor/samples/umls_sample.mantis.18f3b5cf7ceaa854.mantisdata",
        "mantis_extractor/samples/MRREL.RRF",
        "mantis_extractor/MRCONSO.RRF",
    ):
        assert wheel_problems("w", [*GOOD_WHEEL, extra]) == [f"w: unexpected file {extra}"]


def test_missing_wheel_files_fail() -> None:
    for required in ("mantis_extractor/_core.pyi", "mantis_extractor/py.typed", *SAMPLE_FILES):
        files = [f for f in GOOD_WHEEL if f != required]
        assert wheel_problems("w", files) == [f"w: missing {required}"]
    no_core = [f for f in GOOD_WHEEL if not f.endswith(".pyd")]
    assert wheel_problems("w", no_core) == ["w: expected exactly one compiled _core module"]
    no_license = [f for f in GOOD_WHEEL if not f.endswith("LICENSE")]
    assert wheel_problems("w", no_license) == ["w: missing the license"]


SDIST_TOP = "mantis_extractor-0.0.1"
SDIST_SAMPLE = [f"{SDIST_TOP}/python/{path}" for path in SAMPLE_FILES]


def test_sdist_forbidden_paths_and_large_files_fail() -> None:
    top = SDIST_TOP
    sample = [(path, 10) for path in SDIST_SAMPLE]
    good = [(f"{top}/crates/core/src/lib.rs", 100), (f"{top}/crates/core/tests/fixtures/x", 10)]
    assert sdist_problems("s", [*good, *sample]) == []
    for bad in ("target/release/x", ".venv/x", "docs/plan.md", "data/x", "tools/m/results/r"):
        assert sdist_problems("s", [(f"{top}/{bad}", 1), *sample]) == [f"s: forbidden path {bad}"]
    big = [(f"{top}/crates/big.bin", 6 * 1024 * 1024), *sample]
    assert len(sdist_problems("s", big)) == 1


def test_sdist_without_the_sample_fails() -> None:
    # M12 part B step 4: the sdist must hold every file of the bundled sample.
    for missing in SDIST_SAMPLE:
        members = [(path, 10) for path in SDIST_SAMPLE if path != missing]
        inner = missing.split("/", 1)[1]
        assert sdist_problems("s", members) == [f"s: missing {inner}"]


def test_tag_must_name_the_workspace_version() -> None:
    assert tag_problem("v0.0.1", "0.0.1") is None
    assert tag_problem("0.0.1", "0.0.1") is not None
    assert tag_problem("v0.0.2", "0.0.1") is not None


def test_workspace_version_reads_cargo_toml(tmp_path: Path) -> None:
    cargo = tmp_path / "Cargo.toml"
    cargo.write_text('[workspace.package]\nversion = "1.2.3"\n', encoding="utf-8")
    assert workspace_version(cargo) == "1.2.3"


def test_file_names_must_carry_the_version() -> None:
    assert version_problem("mantis_extractor-0.0.1-cp311-abi3-win_amd64.whl", "0.0.1") is None
    assert version_problem("mantis_extractor-0.0.1.tar.gz", "0.0.1") is None
    assert version_problem("mantis_extractor-0.0.10-cp311-abi3-win_amd64.whl", "0.0.1")


def write_wheel(path: Path, files: list[str]) -> None:
    with zipfile.ZipFile(path, "w") as wheel:
        for name in files:
            wheel.writestr(name, "x")


def write_sdist(path: Path, files: list[str]) -> None:
    with tarfile.open(path, "w:gz") as sdist:
        for name in files:
            info = tarfile.TarInfo(name)
            info.size = 1
            sdist.addfile(info, io.BytesIO(b"x"))


def test_check_counts_wheels_and_sdists(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_wheel(tmp_path / "mantis_extractor-0.0.1-cp311-abi3-win_amd64.whl", GOOD_WHEEL)
    write_sdist(
        tmp_path / "mantis_extractor-0.0.1.tar.gz",
        ["mantis_extractor-0.0.1/README.md", *SDIST_SAMPLE],
    )
    assert check(tmp_path, "0.0.1", 1) == []
    assert check(tmp_path, "0.0.1", 4) == ["expected 4 wheels, found 1"]
    assert check(tmp_path, "0.0.2", None) != []
    assert "mantis_extractor/_core.pyd" in capsys.readouterr().out


def test_check_fails_on_an_empty_folder(tmp_path: Path) -> None:
    assert check(tmp_path, None, None) != []


def test_newest_python_skips_prereleases_and_free_threaded_builds() -> None:
    downloads: list[dict[str, object]] = [
        {"implementation": "cpython", "variant": "default", "version": "3.11.15"},
        {"implementation": "cpython", "variant": "default", "version": "3.14.5"},
        {"implementation": "cpython", "variant": "default", "version": "3.9.25"},
        {"implementation": "cpython", "variant": "default", "version": "3.15.0b2"},
        {"implementation": "cpython", "variant": "freethreaded", "version": "3.14.6"},
        {"implementation": "pypy", "variant": "default", "version": "3.16.0"},
    ]
    assert newest_python(downloads) == "3.14.5"
    with pytest.raises(ValueError, match="no stable CPython"):
        newest_python([])


def test_release_notes_give_one_install_command_per_platform() -> None:
    names = [
        "SHA256SUMS",
        "mantis_extractor-0.0.1-cp311-abi3-macosx_11_0_arm64.whl",
        "mantis_extractor-0.0.1-cp311-abi3-manylinux_2_28_aarch64.whl",
        "mantis_extractor-0.0.1-cp311-abi3-manylinux_2_28_x86_64.whl",
        "mantis_extractor-0.0.1-cp311-abi3-win_amd64.whl",
        "mantis_extractor-0.0.1.tar.gz",
    ]
    notes = release_notes(names, "v0.0.1", "owner/repo")
    base = "pip install https://github.com/owner/repo/releases/download/v0.0.1/"
    commands = [line for line in notes.splitlines() if line.startswith("pip install ")]
    assert commands == [base + name for name in sorted(names[1:5], key=_platform_order)]


def test_release_notes_say_how_to_verify_an_attestation() -> None:
    notes = release_notes(["mantis_extractor-0.0.1.tar.gz"], "v0.0.1", "owner/repo")
    assert "`gh attestation verify <file> -R owner/repo`" in notes


def _platform_order(name: str) -> int:
    order = ("win_amd64", "macosx", "manylinux_2_28_x86_64", "manylinux_2_28_aarch64")
    return next(i for i, platform in enumerate(order) if platform in name)
