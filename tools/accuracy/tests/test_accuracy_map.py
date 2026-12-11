"""CUI mapping and descendant types (M7 step 1) on hand-written RRF tables with made-up IDs."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from map_cuis import (
    Mapper,
    Outcome,
    check_types,
    descendant_types,
    gold_cui,
    map_documents,
    read_current_cuis,
    read_mrcui,
    read_mrsty,
    st21pv_readme,
)
from pubtator import Document, Mention


def conso_row(cui: str, term: str) -> str:
    return f"{cui}|ENG|P|L0|PF|S0|Y|A0||||SRC|PT|1|{term}|0|N||\n"


# Current concepts. C9000020 and C9000021 are both successors of a split concept.
MRCONSO = "".join(
    conso_row(cui, term)
    for cui, term in [
        ("C9000001", "amber spindle"),
        ("C9000010", "cinder whorl"),
        ("C9000020", "drovex left"),
        ("C9000021", "drovex right"),
        ("C9000030", "broad zephyr"),
        ("C9000040", "kinase omega"),
    ]
)
# CUI1|VER|REL|RELA|MAPREASON|CUI2|MAPIN|
MRCUI = """C9100001|2018AA|SY|||C9000010|Y|
C9100002|2018AA|SY|||C9100003|N|
C9100003|2019AA|SY|||C9000010|Y|
C9100004|2018AA|SY|||C9100005|N|
C9100005|2019AA|SY|||C9100004|N|
C9100006|2018AA|DEL|||||
C9100007|2018AA|SY|||C9000020|Y|
C9100007|2018AA|SY|||C9000021|Y|
C9100008|2018AA|RB|||C9000030|Y|
C9100010|2018AA|SY|||C9000040|Y|
C9100011|2018AA|SY|||C9100006|N|
"""
# Tree numbers: T901 (A1.2.1) descends from T900 (A1.2); T902 (A1.21) shares the text prefix
# "A1.2" but not the path, so it does not.
MRSTY = """C9000001|T901|A1.2.1|Made-up child|AT1||
C9000010|T900|A1.2|Made-up root|AT2||
C9000020|T900|A1.2|Made-up root|AT3||
C9000021|T900|A1.2|Made-up root|AT4||
C9000030|T900|A1.2|Made-up root|AT5||
C9000040|T902|A1.21|Made-up lookalike|AT6||
"""


@pytest.fixture
def mapper(tmp_path: Path) -> Mapper:
    (tmp_path / "MRCONSO.RRF").write_text(MRCONSO, encoding="utf-8")
    (tmp_path / "MRCUI.RRF").write_text(MRCUI, encoding="utf-8")
    return Mapper(read_current_cuis(tmp_path / "MRCONSO.RRF"), read_mrcui(tmp_path / "MRCUI.RRF"))


@pytest.mark.parametrize(
    ("cui", "expected"),
    [
        ("C9000001", Outcome("unchanged", "C9000001")),
        ("C9100001", Outcome("merged", "C9000010")),  # one SY step
        ("C9100002", Outcome("merged", "C9000010")),  # two SY steps through a retired CUI
        ("C9100004", Outcome("cycle", None)),  # SY rows that loop
        ("C9100006", Outcome("deleted", None)),
        ("C9100011", Outcome("deleted", None)),  # an SY chain that ends in a deletion
        ("C9100007", Outcome("split", None)),  # two current successors
        ("C9100008", Outcome("related-only", None)),  # broader only
        ("C9100009", Outcome("not-found", None)),  # in neither MRCONSO nor MRCUI
    ],
)
def test_classify(mapper: Mapper, cui: str, expected: Outcome) -> None:
    assert mapper.classify(cui) == expected


def test_descendant_types_follow_paths_not_text() -> None:
    tree = {"T900": "A1.2", "T901": "A1.2.1", "T902": "A1.21", "T903": "A1.2.1.4", "T950": "B1"}
    assert descendant_types(["T900"], tree) == {"T900", "T901", "T903"}
    assert descendant_types(["T901", "T950"], tree) == {"T901", "T903", "T950"}
    assert descendant_types(["T999"], tree) == set()  # a root with no tree number


def test_merged_cui_with_types_outside_the_filter(mapper: Mapper, tmp_path: Path) -> None:
    (tmp_path / "MRSTY.RRF").write_text(MRSTY, encoding="utf-8")
    kept = {"C9000001", "C9000010", "C9000040"}
    tree, types = read_mrsty(tmp_path / "MRSTY.RRF", kept)
    accepted = descendant_types(["T900"], tree)
    assert accepted == {"T900", "T901"}
    # Unchanged, with a descendant type: kept.
    assert check_types(mapper.classify("C9000001"), types, accepted).cui == "C9000001"
    # Merged, with a root type: kept.
    assert check_types(mapper.classify("C9100001"), types, accepted).cui == "C9000010"
    # Merged, but the new concept's only type is the text-prefix lookalike: set aside.
    merged = mapper.classify("C9100010")
    assert merged == Outcome("merged", "C9000040")
    assert check_types(merged, types, accepted) == Outcome("type-changed", None)
    # Already set aside: unchanged by the type check.
    assert check_types(Outcome("deleted", None), types, accepted) == Outcome("deleted", None)


def test_map_documents_counts(mapper: Mapper) -> None:
    doc = Document("90000001", "Amber spindle in cinder whorls", "")
    doc.mentions += [
        Mention(0, 13, "Amber spindle", ("T900",), "UMLS:C9000001"),
        Mention(17, 30, "cinder whorls", ("T900",), "UMLS:C9100001"),
        Mention(24, 30, "whorls", ("T900",), "UMLS:C9100006"),
        Mention(0, 5, "Amber", ("T900",), "UMLS:C9000001"),
    ]
    outcomes = {gold_cui(m.cui): mapper.classify(gold_cui(m.cui)) for m in doc.mentions}
    mapped, summary = map_documents([doc], outcomes)
    assert mapped == [
        {
            "pmid": "90000001",
            "mentions": [
                [0, 13, "C9000001", None],
                [17, 30, "C9000010", None],
                [24, 30, None, "deleted"],
                [0, 5, "C9000001", None],
            ],
        }
    ]
    counts = {k: summary[k] for k in ("distinct_cuis", "mentions_set_aside", "share_set_aside")}
    assert counts == {"distinct_cuis": 3, "mentions_set_aside": 1, "share_set_aside": 0.25}
    assert summary["cuis_by_status"] == {
        "unchanged": 1, "merged": 1, "deleted": 1, "split": 0, "related-only": 0, "cycle": 0,
        "not-found": 0, "type-changed": 0,
    }  # fmt: skip
    by_status = summary["mentions_by_status"]
    assert (by_status["unchanged"], by_status["merged"], by_status["deleted"]) == (2, 1, 1)


def test_gold_cui_prefix() -> None:
    assert gold_cui("UMLS:C9000001") == "C9000001"
    assert gold_cui("C9000001") == "C9000001"


def test_st21pv_readme(tmp_path: Path) -> None:
    readme = tmp_path / "ReadMe.md"
    readme.write_text(
        "types:\n\n*   T900: Made-up (level 3)\n*   T901: Other (level 4)\n\n"
        "Ontology Abbrev. | Name\n---------------- | ----\nAAA\t|  First\nBB_C\t|  Second\n\n"
        "Description | Stat  | avg\n",
        encoding="utf-8",
    )
    assert st21pv_readme(readme) == (["T900", "T901"], ["AAA", "BB_C"])
