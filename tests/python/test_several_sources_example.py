"""The several-sources worked example in docs/examples/several-sources (task X7, R9.8).

Its files run unchanged on the synthetic GeoNames fixture, copied in as cities500.txt beside
the GeoNames example's mapping, and on the committed local list. The README quotes every file
in full. Its output for real GeoNames can't be checked offline: only its local-list lines are
compared, and its GeoNames lines are checked for the shape geonames:<digits>.

The README has one python block, example.py itself, which runs here as a script; its console
blocks (build --mapping, match --config, python example.py) run in the example's folder.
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
EXAMPLES = ROOT / "docs/examples"
EXAMPLE = EXAMPLES / "several-sources"
FIXTURE = ROOT / "crates/core/tests/fixtures/synthetic/geonames.txt"
FILES = ("local_terms.csv", "local_terms.toml", "extractor.toml", "example.py")
FENCE = re.compile(r"^```(\w+)\n(.*?)^```$", re.MULTILINE | re.DOTALL)

# example.py's default sentence, which the README's outputs come from.
README_SENTENCE = (
    "The Lyon River Lights Festival opens tonight at the Copper Lane Training Center in Lyon."
)
# A sentence with fixture places and local terms. "Amber Haven" is a fixture place inside the
# local term "Amber Haven Book Fair"; "Center" is the local list's "Centre" misspelled.
SENTENCE = (
    "The Amber Haven Book Fair opens tonight at the Copper Lane Training Center in Port Cinderwick."
)

# M5 notes, "Output order": with best_match and no cross-source mode, each source's groups in
# Matcher's order, concatenated in the order the sources are declared (local list first).
# M5 notes, Python: `source` names the source, and `qualified_id` is source:concept_id.
EXPECTED = [
    "local local:C9000004 Amber Haven Book Fair event",
    "local local:C9000007 Copper Lane Training Center facility",
    "geonames geonames:9000005 Port Cinderwick GB, P, code:PPL",
    "geonames geonames:9000003 Amber Haven P, US, code:PPLA",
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


def copy_example(root: Path, sentence: str = SENTENCE) -> Path:
    """The two example folders side by side, as in the repository, with the fixture as
    cities500.txt and one document holding the sentence. Returns the several-sources folder."""
    geonames = root / "geonames"
    folder = root / "several-sources"
    geonames.mkdir()
    folder.mkdir()
    shutil.copyfile(EXAMPLES / "geonames/geonames.toml", geonames / "geonames.toml")
    shutil.copyfile(FIXTURE, geonames / "cities500.txt")
    for name in FILES:
        shutil.copyfile(EXAMPLE / name, folder / name)
    (folder / "texts").mkdir()
    (folder / "texts/events.txt").write_text(sentence, encoding="utf-8")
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


def check_readme_output(readme_lines: list[str], fixture_lines: list[str], *, local: str) -> None:
    """The README's local-list lines equal the fixture run's, and its other lines come from
    GeoNames, whose real output can't be checked offline."""
    assert [line for line in readme_lines if local in line] == [
        line for line in fixture_lines if local in line
    ]
    others = [line for line in readme_lines if local not in line]
    assert others
    for line in others:
        assert re.search(r"\bgeonames:\d+\b", line), line


def test_example_py_prints_the_expected_matches(tmp_path: Path) -> None:
    # R9.8: example.py builds both indexes, opens them and matches one sentence with both.
    folder = copy_example(tmp_path)
    out = run(folder, [sys.executable, "example.py", SENTENCE])
    assert out.splitlines() == EXPECTED
    assert (folder / "local.mantis").exists()
    assert (folder / "geonames.mantis").exists()


def test_config_through_the_cli_equals_example_py(tmp_path: Path) -> None:
    # Task X7 part A step 2: match --config gives example.py's matches, with the same
    # qualified_id, offsets and text. Group numbers run across sources (M5 notes, CLI).
    cli = require_cli()
    folder = copy_example(tmp_path)
    printed = run(folder, [sys.executable, "example.py", SENTENCE]).splitlines()
    rows = jsonl(run(folder, [str(cli), "match", "--config", "extractor.toml", "--input", "texts"]))
    assert [
        f"{r['source']} {r['qualified_id']} {r['text']} {', '.join(r['categories'])}" for r in rows
    ] == printed
    local = Vocabulary.open(folder / "local.mantis")
    places = Vocabulary.open(folder / "geonames.mantis")
    extractor = Extractor([Source(local, threshold=0.8), Source(places, threshold=1.0)])
    python = [
        (match.qualified_id, match.start, match.end, match.text)
        for group in extractor.match(SENTENCE)
        for match in group
    ]
    assert [(r["qualified_id"], r["start"], r["end"], r["text"]) for r in rows] == python
    assert [r["group"] for r in rows] == [0, 1, 2, 3]


def test_source_order_keeps_the_local_term_and_drops_the_place_inside_it(tmp_path: Path) -> None:
    # M5 notes, cross-source modes: source_order ranks groups by source index, so the local
    # term, listed first, wins over the place name inside it; a place that overlaps nothing
    # stays.
    cli = require_cli()
    folder = copy_example(tmp_path)
    config = (folder / "extractor.toml").read_text(encoding="utf-8")
    (folder / "ordered.toml").write_text(
        'cross_source = "source_order"\n\n' + config, encoding="utf-8"
    )
    rows = jsonl(run(folder, [str(cli), "match", "--config", "ordered.toml", "--input", "texts"]))
    assert [r["qualified_id"] for r in rows] == [
        "local:C9000004",
        "local:C9000007",
        "geonames:9000005",
    ]


def test_readme_commands_and_outputs(tmp_path: Path) -> None:
    # Task X7 part A step 2: the README's console blocks run in the example's folder, and its
    # local-list output lines are what the fixture run prints for the same sentence.
    cli = require_cli()
    readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
    assert f"the sentence `{README_SENTENCE}`" in readme
    assert f'default = "{README_SENTENCE}"' in (EXAMPLE / "example.py").read_text("utf-8")
    folder = copy_example(tmp_path, README_SENTENCE)
    commands = [
        line.split()
        for block in readme_blocks("console")
        for line in block.splitlines()
        if line.strip()
    ]
    assert [c[:2] for c in commands] == [
        ["mantis-extractor", "match"],
        ["mantis-extractor", "build"],
        ["mantis-extractor", "build"],
        ["python", "example.py"],
    ]
    outputs: list[str] = []
    for command in commands:
        program = str(cli) if command[0] == "mantis-extractor" else sys.executable
        outputs.append(run(folder, [program, *command[1:]]))
    assert (folder / "local.mantis").exists()
    assert (folder / "geonames.mantis").exists()

    default, ordered = readme_blocks("json")
    check_readme_output(default.splitlines(), outputs[0].splitlines(), local='"source":"local"')
    (text,) = readme_blocks("text")
    check_readme_output(text.splitlines(), outputs[3].splitlines(), local="local:")

    (snippet,) = [b for b in readme_blocks("toml") if b.startswith("cross_source")]
    config = (folder / "extractor.toml").read_text(encoding="utf-8")
    (folder / "extractor.toml").write_text(snippet + "\n" + config, encoding="utf-8")
    again = run(folder, [str(cli), "match", "--config", "extractor.toml", "--input", "texts"])
    check_readme_output(ordered.splitlines(), again.splitlines(), local='"source":"local"')


def test_readme_quotes_every_file_in_full() -> None:
    # Task X7 "done when": the walkthrough can't drift from the files the tests run.
    blocks = [code for _, code in FENCE.findall((EXAMPLE / "README.md").read_text("utf-8"))]
    for name in FILES:
        text = (EXAMPLE / name).read_text(encoding="utf-8")
        assert text in blocks, name
