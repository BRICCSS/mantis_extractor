"""Tests for examples.py (task X8, step 5), offline, on synthetic data only.

The GeoNames fixture crates/core/tests/fixtures/synthetic/geonames.txt (made-up names, IDs
9000001-9000014) stands in for cities500.txt; tests pass its hash to the functions they call.
"""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import examples
from examples import Change

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "crates/core/tests/fixtures/synthetic/geonames.txt"
FIXTURE_SHA256 = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()


def cli_binary() -> Path | None:
    """The CLI that `cargo test` or `cargo build` built, or MANTIS_EXTRACTOR_CLI if set."""
    if override := os.environ.get("MANTIS_EXTRACTOR_CLI"):
        return Path(override)
    name = "mantis-extractor.exe" if sys.platform == "win32" else "mantis-extractor"
    target = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target"))
    for profile in ("release", "debug"):
        if (target / profile / name).is_file():
            return target / profile / name
    return None


def run_record(name: str, example: str, interface: str, output: list[str]) -> dict[str, Any]:
    return {
        "record": "run",
        "run": name,
        "example": example,
        "interface": interface,
        "command": ["python", "example.py"],
        "change": None,
        "output": output,
    }


def cli_line(source: str, qualified_id: str, text: str, categories: list[str]) -> str:
    return json.dumps(
        {"source": source, "qualified_id": qualified_id, "text": text, "categories": categories}
    )


# Step 1 and step 5: the hash check.


def test_check_data_accepts_the_file_with_the_given_hash(tmp_path: Path) -> None:
    data = tmp_path / "cities500.txt"
    shutil.copyfile(FIXTURE, data)
    examples.check_data(data, FIXTURE_SHA256)


def test_check_data_refuses_a_wrong_or_missing_file(tmp_path: Path) -> None:
    data = tmp_path / "cities500.txt"
    shutil.copyfile(FIXTURE, data)
    with pytest.raises(SystemExit, match="SHA-256"):
        examples.check_data(data)  # the fixture isn't the pinned download
    with pytest.raises(SystemExit, match="missing"):
        examples.check_data(tmp_path / "absent.txt", FIXTURE_SHA256)


# Settled: the second settings use copies with one line changed.


def test_changed_text_replaces_one_line_or_adds_one_at_the_top() -> None:
    text = "[[source]]\nthreshold = 1.0\n"
    replaced = examples.changed_text(
        text, Change("extractor.toml", "threshold = 1.0", "threshold = 0.9")
    )
    assert replaced == "[[source]]\nthreshold = 0.9\n"
    added = examples.changed_text(text, Change("extractor.toml", None, 'cross_source = "x"'))
    assert added == 'cross_source = "x"\n' + text
    assert examples.diff_text("extractor.toml", text, replaced).splitlines()[-2:] == [
        "-threshold = 1.0",
        "+threshold = 0.9",
    ]


def test_changed_text_fails_unless_the_line_occurs_once() -> None:
    with pytest.raises(ValueError, match="0 times"):
        examples.changed_text("threshold = 0.8\n", Change("f", "threshold = 1.0", "x"))
    with pytest.raises(ValueError, match="2 times"):
        examples.changed_text("a = 1.0\nb = 1.0\n", Change("f", "1.0", "0.9"))


def test_every_committed_example_file_has_its_line_to_change() -> None:
    # Each run's change applies to the committed file and changes exactly one line.
    for run in examples.RUNS:
        if run.change is None:
            continue
        text = (examples.EXAMPLES / run.example / run.change.file).read_text(encoding="utf-8")
        diff = examples.diff_text(run.change.file, text, examples.changed_text(text, run.change))
        body = [line for line in diff.splitlines()[2:] if not line.startswith("@@")]
        assert len([line for line in body if line.startswith("+")]) == 1, run.name
        assert len([line for line in body if line.startswith("-")]) <= 1, run.name


# Step 3: the two interfaces agree.


def test_check_interfaces_finds_pairs_that_disagree() -> None:
    geonames = cli_line("geonames", "geonames:9000005", "Port Cinderwick", ["GB", "P", "code:PPL"])
    local = cli_line("local", "local:C9000003", "River Lights", ["event"])
    runs = [
        run_record("geonames-1.0-cli", "geonames", "cli", [geonames]),
        run_record(
            "geonames-1.0-python",
            "geonames",
            "example.py",
            ["geonames:9000005 Port Cinderwick GB, P, code:PPL"],
        ),
        run_record("geonames-0.9-cli", "geonames", "cli", []),
        run_record("geonames-0.9-python", "geonames", "example.py", []),
        run_record("several-sources-default-cli", "several-sources", "cli", [local]),
        run_record(
            "several-sources-default-python",
            "several-sources",
            "example.py",
            ["local local:C9000003 River Lights event"],
        ),
        run_record("several-sources-source-order-cli", "several-sources", "cli", [local]),
        run_record(
            "several-sources-source-order-python",
            "several-sources",
            "example.py",
            ["local local:C9000003 River Lights other"],
        ),
    ]
    assert examples.check_interfaces(runs) == [
        "several-sources-source-order-python differs from several-sources-source-order-cli"
    ]


# Step 4: the writers, and the comparison of step 5.


def sample(examples_dir: Path = examples.EXAMPLES) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    info = examples.run_info("geonames", {"date": "2026-12-26"}, examples_dir)
    runs = [
        run_record(
            "geonames-1.0-python",
            "geonames",
            "example.py",
            ["geonames:9000001 Zélbrook FR, P, code:PPLC"],
        ),
        run_record("geonames-1.0-cli", "geonames", "cli", ['{"text":"Zélbrook"}']),
    ]
    runs[1]["command"] = list(examples.CLI_COMMAND)
    runs[1]["change"] = "--- a/extractor.toml\n+++ b/extractor.toml\n@@ -8 +8 @@\n-a\n+b"
    return info, runs


def full_info(info: dict[str, Any]) -> dict[str, Any]:
    """The provenance fields to_markdown needs, with made-up values."""
    return {
        **info,
        "commit": "0" * 40,
        "uncommitted_changes": {"crates/": False},
        "library_files_changed_since_v0.1.0": [],
        "cli": {"path": "cli", "version": "v", "sha256": "1" * 64, "build": "b"},
        "extension": {"path": "ext", "version": "v", "sha256": "2" * 64, "build": "b"},
        "python": "3.11",
        "machine": {"cpu": "cpu", "ram_gib": 1.0, "os": "os"},
        "written_by": examples.WRITE_COMMAND,
        "tool_sha256": "3" * 64,
    }


def test_jsonl_round_trip() -> None:
    info, runs = sample()
    text = examples.to_jsonl(info, runs)
    assert text.splitlines()[0].startswith('{"record": "run_info"')
    assert examples.read_jsonl(text) == (info, runs)
    with pytest.raises(ValueError, match="run_info"):
        examples.read_jsonl(examples.to_jsonl(runs[0], runs[1:]))


def test_markdown_has_every_output_change_and_the_attribution() -> None:
    info, runs = sample()
    markdown = examples.to_markdown(full_info(info), runs)
    assert "```text\ngeonames:9000001 Zélbrook FR, P, code:PPLC\n```" in markdown
    assert '```json\n{"text":"Zélbrook"}\n```' in markdown
    assert "```diff\n--- a/extractor.toml" in markdown
    assert examples.GEONAMES_SENTENCES in markdown
    assert markdown.rstrip().endswith(examples.ATTRIBUTION)


def test_compare_finds_no_difference_in_equal_records() -> None:
    saved = sample()
    fresh = (examples.run_info("geonames", {}), sample()[1])  # provenance differs: ignored
    assert examples.compare(saved, fresh) == []


def test_compare_finds_a_changed_line() -> None:
    saved = sample()
    info, runs = sample()
    runs[0]["output"] = ["geonames:9000002 Zélbrook CA, P, code:PPL"]
    (diff,) = examples.compare(saved, (info, runs))
    assert "saved/geonames-1.0-python" in diff
    assert "+geonames:9000002 Zélbrook CA, P, code:PPL" in diff


def test_compare_finds_a_changed_example_file(tmp_path: Path) -> None:
    shutil.copytree(examples.EXAMPLES / "geonames", tmp_path / "geonames")
    config = tmp_path / "geonames/extractor.toml"
    config.write_text(config.read_text(encoding="utf-8").replace("1.0", "0.8"), encoding="utf-8")
    saved, fresh = sample(), sample(tmp_path)
    assert examples.changed_files(saved[0], fresh[0]) == ["geonames/extractor.toml"]
    (diff,) = examples.compare(saved, fresh)
    assert "saved/inputs" in diff


# Step 3 on the fixture: all eight runs, through the real CLI and example.py.


def test_all_runs_on_the_fixture_agree_across_interfaces(tmp_path: Path) -> None:
    cli = cli_binary()
    if cli is None:
        pytest.skip("build the CLI first (cargo test or cargo build), or set MANTIS_EXTRACTOR_CLI")
    data = tmp_path / "cities500.txt"
    shutil.copyfile(FIXTURE, data)
    examples.check_data(data, FIXTURE_SHA256)
    runs = examples.run_all(data, cli, Path(sys.executable), work=tmp_path / "work")
    assert [run["run"] for run in runs] == [run.name for run in examples.RUNS]
    assert examples.check_interfaces(runs) == []
    by_name = {run["run"]: run for run in runs}
    # The local list's matches don't depend on GeoNames; source_order drops the fixture places
    # inside the local terms (several-sources README, section 7).
    assert by_name["several-sources-default-python"]["output"][:2] == [
        "local local:C9000003 Lyon River Lights Festival event",
        "local local:C9000007 Copper Lane Training Center facility",
    ]
    assert by_name["geonames-0.9-cli"]["change"].endswith("+threshold = 0.9")
