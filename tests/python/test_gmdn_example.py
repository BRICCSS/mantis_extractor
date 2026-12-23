"""The GMDN worked example in docs/examples/gmdn (task X10, R9.8).

Its files run unchanged on the synthetic fixture, copied in as gmdnTerms.txt. The fixture has
the real file's header and format, with made-up names, definitions and codes (9000001 onward).
The README quotes every file in full. Its output comes from the real gmdnTerms.txt and can't be
checked offline: its lines are checked only for their shape.

The README has one python block, example.py itself, which runs here as a script; its console
blocks (build --mapping, match --index, match --config, python example.py) run in the example's
folder.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from mantis_extractor import Extractor, Source, Vocabulary

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "docs/examples/gmdn"
FIXTURE = ROOT / "crates/core/tests/fixtures/synthetic/gmdnTerms.txt"
FILES = ("gmdn.toml", "extractor.toml", "example.py")
COLUMNS = 6  # PrimaryDI|gmdnPTName|gmdnPTDefinition|gmdnCode|gmdnCodeStatus|implantable
FENCE = re.compile(r"^```(\w+)\n(.*?)^```$", re.MULTILINE | re.DOTALL)

# example.py's default sentence, which the README's outputs come from.
README_SENTENCE = (
    "The patient went home with an incentive spirometer, a pulse oximeter, "
    "two gastrostomy tubes, an electric breast pump and a PICC line."
)
# A sentence with fixture names: exact, in another case, plural, one name on two codes, and a
# name with a comma ("Tarnel suction wand, single-use") written without its qualifier.
SENTENCE = (
    "We fitted a Halvex breathing hood, two velmora drainage sleeves, a Quillon feeding loop "
    "and an Orrin pressure collar; the Tarnel suction wand was discarded."
)

# Task X10 Part A: lowercase index, the library's default threshold (0.9). Best match orders
# groups by score, then by position (reference section 7). "Orrin pressure collar" is one
# name on two codes, so its group has both. "velmora drainage sleeves" is an approximate match
# of "Velmora drainage sleeve". The Tarnel name has a comma and isn't matched (decisions D12
# item 2: spans stop at the comma).
EXPECTED = [
    "gmdn:9000007 'Halvex breathing hood' -> 'halvex breathing hood' 1.00 status:Active",
    "gmdn:9000005 'Orrin pressure collar' -> 'orrin pressure collar' 1.00 status:Active",
    "gmdn:9000006 'Orrin pressure collar' -> 'orrin pressure collar' 1.00 status:Obsolete",
    "gmdn:9000002 'Quillon feeding loop' -> 'quillon feeding loop' 1.00 implantable:true, "
    "status:Active",
    "gmdn:9000001 'velmora drainage sleeves' -> 'velmora drainage sleeve' 0.95 status:Active",
]


def cli_binary() -> Path | None:
    """The CLI that `cargo test` builds, or MANTIS_EXTRACTOR_CLI if set."""
    if override := os.environ.get("MANTIS_EXTRACTOR_CLI"):
        return Path(override)
    name = "mantis-extractor.exe" if sys.platform == "win32" else "mantis-extractor"
    target = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target"))
    for profile in ("debug", "release"):
        if (target / profile / name).is_file():
            return target / profile / name
    return None


def require_cli() -> Path:
    cli = cli_binary()
    if cli is None:
        pytest.skip("build the CLI first (cargo test or cargo build), or set MANTIS_EXTRACTOR_CLI")
    return cli


def copy_example(folder: Path, sentence: str = SENTENCE) -> Path:
    """The example's files with the fixture as gmdnTerms.txt and one document holding the
    sentence."""
    for name in FILES:
        shutil.copyfile(EXAMPLE / name, folder / name)
    shutil.copyfile(FIXTURE, folder / "gmdnTerms.txt")
    (folder / "texts").mkdir()
    (folder / "texts/discharge.txt").write_text(sentence, encoding="utf-8")
    return folder


def run(folder: Path, command: list[str]) -> str:
    result = subprocess.run(
        command,
        cwd=folder,
        capture_output=True,
        check=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    return result.stdout


def jsonl(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines()]


def readme_blocks(kind: str) -> list[str]:
    readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
    return [code for found, code in FENCE.findall(readme) if found == kind]


def test_example_py_prints_the_expected_matches(tmp_path: Path) -> None:
    # R9.8: example.py builds the index, opens it and matches one sentence.
    folder = copy_example(tmp_path)
    assert run(folder, [sys.executable, "example.py", SENTENCE]).splitlines() == EXPECTED
    assert (folder / "gmdn.mantis").exists()


def test_config_through_the_cli_equals_example_py(tmp_path: Path) -> None:
    # Task X10 Part A step 3: match --config gives example.py's matches, with the same
    # qualified_id, offsets, text and categories.
    cli = require_cli()
    folder = copy_example(tmp_path)
    run(folder, [sys.executable, "example.py", SENTENCE])
    rows = jsonl(run(folder, [str(cli), "match", "--config", "extractor.toml", "--input", "texts"]))
    assert [r["source"] for r in rows] == ["gmdn"] * len(EXPECTED)
    extractor = Extractor([Source(Vocabulary.open(folder / "gmdn.mantis"))])
    python = [
        (match.qualified_id, match.start, match.end, match.text, list(match.categories))
        for group in extractor.match(SENTENCE)
        for match in group
    ]
    assert [
        (r["qualified_id"], r["start"], r["end"], r["text"], r["categories"]) for r in rows
    ] == python
    assert [r["qualified_id"] for r in rows] == [line.split()[0] for line in EXPECTED]


def test_rows_collapse_into_one_concept_per_code(tmp_path: Path) -> None:
    # Task X10 Part A step 1, and M9a notes ("several rows feeding one concept", "empty values
    # skipped"): 16 fixture rows with 8 codes become 8 concepts; the two codes that share a name
    # make 7 distinct terms. An empty implantable column adds no category.
    cli = require_cli()
    folder = copy_example(tmp_path)
    build = ["build", "--mapping", "gmdn.toml", "--output", "gmdn.mantis"]
    info = json.loads(run(folder, [str(cli), *build, "--source-name", "gmdn", "--lowercase"]))
    assert (info["concept_count"], info["term_count"]) == (8, 7)
    assert (info["source_name"], info["lowercase"]) == ("gmdn", True)

    # Spans that run through commas, in a window wide enough for "Tarnel suction wand,
    # single-use" (7 tokens with the comma and the hyphen), reach every name, so every code is
    # seen.
    names = (
        "Velmora drainage sleeve; Quillon feeding loop; Brask valve cuff, implantable; "
        "Tarnel suction wand, single-use; Orrin pressure collar; Halvex breathing hood; "
        "Pellam spirometer coil"
    )
    vocabulary = Vocabulary.open(folder / "gmdn.mantis")
    extractor = Extractor([Source(vocabulary, window=8)], stop_at_invalid_middle=False)
    found = {m.concept_id: m.categories for g in extractor.match(names) for m in g}
    assert found == {
        "9000001": ("status:Active",),
        "9000002": ("implantable:true", "status:Active"),
        "9000003": ("implantable:true", "status:Obsolete"),
        "9000004": ("status:Active",),
        "9000005": ("status:Active",),
        "9000006": ("status:Obsolete",),
        "9000007": ("status:Active",),
        "9000008": ("implantable:true", "status:Active"),
    }


def test_fixture_has_the_real_files_format() -> None:
    # Task X10 Part A step 2: the real header, 6 fields on every row, and a literal " in a
    # definition, which only reads correctly with quoting off.
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    (sample,) = [b for b in readme_blocks("text") if b.startswith("PrimaryDI|")]
    assert lines[0] == sample.splitlines()[0]
    assert all(len(line.split("|")) == COLUMNS for line in lines)
    assert any('"' in line for line in lines[1:])
    assert b"\r\n" not in FIXTURE.read_bytes()


def test_readme_commands_and_outputs(tmp_path: Path) -> None:
    # Task X10 Part A step 3: the README's console blocks run in the example's folder. Its
    # output comes from the real gmdnTerms.txt, so only its shape is checked.
    cli = require_cli()
    readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
    assert f"the sentence `{README_SENTENCE}`" in readme
    folder = copy_example(tmp_path, README_SENTENCE)
    commands = [
        line.split()
        for block in readme_blocks("console")
        for line in block.splitlines()
        if line.strip()
    ]
    assert [c[:2] for c in commands] == [
        ["mantis-extractor", "build"],
        ["mantis-extractor", "match"],
        ["mantis-extractor", "match"],
        ["python", "example.py"],
    ]
    for command in commands:
        program = str(cli) if command[0] == "mantis-extractor" else sys.executable
        run(folder, [program, *command[1:]])
    assert (folder / "gmdn.mantis").exists()

    (index_output,) = readme_blocks("json")
    rows = jsonl(index_output)
    assert rows
    for row in rows:
        assert re.fullmatch(r"\d+", row["concept_id"]), row
        assert row["file"] == "discharge.txt"
        assert README_SENTENCE[row["start"] : row["end"]] == row["text"]
    printed = [b for b in readme_blocks("text") if not b.startswith("PrimaryDI|")]
    (text,) = printed
    for line in text.splitlines():
        assert re.match(r"gmdn:\d+ ", line), line
    assert [line.split()[0] for line in text.splitlines()] == [
        f"gmdn:{row['concept_id']}" for row in rows
    ]


def test_readme_quotes_every_file_in_full() -> None:
    # Task X10 "done when": the walkthrough can't drift from the files the tests run.
    blocks = [code for _, code in FENCE.findall((EXAMPLE / "README.md").read_text("utf-8"))]
    for name in FILES:
        text = (EXAMPLE / name).read_text(encoding="utf-8")
        assert text in blocks, name
