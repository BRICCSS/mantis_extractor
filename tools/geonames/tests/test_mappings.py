"""The benchmark mappings must equal the worked example's mapping apart from `path` and `keep_if`.

Expected values come from step 1 of docs/tasks/M9-geonames.md.
"""

import tomllib
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
MAPPINGS = HERE.parent / "mappings"
EXAMPLE = HERE.parents[2] / "docs" / "examples" / "geonames" / "geonames.toml"

# Step 1: the data file each mapping reads, and whether it keeps the example's keep_if.
EXPECTED = {
    "cities15000": ("../data/cities15000.txt", False),
    "cities500": ("../data/cities500.txt", False),
    "allCountries": ("../data/allCountries.txt", False),
    "allCountries-PA": ("../data/allCountries.txt", True),
}


def _load(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text("utf-8"))


def _without(table: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {k: v for k, v in table.items() if k not in keys}


def test_exactly_the_four_benchmark_mappings() -> None:
    # Step 1 and Measurements: four vocabularies.
    assert sorted(p.stem for p in MAPPINGS.glob("*.toml")) == sorted(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_mapping_equals_the_example_apart_from_path_and_keep_if(name: str) -> None:
    # Step 1: a copy of the example's geonames.toml with only `path` and, where stated,
    # `keep_if` changed.
    example = _load(EXAMPLE)
    mapping = _load(MAPPINGS / f"{name}.toml")
    assert set(mapping) == set(example) == {"file"}
    assert len(mapping["file"]) == len(example["file"]) == 1
    ours, theirs = mapping["file"][0], example["file"][0]
    assert _without(ours, "path", "keep_if") == _without(theirs, "path", "keep_if")
    path, keeps_filter = EXPECTED[name]
    assert ours["path"] == path
    if keeps_filter:
        assert ours["keep_if"] == theirs["keep_if"]
    else:
        assert "keep_if" not in ours


def test_example_still_has_the_filter_the_pa_mapping_copies() -> None:
    # Step 1: allCountries-PA keeps classes P and A, as the example does.
    assert _load(EXAMPLE)["file"][0]["keep_if"] == [{"column": 6, "in": ["P", "A"]}]
