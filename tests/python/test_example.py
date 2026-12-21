"""The GeoNames worked example in docs/examples/geonames (M9a step 16, R9.8).

Its files run unchanged on the synthetic fixture, copied in as cities500.txt, and its README
quotes them in full.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "docs/examples/geonames"
FIXTURE = ROOT / "crates/core/tests/fixtures/synthetic/geonames.txt"
FILES = ("geonames.toml", "extractor.toml", "example.py", "keep_population.py")

# The matches of example.py's sentence; crates/cli/tests/example.rs expects the same ones from
# the CLI and the config.
EXPECTED = [
    "geonames:9000005 Port Cinderwick GB, P, code:PPL",
    "geonames:9000001 Zélbrook FR, P, code:PPLC",
    "geonames:9000002 Zélbrook CA, P, code:PPL",
]


def copy_example(folder: Path) -> None:
    for name in FILES:
        shutil.copyfile(EXAMPLE / name, folder / name)
    shutil.copyfile(FIXTURE, folder / "cities500.txt")


def run(folder: Path, *args: str) -> str:
    result = subprocess.run(
        [sys.executable, *args],
        cwd=folder,
        capture_output=True,
        check=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    return result.stdout


def test_example_py_prints_the_expected_matches(tmp_path: Path) -> None:
    # R9.8: example.py builds the index, opens it and matches one sentence.
    copy_example(tmp_path)
    sentence = "The ferry left Port Cinderwick for Zélbrook at dawn."
    assert run(tmp_path, "example.py", sentence).splitlines() == EXPECTED
    assert (tmp_path / "geonames.mantis").exists()


def test_keep_population_drops_small_places_and_copies_other_lines(tmp_path: Path) -> None:
    # Proposal section 8: class P rows below the minimum or with no population are dropped;
    # every other line is copied byte for byte.
    copy_example(tmp_path)
    run(tmp_path, "keep_population.py", "cities500.txt", "cities1000.txt", "1000")
    lines = FIXTURE.read_bytes().splitlines(keepends=True)
    dropped = (b"9000002\t", b"9000007\t", b"9000013\t")
    kept = b"".join(line for line in lines if not line.startswith(dropped))
    assert (tmp_path / "cities1000.txt").read_bytes() == kept
    assert len(lines) - len(kept.splitlines()) == len(dropped)


def test_readme_quotes_every_file_in_full() -> None:
    # Task step 16: the walkthrough can't drift from the files CI runs.
    readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```(?:toml|python)\n(.*?)```", readme, flags=re.DOTALL)
    for name in FILES:
        text = (EXAMPLE / name).read_text(encoding="utf-8")
        assert text in blocks, name
