"""The UMLS sample worked example in docs/examples/umls-sample (task M12 part A).

Its scripts run unchanged on synthetic files laid out like NLM's training sample: a header
line, CRLF line ends, a non-English row that isn't UTF-8 and a last row with no line end. The
concept IDs and terms are made up. The README quotes every script in full.

The README's console blocks run in the example's folder on NLM's own rows, as the package
bundles them (part B), with the header lines and CRLF line ends put back, and their output must
equal the README's output blocks.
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

from mantis_extractor import INDEX_FORMAT_VERSION, samples

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "docs/examples/umls-sample"
FILES = ("prepare_sample.py", "example.py", "spacy_example.py")
FENCE = re.compile(r"^```(\w+)\n(.*?)^```$", re.MULTILINE | re.DOTALL)

CONSO_HEADER = (
    b"CUI | LAT | TS | LUI | STT | SUI | ISPREF | AUI | SAUI | SCUI | SDUI | SAB | TTY | CODE "
    b"| STR | SRL | SUPPRESS \r\n"
)
STY_HEADER = b"CUI | TUI | STN | STY | ATUI | CVF \r\n"


def conso_row(cui: str, language: str, number: int, term: bytes) -> bytes:
    """One synthetic MRCONSO row in the sample's 18 columns, with no line end."""
    return (
        (
            f"{cui}|{language}|X|L900000{number}|X|S900000{number}|X|A900000{number}||M9000001"
            f"|D9000001|SYNTH|PT|D9000001|"
        ).encode()
        + term
        + b"|0|N||"
    )


ENGLISH_ROWS = [
    conso_row("C9000001", "ENG", 1, b"Amber Spindle"),
    conso_row("C9000002", "ENG", 3, b"cinder whorl"),
    conso_row("C9000002", "ENG", 5, b"whorl of cinder"),
]
# Latin-1, as in the sample: "für" and "café" aren't valid UTF-8 here.
MRCONSO = (
    CONSO_HEADER
    + ENGLISH_ROWS[0]
    + b"\r\n"
    + conso_row("C9000001", "GER", 2, b"Bernsteinspindel f\xfcr")
    + b"\r\n"
    + ENGLISH_ROWS[1]
    + b"\r\n"
    + conso_row("C9000003", "FRE", 4, b"fuseau caf\xe9")
    + b"\r\n"
    + ENGLISH_ROWS[2]
)
STY_ROWS = [
    b"C9000001|T901|A9.9.1|Synthetic Type One|AT9000001|256|",
    b"C9000002|T902|A9.9.2|Synthetic Type Two|AT9000002|256|",
    b"C9000003|T901|A9.9.1|Synthetic Type One|AT9000003|256|",  # only a French name
    b"C9000004|T902|A9.9.2|Synthetic Type Two|AT9000004|256|",  # not in MRCONSO
]
MRSTY = STY_HEADER + b"".join(
    row + b"\r\n" for row in [STY_ROWS[0], STY_ROWS[2], STY_ROWS[1], STY_ROWS[3]]
)

SENTENCE = "The amber spindle sat beside a cinder whorl."
# Reference §7: best_match keeps one span per group, and groups come ranked by similarity;
# both are exact matches here, so the longer span comes first.
EXPECTED = [
    "C9000001 amber spindle 1.0 T901",
    "C9000002 cinder whorl 1.0 T902",
]


def copy_example(folder: Path, sentence: str = SENTENCE) -> None:
    """The example's scripts, the synthetic downloads in nlm/, and texts/lung.txt."""
    for name in FILES:
        shutil.copyfile(EXAMPLE / name, folder / name)
    (folder / "nlm").mkdir()
    (folder / "nlm/MRCONSO.RRF").write_bytes(MRCONSO)
    (folder / "nlm/MRSTY.RRF").write_bytes(MRSTY)
    (folder / "texts").mkdir()
    (folder / "texts/lung.txt").write_text(sentence, encoding="utf-8")


def run(
    folder: Path, command: list[str], *, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=folder,
        capture_output=True,
        check=check,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def prepare(folder: Path) -> str:
    command = [sys.executable, "prepare_sample.py", "nlm/MRCONSO.RRF", "nlm/MRSTY.RRF", "sample"]
    return run(folder, command).stdout


def readme_blocks(kind: str) -> list[str]:
    readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
    return [code for found, code in FENCE.findall(readme) if found == kind]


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


def test_prepare_sample_writes_english_utf8_rows_without_headers(tmp_path: Path) -> None:
    # Task M12 part A step 1: headers dropped, only English MRCONSO rows, MRSTY only for the
    # concepts that remain, UTF-8 with LF line ends, rows otherwise unchanged and in order.
    copy_example(tmp_path)
    out = prepare(tmp_path)
    assert out.splitlines() == ["MRCONSO.RRF: 3 English rows for 2 concepts", "MRSTY.RRF: 2 rows"]
    sample = tmp_path / "sample"
    assert (sample / "MRCONSO.RRF").read_bytes() == b"".join(r + b"\n" for r in ENGLISH_ROWS)
    assert (sample / "MRSTY.RRF").read_bytes() == STY_ROWS[0] + b"\n" + STY_ROWS[1] + b"\n"


def test_example_scripts_print_the_expected_matches(tmp_path: Path) -> None:
    # Task M12 part A step 2: example.py builds the index with build_index, opens it and
    # matches; spacy_example.py matches with that index in a pipeline.
    copy_example(tmp_path)
    prepare(tmp_path)
    assert run(tmp_path, [sys.executable, "example.py", SENTENCE]).stdout.splitlines() == EXPECTED
    assert (tmp_path / "umls_sample.mantis").exists()
    spacy_out = run(tmp_path, [sys.executable, "spacy_example.py", SENTENCE]).stdout
    # ents mode lists entities in text order.
    assert spacy_out.splitlines() == EXPECTED


@pytest.mark.parametrize(
    ("conso", "sty", "message"),
    [
        # The files given the wrong way round: MRSTY's header isn't MRCONSO's.
        (MRSTY, MRCONSO, "nlm/MRCONSO.RRF: line 1 isn't the header line"),
        # A real RRF file, or one already cleaned, has no header line.
        (b"".join(r + b"\n" for r in ENGLISH_ROWS), MRSTY, "nlm/MRCONSO.RRF: line 1 isn't"),
        (
            CONSO_HEADER + ENGLISH_ROWS[0] + b"\r\nC9000002|ENG|secret term|0|N||\r\n",
            MRSTY,
            "nlm/MRCONSO.RRF: line 3 has 7 fields, expected 19",
        ),
        (
            CONSO_HEADER + conso_row("C9000001", "ENG", 1, b"secret caf\xe9") + b"\r\n",
            MRSTY,
            "nlm/MRCONSO.RRF: line 2 isn't UTF-8",
        ),
        (MRCONSO, STY_HEADER + b"C9000001|T901|secret|\r\n", "nlm/MRSTY.RRF: line 2 has 4 fields"),
        (CONSO_HEADER + conso_row("C9000001", "GER", 1, b"x"), MRSTY, "no English rows"),
    ],
    ids=["swapped", "no-header", "field-count", "not-utf8", "mrsty-field-count", "no-english"],
)
def test_prepare_sample_rejects_files_it_does_not_know(
    tmp_path: Path, conso: bytes, sty: bytes, message: str
) -> None:
    # Task M12 part A step 1 and R12.2: a clear message that names the file and line, never
    # the row's text, and no output.
    copy_example(tmp_path)
    (tmp_path / "nlm/MRCONSO.RRF").write_bytes(conso)
    (tmp_path / "nlm/MRSTY.RRF").write_bytes(sty)
    command = [sys.executable, "prepare_sample.py", "nlm/MRCONSO.RRF", "nlm/MRSTY.RRF", "sample"]
    result = run(tmp_path, command, check=False)
    assert result.returncode == 1
    error = result.stderr.replace("\\", "/")
    assert error.startswith("prepare_sample.py: ")
    assert message in error
    assert "secret" not in error
    assert not (tmp_path / "sample").exists()


def nlm_downloads(folder: Path) -> None:
    """NLM's two files in nlm/, rebuilt from the bundled copies: the bundled rows with the
    header lines put back and CRLF line ends, the last MRCONSO row with none. NLM's files also
    hold non-English rows and other concepts' semantic types, which prepare_sample.py drops."""
    mrconso, mrsty = samples.umls_rrf()
    rows = mrconso.read_bytes().splitlines()
    (folder / "nlm/MRCONSO.RRF").write_bytes(CONSO_HEADER + b"\r\n".join(rows))
    rows = mrsty.read_bytes().splitlines()
    (folder / "nlm/MRSTY.RRF").write_bytes(STY_HEADER + b"".join(r + b"\r\n" for r in rows))


def test_readme_commands_print_what_the_readme_shows(tmp_path: Path) -> None:
    # Task M12 part A step 3: the README's console blocks run in order in the example's folder,
    # on NLM's rows as the package bundles them (part B), and print the README's output blocks.
    # Two header fields are left out: data_file names each build's data file, and
    # library_version is the library that ran the command, not the one that wrote the README.
    cli = cli_binary()
    if cli is None:
        pytest.skip("build the CLI first (cargo test or cargo build), or set MANTIS_EXTRACTOR_CLI")
    readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
    sentence = "Decreased dipalmitoyllecithin content found in lung specimens"
    assert f"with the sentence `{sentence}`" in readme
    for name in ("example.py", "spacy_example.py"):
        assert f'default = "{sentence}"' in (EXAMPLE / name).read_text(encoding="utf-8")

    copy_example(tmp_path, sentence)
    nlm_downloads(tmp_path)
    commands: list[list[str]] = []
    for block in readme_blocks("console"):
        for line in block.splitlines():
            program, *args = re.findall(r'"[^"]*"|\S+', line)
            commands.append([program, *(arg.strip('"') for arg in args)])
    assert [c[:2] for c in commands] == [
        ["python", "prepare_sample.py"],
        ["mantis-extractor", "build"],
        ["mantis-extractor", "info"],
        ["mantis-extractor", "match"],
        ["python", "example.py"],
        ["python", "example.py"],
        ["python", "spacy_example.py"],
    ]
    outputs = [
        run(tmp_path, [str(cli) if c[0] == "mantis-extractor" else sys.executable, *c[1:]]).stdout
        for c in commands
    ]

    prepared, from_python, from_spacy = readme_blocks("text")
    assert outputs[0] == prepared
    # prepare_sample.py gives back exactly the bundled files.
    for written, bundled in zip(("MRCONSO.RRF", "MRSTY.RRF"), samples.umls_rrf(), strict=True):
        assert (tmp_path / "sample" / written).read_bytes() == bundled.read_bytes(), written

    header_text, match_text = readme_blocks("json")

    def stable(header: str) -> dict[str, Any]:
        fields: dict[str, Any] = json.loads(header)
        del fields["data_file"], fields["library_version"]
        return fields

    assert stable(outputs[1]) == stable(outputs[2]) == stable(header_text)
    assert json.loads(header_text)["format_version"] == INDEX_FORMAT_VERSION
    assert outputs[3] == match_text
    assert outputs[4] + outputs[5] == from_python
    assert outputs[6] == from_spacy


def test_readme_quotes_every_script_in_full() -> None:
    # Task M12 part A tests: the walkthrough can't drift from the scripts the tests run.
    blocks = readme_blocks("python")
    for name in FILES:
        text = (EXAMPLE / name).read_text(encoding="utf-8")
        assert text in blocks, name
