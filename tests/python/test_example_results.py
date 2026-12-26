"""The recorded output of the GeoNames worked examples (task X8, step 6).

tools/geonames/results/examples/ holds what both examples print on the pinned cities500.txt,
written and checked against a rerun by tools/geonames/examples.py on the maintainer's machine.
CI has no GeoNames data, so these tests check, offline, that the READMEs, the Markdown and JSON
lines files and the committed example files agree with each other.
"""

import difflib
import hashlib
import json
import re
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "docs/examples"
RESULTS = ROOT / "tools/geonames/results/examples"
FENCE = re.compile(r"^```(\w+)\n(.*?)^```$", re.MULTILINE | re.DOTALL)
SHA256 = "36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16"
ATTRIBUTION = "Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0."
NAMES = ("geonames", "several-sources")


def records(example: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    lines = (RESULTS / f"{example}.jsonl").read_text(encoding="utf-8").splitlines()
    parsed = [cast(dict[str, Any], json.loads(line)) for line in lines]
    info, runs = parsed[0], parsed[1:]
    assert info["record"] == "run_info"
    return info, {cast(str, run["run"]): run for run in runs}


def blocks(text: str, kind: str | None = None) -> list[str]:
    return [body for found, body in FENCE.findall(text) if kind is None or found == kind]


def run_sections(example: str) -> dict[str, list[tuple[str, str]]]:
    """Each run's fenced blocks in the Markdown file, by run name."""
    markdown = (RESULTS / f"{example}.md").read_text(encoding="utf-8")
    sections = markdown.split("\n## Runs\n", 1)[1].split("\n### `")[1:]
    return {
        section.split("`", 1)[0]: cast(list[tuple[str, str]], FENCE.findall(section))
        for section in sections
    }


def shell(command: list[str]) -> str:
    return " ".join(f'"{part}"' if " " in part else part for part in command)


def as_printed(example: str, cli_lines: list[str]) -> list[str]:
    """CLI JSON lines in the format example.py prints (task X8, step 3)."""
    printed: list[str] = []
    for line in cli_lines:
        row = cast(dict[str, Any], json.loads(line))
        categories = ", ".join(cast(list[str], row["categories"]))
        text = f"{row['qualified_id']} {row['text']} {categories}"
        printed.append(text if example == "geonames" else f"{row['source']} {text}")
    return printed


def test_several_sources_readme_equals_the_saved_output() -> None:
    # Step 6.1: the README's two json blocks are the default and source_order CLI runs, and its
    # text block is the default example.py run, line for line.
    readme = (EXAMPLES / "several-sources/README.md").read_text(encoding="utf-8")
    _, runs = records("several-sources")
    default, ordered = blocks(readme, "json")
    (printed,) = blocks(readme, "text")
    assert default.splitlines() == runs["several-sources-default-cli"]["output"]
    assert ordered.splitlines() == runs["several-sources-source-order-cli"]["output"]
    assert printed.splitlines() == runs["several-sources-default-python"]["output"]


def test_geonames_readme_shows_no_output_block() -> None:
    # Step 6.2, question 1 (answered: no output block): the README points to the saved file
    # (test 6.6) and its inputs are checked by test 6.4.
    readme = (EXAMPLES / "geonames/README.md").read_text(encoding="utf-8")
    assert blocks(readme, "json") == []
    assert blocks(readme, "text") == []


def test_each_markdown_file_equals_its_jsonl_file() -> None:
    # Step 6.3: every run's command, change and output block in the Markdown equals the JSON
    # lines record, and the sentences and the attribution agree.
    for example in NAMES:
        info, runs = records(example)
        sections = run_sections(example)
        assert list(sections) == list(runs), example
        for name, found in sections.items():
            run = runs[name]
            kinds = [kind for kind, _ in found]
            expected_kinds = ["console", *(["diff"] if run["change"] else [])]
            expected_kinds.append("json" if run["interface"] == "cli" else "text")
            assert kinds == expected_kinds, name
            assert found[0][1].rstrip("\n") == shell(run["command"]), name
            if run["change"]:
                assert found[1][1].rstrip("\n") == run["change"], name
            assert found[-1][1].splitlines() == run["output"], name
        markdown = (RESULTS / f"{example}.md").read_text(encoding="utf-8")
        assert info["inputs"]["sentences"] + "\n" in blocks(markdown, "text")
        assert info["attribution"] == ATTRIBUTION
        assert markdown.rstrip().endswith(ATTRIBUTION)


def apply_diff(text: str, diff: str) -> str:
    """Apply a one-line change recorded as a unified diff with no context."""
    body = [line for line in diff.splitlines()[2:] if not line.startswith("@@")]
    removed = [line[1:] for line in body if line.startswith("-")]
    (added,) = [line[1:] for line in body if line.startswith("+")]
    lines = text.splitlines(keepends=True)
    if not removed:
        return added + "\n" + text
    (old,) = removed
    (index,) = [i for i, line in enumerate(lines) if line.rstrip("\n") == old]
    lines[index] = added + "\n"
    return "".join(lines)


def test_saved_inputs_equal_the_example_files() -> None:
    # Step 6.4: the quoted files and the hashes equal the committed example files, the
    # several-sources sentence is example.py's default, and each recorded change applied to the
    # committed file changes exactly one line.
    for example in NAMES:
        info, runs = records(example)
        for name, entry in cast(dict[str, dict[str, str]], info["inputs"]["files"]).items():
            # Hashed as text with LF line endings, so a CRLF checkout gives the same hash.
            text = (EXAMPLES / name).read_text(encoding="utf-8")
            assert hashlib.sha256(text.encode("utf-8")).hexdigest() == entry["sha256"], name
            if "text" in entry:
                assert text == entry["text"], name
        for run in runs.values():
            if run["command"][:2] == ["python", "example.py"] and run["command"][2:]:
                assert run["command"][2:] == [info["inputs"]["sentences"]]
            if not run["change"]:
                continue
            file = cast(str, run["change"]).splitlines()[0].removeprefix("--- a/")
            committed = (EXAMPLES / example / file).read_text(encoding="utf-8")
            changed = apply_diff(committed, run["change"])
            differing = [
                line
                for line in difflib.ndiff(committed.splitlines(), changed.splitlines())
                if line[:1] in "+-"
            ]
            assert len([line for line in differing if line.startswith("+")]) == 1, run["run"]
            assert len([line for line in differing if line.startswith("-")]) <= 1, run["run"]
    script = (EXAMPLES / "several-sources/example.py").read_text(encoding="utf-8")
    sentence = records("several-sources")[0]["inputs"]["sentences"]
    assert f'default = "{sentence}"' in script


def test_the_two_interfaces_agree_in_the_saved_files() -> None:
    # Step 6.5: each example.py run prints its CLI run's matches, in the same order.
    for example in NAMES:
        _, runs = records(example)
        for name, run in runs.items():
            if run["interface"] != "example.py":
                continue
            cli = runs[name.replace("-python", "-cli")]
            assert run["output"] == as_printed(example, cli["output"]), name


def test_both_readmes_point_to_the_result_files_and_name_the_download() -> None:
    # Step 6.6: each README links its result file and names the download date and hash.
    for example in NAMES:
        readme = (EXAMPLES / example / "README.md").read_text(encoding="utf-8")
        assert f"../../../tools/geonames/results/examples/{example}.md" in readme, example
        assert "2026-12-22" in readme, example
        assert SHA256[:12] in readme, example
        assert (RESULTS / f"{example}.md").is_file()
        assert records(example)[0]["data"]["sha256"] == SHA256
