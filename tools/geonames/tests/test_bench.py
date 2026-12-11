"""Tests for bench.py's exclude filter and count check, on synthetic data only.

Expected values come from steps 4 and 5 of docs/tasks/M9-geonames.md and are worked out by hand
from the synthetic fixture crates/core/tests/fixtures/synthetic/geonames.txt (14 rows, IDs
9000001-9000014, made-up names).
"""

import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bench

FIXTURE = Path(__file__).resolve().parents[3] / "crates/core/tests/fixtures/synthetic/geonames.txt"
EXAMPLE_TABLE = """
[[file]]
path = "{path}"
delimiter = "\\t"
header = false
quoting = false
columns = 19
id = 0
terms = [{{ column = 1, preferred = true }}, {{ column = 2 }}]
categories = [6, {{ column = 7, prefix = "code:" }}, 8]
"""
EXCLUDE_LIMIT = 200  # step 5: under 200 entries
PA_FILTER = 'keep_if = [{ column = 6, in = ["P", "A"] }]\n'


@dataclass(frozen=True)
class Entry:
    term: str


def _mapping(tmp_path: Path, data: Path, extra: str = "") -> Path:
    path = tmp_path / "mapping.toml"
    path.write_text(EXAMPLE_TABLE.format(path=data.as_posix()) + extra, encoding="utf-8")
    return path


def _row(geonameid: str, name: str, asciiname: str, feature_class: str = "P") -> str:
    fields = [geonameid, name, asciiname, "", "1.5", "2.5", feature_class, "PPL", "XX"]
    return "\t".join(fields + [""] * 10)


def test_tally_with_and_without_exclude() -> None:
    # Step 4, Reports: match counts with and without the exclude list. Step 5: names are
    # compared exactly with a match's term.
    groups = [
        [Entry("The"), Entry("Zelbrook")],
        [Entry("The")],
        [Entry("Amber Haven"), Entry("Amber Haven"), Entry("Amber Haven")],
        [Entry("the")],  # exact comparison: lowercase "the" isn't excluded
    ]
    tally = bench.Tally()
    tally.add(groups, frozenset({"The"}))
    tally.add([[Entry("The")]], frozenset({"The"}))
    assert tally == bench.Tally(
        groups=5,
        entries=8,
        largest_group=3,
        groups_after_exclude=3,
        entries_after_exclude=5,
    )


def test_read_exclude_skips_comments_and_blank_lines(tmp_path: Path) -> None:
    # Step 5: one name per line, compared exactly (no trimming or case folding).
    path = tmp_path / "exclude.txt"
    path.write_text("# group one\nThe\n\nThis \n#Not a name\nHere\n", encoding="utf-8")
    assert bench.read_exclude(path) == frozenset({"The", "This ", "Here"})


def test_exclude_list_is_under_200_entries() -> None:
    # Step 5: keep it under 200 entries, with the proposal's function words.
    names = bench.read_exclude(bench.EXCLUDE)
    lines = [
        line
        for line in bench.EXCLUDE.read_text("utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    assert len(lines) == len(names) < EXCLUDE_LIMIT
    assert {"The", "This", "Our", "Here", "All", "For", "Among", "Thus", "Both", "During"} <= names
    assert all(name == name.strip() for name in names)


def test_count_check_on_fixture_without_keep_if(tmp_path: Path) -> None:
    # Step 4, Count check: 14 rows of 19 fields, each with a nonempty name and its own ID.
    count = bench.count_kept(_mapping(tmp_path, FIXTURE))
    assert count == bench.KeptCount(rows=14, passed_filter=14, concepts=14)


def test_count_check_on_fixture_with_keep_if(tmp_path: Path) -> None:
    # Step 4, Count check with keep_if (classes P and A): rows 9000001-5, 7, 11, 13 and 14.
    # 9000006 (H), 9000008 (empty class), 9000009 (U), 9000010 (S) and 9000012 (T) are dropped.
    count = bench.count_kept(_mapping(tmp_path, FIXTURE, PA_FILTER))
    assert count == bench.KeptCount(rows=14, passed_filter=9, concepts=9)


def test_count_check_terms_ids_and_line_ends(tmp_path: Path) -> None:
    # Step 4, Count check: a kept row needs at least one term that isn't blank after Rust's
    # trim; rows sharing an ID are one concept; CRLF and blank lines are handled as the csv
    # crate does. Worked out by hand: 7 rows, 6 pass keep_if, 3 concepts.
    rows = [
        _row("9000001", "Zelbrook", "Zelbrook"),  # kept
        _row("9000001", "", "Zelbrook North"),  # same ID: no new concept
        _row("9000002", "", ""),  # no term: left out
        _row("9000003", " " + chr(0x3000), chr(0x2003)),  # whitespace only: left out
        _row("9000004", chr(0x1C), ""),  # U+001C isn't Rust whitespace: kept
        _row("9000005", "", "Quorvale", feature_class="H"),  # fails keep_if
        _row("9000006", chr(0xA0), " Brennoch "),  # kept
    ]
    data = tmp_path / "rows.txt"
    data.write_bytes(("\r\n".join(rows[:4]) + "\r\n\r\n" + "\n".join(rows[4:])).encode("utf-8"))
    count = bench.count_kept(_mapping(tmp_path, data, PA_FILTER))
    assert count == bench.KeptCount(rows=7, passed_filter=6, concepts=3)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ('comment = "#"\n', "doesn't support \\['comment'\\]"),
        ("required = [1]\n", "doesn't support \\['required'\\]"),
    ],
)
def test_count_check_refuses_keys_it_does_not_model(
    tmp_path: Path, change: str, message: str
) -> None:
    # Step 4, Count check: a key the check doesn't model must not be silently ignored.
    with pytest.raises(ValueError, match=message):
        bench.count_kept(_mapping(tmp_path, FIXTURE, change))


def test_count_check_refuses_malformed_rows(tmp_path: Path) -> None:
    # Step 4, Count check: 19 fields per row, as the mapping's `columns` says.
    data = tmp_path / "short.txt"
    data.write_text(_row("9000001", "Zelbrook", "") + "\n9000002\tShort\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 2 is malformed"):
        bench.count_kept(_mapping(tmp_path, data))


def test_percentile_nearest_rank() -> None:
    # Step 4, Reports: p50 and p99 per document.
    values = [float(v) for v in range(1, 101)]
    assert [bench.percentile(values, q) for q in (0.5, 0.99)] == [50.0, 99.0]
    assert bench.percentile([3.0], 0.99) == bench.percentile([3.0], 0.5)
