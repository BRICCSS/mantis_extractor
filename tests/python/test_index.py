"""Index files from Python: build, open, reload, validate, errors, processes and the GIL."""

import json
import shutil
import subprocess
import sys
import threading
import time
import zlib
from pathlib import Path

import pytest

from mantis_extractor import (
    INDEX_FORMAT_VERSION,
    ConceptMatch,
    Matcher,
    Vocabulary,
    build_index,
    validate_index,
)

FIXTURES = Path(__file__).resolve().parents[2] / "crates/core/tests/fixtures/synthetic"
CONSO = FIXTURES / "MRCONSO.RRF"
STY = FIXTURES / "MRSTY.RRF"

# The GIL test needs a match long enough to measure, and enough loop iterations to see a stall.
MIN_MATCH_SECONDS = 0.05
MIN_TICKS = 100
STALL_ATTEMPTS = 3

TEXTS = [
    "Unfurl amber spindle.",
    "amber spindlx and cinder whorl",
    "no spindle, the spindle of amber-spindle (whorl)",
    "é猫😀 éé ZVK zzzzy zzzzzx",
    "drovex droveb",
    "",
]


def dicts(groups: list[list[ConceptMatch]]) -> list[list[dict[str, object]]]:
    return [[entry.to_dict() for entry in group] for group in groups]


def match_all(matcher: Matcher) -> list[object]:
    results: list[object] = []
    for text in TEXTS:
        for similarity_name in ("jaccard", "dice", "cosine", "overlap"):
            for best_match in (True, False):
                groups = matcher.match(
                    text,
                    threshold=0.6,
                    similarity_name=similarity_name,
                    best_match=best_match,
                    ignore_syntax=not best_match,
                )
                results.append(dicts(groups))
    return results


def write_rrf(folder: Path, rows: list[tuple[str, str]]) -> tuple[Path, Path]:
    """Write a tiny MRCONSO/MRSTY pair with made-up IDs (D5)."""
    folder.mkdir(parents=True, exist_ok=True)
    conso = folder / "MRCONSO.RRF"
    sty = folder / "MRSTY.RRF"
    conso.write_text(
        "".join(
            "|".join([cui, "ENG", "", "", "", "", "Y", *[""] * 7, text, "", "", ""]) + "|\n"
            for cui, text in rows
        ),
        encoding="utf-8",
    )
    sty.write_text(
        "".join("|".join([cui, "T901", "", "", "", ""]) + "|\n" for cui, _ in rows),
        encoding="utf-8",
    )
    return conso, sty


@pytest.fixture(scope="module")
def index(tmp_path_factory: pytest.TempPathFactory) -> Path:
    pointer = tmp_path_factory.mktemp("index") / "synthetic.mantis"
    build_index(CONSO, STY, pointer, source_name="synthetic")
    return pointer


def test_opened_index_matches_in_memory_matcher(index: Path) -> None:
    # The index round trip must not change matching: §§2-7 results, offsets included.
    expected = match_all(Matcher.from_rrf(CONSO, STY))
    assert match_all(Matcher.open(index)) == expected
    assert match_all(Matcher.open(str(index), validate=True)) == expected


def test_build_settings_are_stored_in_the_index(tmp_path: Path) -> None:
    # §§1,4 and R8.4: settings are fixed at build time and reused at query time.
    pointer = tmp_path / "folded.mantis"
    build_index(CONSO, STY, pointer, lowercase=True, normalize_unicode=True)
    folded = Matcher.open(pointer)
    expected = Matcher.from_rrf(CONSO, STY, lowercase=True, normalize_unicode=True)
    assert dicts(folded.match("ÉÉ ZVK", threshold=1, min_match_length=2)) == dicts(
        expected.match("ÉÉ ZVK", threshold=1, min_match_length=2)
    )
    with pytest.raises(ValueError, match="keep_uppercase"):
        folded.match("", keep_uppercase=True)
    french = tmp_path / "french.mantis"
    build_index(CONSO, STY, french, language="FRA")
    [[entry]] = Matcher.open(french).match("voile nacré", threshold=1)
    assert entry.concept_id == "C9000010"


def test_prefix_filter_changes_the_index_and_not_the_matches(tmp_path: Path) -> None:
    # M11: leaving the data out makes the file smaller. Results are the same, in memory too.
    sizes: list[int] = []
    expected = match_all(Matcher.from_rrf(CONSO, STY))
    for prefix_filter in (True, False):
        pointer = tmp_path / f"{prefix_filter}.mantis"
        build_index(CONSO, STY, pointer, prefix_filter=prefix_filter)
        [data_file] = tmp_path.glob(f"{pointer.name}.*.mantisdata")
        sizes.append(data_file.stat().st_size)
        assert has_filter(Vocabulary.open(pointer)) is prefix_filter
        in_memory = Vocabulary.from_rrf(CONSO, STY, prefix_filter=prefix_filter)
        assert has_filter(in_memory) is prefix_filter
        assert match_all(Matcher.open(pointer)) == expected
        assert match_all(Matcher.from_rrf(CONSO, STY, prefix_filter=prefix_filter)) == expected
    assert sizes[1] < sizes[0]


def has_filter(vocabulary: Vocabulary) -> bool:
    return vocabulary._prefix_filter()  # pyright: ignore[reportPrivateUsage]


def test_reload_picks_up_a_rebuild(tmp_path: Path) -> None:
    # R2.11: open matchers keep serving the old build until they reload.
    pointer = tmp_path / "vocab.mantis"
    build_index(*write_rrf(tmp_path / "v1", [("C9000001", "amber spindle")]), pointer)
    matcher = Matcher.open(pointer)
    assert matcher.reload() is False
    [[before]] = matcher.match("amber spindle")
    assert before.concept_id == "C9000001"

    build_index(*write_rrf(tmp_path / "v2", [("C9000002", "amber spindle")]), pointer)
    [[still]] = matcher.match("amber spindle")
    assert still.concept_id == "C9000001"
    assert matcher.reload() is True
    [[after]] = matcher.match("amber spindle")
    assert after.concept_id == "C9000002"
    assert matcher.reload() is False
    assert Matcher.from_rrf(CONSO, STY).reload() is False
    # The second build keeps the data file it replaced.
    [first, second] = sorted(tmp_path.glob("vocab.mantis.*.mantisdata"))
    assert first.name < second.name


def test_validate_index_and_copied_data_files(index: Path, tmp_path: Path) -> None:
    # D4 policy 1: validate a copied data file once; later opens through its pointer trust it.
    validate_index(index)
    [data_file] = index.parent.glob(f"{index.name}.*.mantisdata")
    copy = tmp_path / "copy.mantisdata"
    shutil.copyfile(data_file, copy)
    pointer = tmp_path / "copy.mantis"
    validate_index(copy, pointer=pointer)
    assert "data copy.mantisdata" in pointer.read_text(encoding="utf-8")
    assert match_all(Matcher.open(pointer)) == match_all(Matcher.open(index))

    damaged = bytearray(copy.read_bytes())
    damaged[-3] ^= 0x5A
    copy.write_bytes(bytes(damaged))
    for attempt in (
        lambda: Matcher.open(pointer, validate=True),
        lambda: Matcher.open(copy),
        lambda: validate_index(pointer),
    ):
        with pytest.raises(ValueError, match=r"copy\.mantisdata.*damaged") as exc:
            attempt()
        assert "spindle" not in str(exc.value)


def test_file_errors_raise_oserror_and_bad_indexes_valueerror(tmp_path: Path) -> None:
    missing = tmp_path / "missing.mantis"
    with pytest.raises(OSError, match=r"missing\.mantis"):
        Matcher.open(missing)
    with pytest.raises(OSError, match=r"missing\.mantis"):
        validate_index(missing)
    with pytest.raises(OSError, match="MRCONSO"):
        build_index(tmp_path / "MRCONSO.RRF", STY, tmp_path / "x.mantis")

    notes = tmp_path / "notes.txt"
    notes.write_text("private vocabulary text", encoding="utf-8")
    with pytest.raises(ValueError, match="not an index") as exc:
        Matcher.open(notes)
    # The whole planted text, not one word: macOS temp paths start with /private.
    assert "private vocabulary text" not in str(exc.value)
    with pytest.raises(OSError, match="not an index pointer file"):
        build_index(CONSO, STY, notes)
    assert notes.read_text(encoding="utf-8") == "private vocabulary text"
    with pytest.raises(ValueError, match=r"MRCONSO.*line 1"):
        build_index(notes, STY, tmp_path / "x.mantis")
    assert not list(tmp_path.glob("x.mantis*"))


def test_index_format_version_is_0() -> None:
    # M13: index format 0, separate from the library version; the first release keeps it.
    assert INDEX_FORMAT_VERSION == 0
    assert isinstance(INDEX_FORMAT_VERSION, int)


def test_an_index_format_this_library_does_not_read_raises_valueerror(
    index: Path, tmp_path: Path
) -> None:
    # M13: a newer index format is refused, and the message says to upgrade or rebuild. The
    # file is patched as a library writing index format 1 would: byte 44, then the header CRC.
    [data_file] = index.parent.glob(f"{index.name}.*.mantisdata")
    newer = bytearray(data_file.read_bytes())
    header_len = int.from_bytes(newer[8:12], "little")
    newer[44:48] = (INDEX_FORMAT_VERSION + 1).to_bytes(4, "little")
    newer[28:32] = bytes(4)
    newer[28:32] = zlib.crc32(newer[:header_len]).to_bytes(4, "little")
    copy = tmp_path / "newer.mantisdata"
    copy.write_bytes(bytes(newer))
    for attempt in (lambda: Matcher.open(copy), lambda: validate_index(copy)):
        newer_format = rf"index format {INDEX_FORMAT_VERSION + 1} in .*newer\.mantisdata is newer"
        with pytest.raises(ValueError, match=newer_format):
            attempt()


CHILD = """
import json, sys
from mantis_extractor import Matcher
matcher = Matcher.open(sys.argv[1])
texts = json.loads(sys.argv[2])
print(json.dumps([[[e.to_dict()["cui"], e.start, e.end] for e in g] for t in texts
                  for g in matcher.match(t, threshold=0.6)]))
"""


def test_several_processes_share_one_index(index: Path) -> None:
    # R2.4: no locking; another process opens and matches while this one has it open.
    matcher = Matcher.open(index)
    expected = [
        [[e.concept_id, e.start, e.end] for e in group]
        for text in TEXTS
        for group in matcher.match(text, threshold=0.6)
    ]
    assert expected
    child = subprocess.run(
        [sys.executable, "-c", CHILD, str(index), json.dumps(TEXTS)],
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    )
    assert json.loads(child.stdout) == expected
    assert matcher.match(TEXTS[0], threshold=0.6)


def test_matching_an_opened_index_releases_the_gil(index: Path) -> None:
    # R2.7: other Python threads keep running while a match runs in Rust.
    matcher = Matcher.open(index)
    # Mostly near misses: they take matching time but give no results, which are converted with
    # the GIL held.
    text = "the amber spindlx, cinder whorl and zzzzy drovex; " * 300
    text += "umbar spundel, candor wharl und zyzzx dravax; " * 18000
    started = time.perf_counter()
    matcher.match(text, threshold=0.5)
    duration = time.perf_counter() - started
    assert duration > MIN_MATCH_SECONDS

    def longest_stall() -> tuple[float, float]:
        # Spin in this thread while another thread matches; return the longest gap between two
        # spins and how long the match took.
        done = threading.Event()
        match_seconds: list[float] = []

        def work() -> None:
            started = time.perf_counter()
            matcher.match(text, threshold=0.5)
            match_seconds.append(time.perf_counter() - started)
            done.set()

        ticks = 0
        longest = 0.0
        worker = threading.Thread(target=work)
        worker.start()
        last = time.perf_counter()
        while not done.is_set():
            now = time.perf_counter()
            longest = max(longest, now - last)
            last = now
            ticks += 1
        worker.join()
        assert ticks > MIN_TICKS
        return longest, match_seconds[0]

    # Holding the GIL for the whole match would stall the loop for about the match time on every
    # attempt. A busy machine can also pause this thread now and then, so one clean attempt is
    # enough.
    attempts = [longest_stall() for _ in range(STALL_ATTEMPTS)]
    assert any(stall < seconds / 2 for stall, seconds in attempts), attempts


def test_build_refuses_an_invalid_source_name(tmp_path: Path) -> None:
    # Review of M5, finding 1: checked before the RRF files are read; nothing is written.
    pointer = tmp_path / "vocab.mantis"
    for bad in ["", "UMLS 2025AA", "umls:2025"]:
        with pytest.raises(ValueError, match="source name"):
            build_index(
                tmp_path / "missing.RRF", tmp_path / "missing.RRF", pointer, source_name=bad
            )
    assert list(tmp_path.iterdir()) == []
    build_index(CONSO, STY, pointer, source_name="UMLS_2025AA")
