"""Mappings from Python: from_mapping, build_index_from_mapping and their errors (M9a step 14)."""

import shutil
from pathlib import Path

import pytest

from mantis_extractor import (
    ConceptMatch,
    Extractor,
    Matcher,
    Source,
    Vocabulary,
    build_index_from_mapping,
)

FIXTURE = Path(__file__).resolve().parents[2] / "crates/core/tests/fixtures/synthetic/geonames.txt"

# The mapping of the GeoNames worked example (M9a proposal section 8).
MAPPING = """\
[[file]]
path = "cities500.txt"
delimiter = "\\t"
header = false
quoting = false
columns = 19
id = 0
terms = [
  { column = 1, preferred = true },
  { column = 2 },
]
categories = [
  6,
  { column = 7, prefix = "code:" },
  8,
]
keep_if = [
  { column = 6, in = ["P", "A"] },
]
"""

TEXTS = [
    "The ferry left Port Cinderwick for Zélbrook at dawn.",
    "We drove from Amber Havn to Quorvale Springs, then to Zelbrok.",
    "ZÉLBROOK and DUNMARROW in capitals; Østvarde, Ostvarde and Dûnmarrow.",
    "Mirthon Lake lies in Kessrin, near Saint Orvel and Tallow Reef.",
    "",
]

SECRET = "quixotrel"


def write_mapping(folder: Path) -> Path:
    shutil.copyfile(FIXTURE, folder / "cities500.txt")
    mapping = folder / "geonames.toml"
    mapping.write_text(MAPPING, encoding="utf-8")
    return mapping


def dicts(groups: list[list[ConceptMatch]]) -> list[list[dict[str, object]]]:
    return [[entry.to_dict() for entry in group] for group in groups]


def match_all(matcher: Matcher) -> list[object]:
    return [
        dicts(matcher.match(text, threshold=threshold, best_match=best_match))
        for text in TEXTS
        for threshold in (0.7, 1.0)
        for best_match in (True, False)
    ]


def test_from_mapping_equals_a_built_index(tmp_path: Path) -> None:
    # Task, Tests "Python": from_mapping (both classes) against build_index_from_mapping plus open.
    mapping = write_mapping(tmp_path)
    for lowercase, normalize_unicode in ((False, False), (True, False), (True, True)):
        output = tmp_path / f"geo{lowercase}{normalize_unicode}.mantis"
        build_index_from_mapping(
            mapping,
            output,
            lowercase=lowercase,
            normalize_unicode=normalize_unicode,
            source_name="places",
        )
        in_memory = Matcher.from_mapping(
            str(mapping), lowercase=lowercase, normalize_unicode=normalize_unicode
        )
        expected = match_all(in_memory)
        assert expected == match_all(Matcher.open(output))
        assert any(expected)

        opened = Vocabulary.open(output)
        assert opened.source_name == "places"
        vocabulary = Vocabulary.from_mapping(
            mapping, lowercase=lowercase, normalize_unicode=normalize_unicode
        )
        assert vocabulary.source_name is None
        for text in TEXTS:
            from_memory = Extractor([Source(vocabulary, "places")]).match(text)
            from_index = Extractor([Source(opened)]).match(text)
            assert dicts(from_memory) == dicts(from_index)


def test_prefix_filter_option_changes_no_matches(tmp_path: Path) -> None:
    # M11: the same option as for RRF files.
    mapping = write_mapping(tmp_path)
    expected = match_all(Matcher.from_mapping(mapping))
    assert any(expected)
    for prefix_filter in (True, False):
        output = tmp_path / f"geo{prefix_filter}.mantis"
        build_index_from_mapping(mapping, output, prefix_filter=prefix_filter)
        for vocabulary in (
            Vocabulary.open(output),
            Vocabulary.from_mapping(mapping, prefix_filter=prefix_filter),
        ):
            found = vocabulary._prefix_filter()  # pyright: ignore[reportPrivateUsage]
            assert found is prefix_filter
        assert match_all(Matcher.open(output)) == expected
        in_memory = Matcher.from_mapping(mapping, prefix_filter=prefix_filter)
        assert match_all(in_memory) == expected


def test_ids_and_categories_come_from_the_mapping(tmp_path: Path) -> None:
    # Proposal section 8: geonameid; class, prefixed feature code and country; classes P and A.
    matcher = Matcher.from_mapping(write_mapping(tmp_path))
    groups = matcher.match("A road to Zélbrook.", threshold=1.0)
    assert [(e.concept_id, e.preferred, e.categories) for e in groups[0]] == [
        ("9000001", True, ("FR", "P", "code:PPLC")),
        ("9000002", True, ("CA", "P", "code:PPL")),
    ]
    assert matcher.match("Mirthon Lake", threshold=1.0) == []


def test_errors_raise_oserror_and_valueerror(tmp_path: Path) -> None:
    # Task step 14: OSError for files, ValueError for mappings, rows and names (R12.2).
    mapping = write_mapping(tmp_path)
    output = tmp_path / "geo.mantis"
    with pytest.raises(OSError, match=r"missing\.toml"):
        Matcher.from_mapping(tmp_path / "missing.toml")
    bad = tmp_path / "bad.toml"
    bad.write_text(MAPPING.replace("columns = 19", "colums = 19"), encoding="utf-8")
    with pytest.raises(ValueError, match=r"(?s)bad\.toml.*colums"):
        Vocabulary.from_mapping(bad)
    rows = FIXTURE.read_text(encoding="utf-8") + f"9000099\t{SECRET}\n"
    (tmp_path / "cities500.txt").write_text(rows, encoding="utf-8", newline="")
    with pytest.raises(ValueError, match=r"cities500\.txt.*line 15") as exc:
        build_index_from_mapping(mapping, output)
    assert SECRET not in str(exc.value)
    (tmp_path / "cities500.txt").unlink()
    with pytest.raises(OSError, match=r"cities500\.txt"):
        Vocabulary.from_mapping(mapping)
    assert not output.exists()


def test_source_name_is_checked_before_reading(tmp_path: Path) -> None:
    # Task step 14: the name is checked before the mapping or any data file is read.
    with pytest.raises(ValueError, match="source name"):
        build_index_from_mapping(
            tmp_path / "missing.toml", tmp_path / "geo.mantis", source_name="a b"
        )
    assert list(tmp_path.iterdir()) == []
