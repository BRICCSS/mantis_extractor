"""Several sources in one Extractor: equivalence with Matcher (P1), isolation (P2), offsets,
the new ConceptMatch fields, errors, reloads and the GIL. Sections refer to
docs/notes/M5-design-proposal.md."""

import json
import os
import subprocess
import sys
import threading
import time
import warnings
from itertools import pairwise, product
from pathlib import Path
from typing import Literal

import pytest

from mantis_extractor import (
    ConceptMatch,
    Extractor,
    Matcher,
    Source,
    Vocabulary,
    build_index,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "crates/core/tests/fixtures/synthetic"
CONSO = FIXTURES / "MRCONSO.RRF"
STY = FIXTURES / "MRSTY.RRF"

MIN_MATCH_SECONDS = 0.05
MIN_TICKS = 100
# Guards that the equivalence tests compare real matches, not empty lists.
MIN_COMPARED_GROUPS = 1000
MIN_MIXED_TEXTS = 4

Measure = Literal["jaccard", "dice", "cosine", "overlap"]
Criteria = Literal["score", "length"]

TEXTS = [
    "Unfurl amber spindle.",
    "amber spindlx and cinder whorl",
    "no spindle, the spindle of amber-spindle (whorl)",
    "é猫😀 éé ZVK zzzzy zzzzzx",
    "drovex droveb oakridge, Oakridg; the spindle ferrous bramble",
    "Ferrous Bramble near OAKRIDGE",
    "",
]

# A second vocabulary with made-up IDs (D5) that overlaps the fixture's words.
OTHER_ROWS = [
    ("C9100001", "oakridge"),
    ("C9100002", "ferrous bramble"),
    ("C9100003", "spindle"),
    ("C9100004", "amber spindles"),
]


def fields(entry: ConceptMatch) -> tuple[object, ...]:
    return (
        entry.start,
        entry.end,
        entry.text,
        entry.term,
        entry.concept_id,
        entry.similarity,
        entry.preferred,
        entry.categories,
    )


def plain(groups: list[list[ConceptMatch]]) -> list[list[tuple[object, ...]]]:
    return [[fields(entry) for entry in group] for group in groups]


def write_rrf(folder: Path, rows: list[tuple[str, str]]) -> tuple[Path, Path]:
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
        "".join("|".join([cui, "T951", "", "", "", ""]) + "|\n" for cui, _ in rows),
        encoding="utf-8",
    )
    return conso, sty


@pytest.fixture(scope="module")
def synthetic() -> Vocabulary:
    return Vocabulary.from_rrf(CONSO, STY)


@pytest.fixture(scope="module")
def other(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    return write_rrf(tmp_path_factory.mktemp("other"), OTHER_ROWS)


def test_one_source_equals_matcher() -> None:
    # §2, P1: an Extractor with one source returns exactly what Matcher returns.
    matcher = Matcher.from_rrf(CONSO, STY)
    vocabulary = Vocabulary.from_rrf(CONSO, STY)
    measures: list[Measure] = ["jaccard", "dice", "cosine", "overlap"]
    criteria: list[Criteria] = ["score", "length"]
    compared = 0
    for measure, criterion, threshold, window, best_match, ignore_syntax, rank in product(
        measures,
        criteria,
        (0.5, 0.7, 1.0),
        (1, 3, 5),
        (True, False),
        (True, False),
        (True, False),
    ):
        source = Source(
            vocabulary,
            "synthetic",
            threshold=threshold,
            similarity_name=measure,
            window=window,
            overlapping_criteria=criterion,
            rank_by_similarity=rank,
        )
        extractor = Extractor([source], stopwords=["the", "of"])
        for text in TEXTS:
            expected = matcher.match(
                text,
                threshold=threshold,
                similarity_name=measure,
                window=window,
                overlapping_criteria=criterion,
                rank_by_similarity=rank,
                best_match=best_match,
                ignore_syntax=ignore_syntax,
                stopwords=["the", "of"],
            )
            found = extractor.match(text, best_match=best_match, ignore_syntax=ignore_syntax)
            assert plain(found) == plain(expected)
            assert all(entry.source == "synthetic" for group in found for entry in group)
            assert all(entry.source is None for group in expected for entry in group)
            compared += len(expected)
    assert compared > MIN_COMPARED_GROUPS


def test_source_entry_order(synthetic: Vocabulary) -> None:
    # D12 item 5: a source orders entries by similarity first unless rank_by_similarity is
    # False, which gives QuickUMLS's order (reference §6).
    def order(source: Source) -> list[str]:
        [group] = Extractor([source]).match("drovex")
        return [entry.concept_id for entry in group]

    default = order(Source(synthetic, "synthetic", threshold=0.6))
    on = order(Source(synthetic, "synthetic", threshold=0.6, rank_by_similarity=True))
    off = order(Source(synthetic, "synthetic", threshold=0.6, rank_by_similarity=False))
    assert default == on == ["C9000014", "C9000012", "C9000013"]
    assert off == ["C9000012", "C9000014", "C9000013"]


def test_several_sources_equal_each_alone(synthetic: Vocabulary, other: tuple[Path, Path]) -> None:
    # §2, P2: the output is each source alone, concatenated in declaration order.
    second = Vocabulary.from_rrf(*other, lowercase=True)
    sources = [
        Source(synthetic, "umls", threshold=0.7, accepted_semtypes=["T920", "T903", "T908"]),
        Source(second, "geo", threshold=0.6, similarity_name="dice", window=2),
        Source(synthetic, "loose", threshold=0.5, min_match_length=6),
    ]
    extractor = Extractor(sources)
    assert extractor.source_names == ("umls", "geo", "loose")
    mixed = 0
    for text, best_match in product(TEXTS, (True, False)):
        found = extractor.match(text, best_match=best_match)
        alone: list[list[ConceptMatch]] = []
        for source in sources:
            alone.extend(Extractor([source]).match(text, best_match=best_match))
        assert plain(found) == plain(alone)
        assert [g[0].source for g in found] == [g[0].source for g in alone]
        mixed += len({g[0].source for g in found}) > 1
    assert mixed >= MIN_MIXED_TEXTS
    # The geo source alone also equals a Matcher over the same vocabulary.
    matcher = Matcher.from_rrf(*other, lowercase=True)
    for text in TEXTS:
        geo = [g for g in extractor.match(text) if g[0].source == "geo"]
        expected = matcher.match(text, threshold=0.6, similarity_name="dice", window=2)
        assert plain(geo) == plain(expected)


def test_offsets_fields_and_dicts(synthetic: Vocabulary) -> None:
    # §3 and task decisions 1 and 9: concept_id stays bare; qualified_id and source are new;
    # to_dict adds source for Extractor results only. Offsets are Python string indices.
    text = "é猫😀 amber spindle"
    extractor = Extractor([Source(synthetic, "umls")])
    [group] = extractor.match(text)
    first = group[0]
    assert text[first.start : first.end] == "amber spindle"
    assert first.start == text.index("amber")
    assert first.concept_id == "C9000002"
    assert first.source == "umls"
    assert first.qualified_id == "umls:C9000002"
    assert first.qualified_id.split(":", 1) == ["umls", first.concept_id]
    assert first.to_dict() == {
        "start": first.start,
        "end": first.end,
        "ngram": "amber spindle",
        "term": "amber spindle",
        "cui": "C9000002",
        "similarity": 1.0,
        "semtypes": {"T902", "T920"},
        "preferred": 1,
        "source": "umls",
    }
    [matched] = Matcher.from_rrf(CONSO, STY).match(text)
    assert matched[0].source is None
    assert matched[0].qualified_id == matched[0].concept_id
    assert "source" not in matched[0].to_dict()


def test_cross_source_modes(synthetic: Vocabulary, other: tuple[Path, Path]) -> None:
    # §4: geo matches "spindle" exactly; umls matches "amber spindle" and "amber" exactly.
    second = Vocabulary.from_rrf(*other)
    text = "amber spindle"

    def kept(cross: Literal["score", "length", "source_order"] | None) -> list[tuple[str, str]]:
        extractor = Extractor(
            [Source(second, "geo", threshold=0.6), Source(synthetic, "umls", threshold=0.6)],
            cross_source=cross,
        )
        return [(g[0].source or "", g[0].text) for g in extractor.match(text)]

    # Within each source: geo keeps "spindle", umls keeps "amber spindle".
    assert kept(None) == [("geo", "spindle"), ("umls", "amber spindle")]
    # Equal scores, so the longer span wins, in either mode.
    assert kept("score") == [("umls", "amber spindle")]
    assert kept("length") == [("umls", "amber spindle")]
    # geo comes first, so its "spindle" wins and umls keeps only what doesn't overlap.
    assert kept("source_order") == [("geo", "spindle"), ("umls", "amber")]


def test_build_errors_are_value_errors(synthetic: Vocabulary) -> None:
    # Task decisions 3 and 10; errors name the source, never the text (R12.2).
    with pytest.raises(ValueError, match="already used"):
        Extractor([Source(synthetic, "umls"), Source(synthetic, "UMLS")])
    with pytest.raises(ValueError, match="invalid"):
        Extractor([Source(synthetic, "umls:2025")])
    with pytest.raises(ValueError, match="no name"):
        Extractor([Source(synthetic)])
    with pytest.raises(ValueError, match="source umls: threshold"):
        Extractor([Source(synthetic, "umls", threshold=1.5)])
    with pytest.raises(ValueError, match="same similarity"):
        Extractor(
            [Source(synthetic, "a"), Source(synthetic, "b", similarity_name="dice")],
            cross_source="score",
        )
    with pytest.raises(ValueError, match="cross_source must be"):
        Extractor([Source(synthetic, "a")], cross_source="sources")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="only one of"):
        Source(synthetic, "a", accepted_categories=["T901"], accepted_semtypes=["T901"])
    with pytest.raises(ValueError, match="similarity"):
        Source(synthetic, "a", similarity_name="levenshtein")  # type: ignore[arg-type]
    lower = Vocabulary.from_rrf(CONSO, STY, lowercase=True)
    with pytest.raises(ValueError, match="keep_uppercase"):
        Extractor([Source(lower, "low", keep_uppercase=True)])


def test_an_extractor_without_sources_warns_and_matches_nothing() -> None:
    # Maintainer's answer to M5 question 1: not an error; a UserWarning, as spaCy reports
    # problems a user should see. The standard filters can silence it.
    with pytest.warns(UserWarning, match="no sources"):
        extractor = Extractor([])
    assert extractor.source_names == ()
    assert extractor.match("amber spindle") == []
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(UserWarning):
            Extractor([], cross_source="score")
        warnings.simplefilter("ignore")
        assert Extractor([]).match("amber spindle", best_match=False) == []


def test_stored_names_and_shared_reload(tmp_path: Path, other: tuple[Path, Path]) -> None:
    # Task: a source takes the index's stored name; one reload updates every extractor that
    # shares the vocabulary.
    pointer = tmp_path / "geo.mantis"
    build_index(*other, pointer, source_name="geo")
    vocabulary = Vocabulary.open(pointer)
    assert vocabulary.source_name == "geo"
    source = Source(vocabulary)
    assert source.name == "geo"
    # Review of M5: the property returns the object passed in, not a new wrapper.
    assert source.vocabulary is vocabulary
    assert source.vocabulary is source.vocabulary
    assert Source(vocabulary, "renamed").name == "renamed"
    assert Source(Vocabulary.from_rrf(CONSO, STY)).name is None
    first = Extractor([source])
    second = Extractor([Source(source.vocabulary, "again")])
    assert first.source_names == ("geo",)
    assert [g[0].qualified_id for g in first.match("oakridge")] == ["geo:C9100001"]

    rows = [("C9200001", "oakridge")]
    build_index(*write_rrf(tmp_path / "next", rows), pointer, source_name="geo")
    assert vocabulary.reload() is True
    assert vocabulary.reload() is False
    assert [g[0].qualified_id for g in first.match("oakridge")] == ["geo:C9200001"]
    assert [g[0].qualified_id for g in second.match("oakridge")] == ["again:C9200001"]


def test_matching_releases_the_gil(synthetic: Vocabulary, other: tuple[Path, Path]) -> None:
    # R2.7: the GIL is released once for all sources; other threads keep running.
    extractor = Extractor(
        [
            Source(synthetic, "umls", threshold=0.5),
            Source(Vocabulary.from_rrf(*other), "geo", threshold=0.5),
        ]
    )
    # Mostly near misses: they take matching time but give no results, which are converted with
    # the GIL held.
    text = "the amber spindlx, cinder whorl and oakridg drovex; " * 300
    text += "umbar spundel, candor wharl und oekradge dravax; " * 18000
    started = time.perf_counter()
    extractor.match(text)
    duration = time.perf_counter() - started
    assert duration > MIN_MATCH_SECONDS

    done = threading.Event()

    def work() -> None:
        extractor.match(text)
        done.set()

    ticks: list[float] = []
    worker = threading.Thread(target=work)
    worker.start()
    while not done.is_set():
        ticks.append(time.perf_counter())
    worker.join()
    gaps = [b - a for a, b in pairwise(ticks)]
    assert len(ticks) > MIN_TICKS
    assert max(gaps) < duration / 2


def test_threads_share_one_extractor(synthetic: Vocabulary, other: tuple[Path, Path]) -> None:
    # §2, P3: the same input from several threads gives the same output.
    extractor = Extractor(
        [Source(synthetic, "umls", threshold=0.5), Source(Vocabulary.from_rrf(*other), "geo")],
        cross_source="length",
    )
    expected = [plain(extractor.match(text)) for text in TEXTS]
    results: list[object] = []

    def work() -> None:
        results.append([plain(extractor.match(text)) for text in TEXTS])

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [expected] * 8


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


def test_cli_config_equals_python_extractor(tmp_path: Path, other: tuple[Path, Path]) -> None:
    # Task "done when": a two-source CLI config (one RRF, one built index) and the same two
    # sources built as a Python Extractor give the same matches.
    cli = cli_binary()
    if cli is None:
        pytest.skip("build the CLI first (cargo test or cargo build), or set MANTIS_EXTRACTOR_CLI")
    pointer = tmp_path / "geo.mantis"
    build_index(*other, pointer, lowercase=True, source_name="geo")
    (tmp_path / "stop.txt").write_text("the\nof\n", encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir()
    for i, text in enumerate(TEXTS):
        (docs / f"{i}.txt").write_text(text, encoding="utf-8")
    config = tmp_path / "extractor.toml"
    config.write_text(
        f"""
stopwords = "stop.txt"
cross_source = "length"

[[source]]
name = "umls"
type = "rrf"
mrconso = {json.dumps(str(CONSO))}
mrsty = {json.dumps(str(STY))}
threshold = 0.6
accepted_categories = ["T920", "T903"]

[[source]]
type = "index"
path = "geo.mantis"
threshold = 0.6
window = 2
""",
        encoding="utf-8",
    )
    extractor = Extractor(
        [
            Source(
                Vocabulary.from_rrf(CONSO, STY),
                "umls",
                threshold=0.6,
                accepted_categories=["T920", "T903"],
            ),
            Source(Vocabulary.open(pointer), threshold=0.6, window=2),
        ],
        stopwords=["the", "of"],
        cross_source="length",
    )
    for flags, best_match in (([], True), (["--no-best-match"], False)):
        output = subprocess.run(
            [str(cli), "match", "--config", str(config), "--input", str(docs), *flags],
            capture_output=True,
            check=True,
            text=True,
            encoding="utf-8",
        ).stdout
        from_cli = [json.loads(line) for line in output.splitlines()]
        expected: list[dict[str, object]] = []
        for i, text in enumerate(TEXTS):
            for group, entries in enumerate(extractor.match(text, best_match=best_match)):
                expected.extend(
                    {
                        "file": f"{i}.txt",
                        "group": group,
                        "start": e.start,
                        "end": e.end,
                        "text": e.text,
                        "term": e.term,
                        "concept_id": e.concept_id,
                        "source": e.source,
                        "qualified_id": e.qualified_id,
                        "similarity": e.similarity,
                        "preferred": e.preferred,
                        "categories": list(e.categories),
                    }
                    for e in entries
                )
        assert from_cli == expected
        assert {row["source"] for row in from_cli} == {"umls", "geo"}
