"""The UMLS training sample bundled in the package (task M12 part B).

The tests reach the sample through mantis_extractor.samples, so they test the installed
package's own copy. In release.yml's wheel jobs that is each wheel, on all four platforms: the
committed index must equal what that platform builds from the committed RRF files (R2.6).
"""

import re
import shutil
import subprocess
import sys
import zlib
from collections.abc import Callable
from pathlib import Path

import pytest
import spacy

from mantis_extractor import INDEX_FORMAT_VERSION, Matcher, Vocabulary, samples

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/release/sample_index.py"
README = ROOT / "README.md"
FENCE = re.compile(r"^```(\w*)\n(.*?)^```$", re.MULTILINE | re.DOTALL)

# medspaCy's test sentence. NLM's sample has the term "Dipalmitoyllecithin" for C0000039.
SENTENCE = "Decreased dipalmitoyllecithin content found in lung specimens"
CONCEPTS = {"C0000005", "C0000039", "C0000052", "C0000074", "C0000084"}
SAMPLE_FILES = {
    "__init__.py",
    "README.md",
    "MRCONSO.RRF",
    "MRSTY.RRF",
    "umls_sample.mantis",
    "umls_sample.mantisdata",
}


def check(folder: Path) -> subprocess.CompletedProcess[str]:
    """tools/release/sample_index.py --check on a samples folder."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--check", "--samples", str(folder)],
        capture_output=True,
        check=False,
        encoding="utf-8",
    )


def copy_samples(tmp_path: Path) -> Path:
    folder = tmp_path / "samples"
    shutil.copytree(samples.umls_index().parent, folder, ignore=shutil.ignore_patterns("__py*"))
    return folder


def patch_header(data: Path, offset: int, value: bytes) -> None:
    """Write value into the data file's header at offset, then reseal the header CRC."""
    patched = bytearray(data.read_bytes())
    header_len = int.from_bytes(patched[8:12], "little")
    patched[offset : offset + len(value)] = value
    patched[28:32] = bytes(4)
    patched[28:32] = zlib.crc32(patched[:header_len]).to_bytes(4, "little")
    data.write_bytes(bytes(patched))


def test_the_functions_return_the_bundled_files() -> None:
    # Decision 2: umls_index() is the pointer file, umls_rrf() the two source files.
    index = samples.umls_index()
    mrconso, mrsty = samples.umls_rrf()
    assert (index.name, mrconso.name, mrsty.name) == (
        "umls_sample.mantis",
        "MRCONSO.RRF",
        "MRSTY.RRF",
    )
    assert {path.name for path in index.parent.iterdir() if path.is_file()} == SAMPLE_FILES


def test_the_committed_index_equals_a_fresh_build() -> None:
    # Decision 3: equal to a fresh build from the committed RRF files in everything but the
    # library version in the header, and in the index format this library writes.
    result = check(samples.umls_index().parent)
    assert result.returncode == 0, result.stderr
    data = samples.umls_index().with_suffix(".mantisdata").read_bytes()
    assert int.from_bytes(data[44:48], "little") == INDEX_FORMAT_VERSION


def test_another_library_version_in_the_header_is_not_stale(tmp_path: Path) -> None:
    # Decision 3: the header records the library version that built the index, and a release
    # alone doesn't make the sample stale. "0.1.0" has the same length as "9.9.9".
    folder = copy_samples(tmp_path)
    data = folder / "umls_sample.mantisdata"
    version_len = int.from_bytes(data.read_bytes()[12:16], "little")
    patch_header(data, 64, b"9" * version_len)
    result = check(folder)
    assert result.returncode == 0, result.stderr


def drop_a_row(folder: Path) -> None:
    mrconso = folder / "MRCONSO.RRF"
    mrconso.write_bytes(b"".join(mrconso.read_bytes().splitlines(keepends=True)[1:]))


def older_format(folder: Path) -> None:
    patch_header(
        folder / "umls_sample.mantisdata", 44, (INDEX_FORMAT_VERSION + 1).to_bytes(4, "little")
    )


def crlf_pointer(folder: Path) -> None:
    pointer = folder / "umls_sample.mantis"
    pointer.write_bytes(pointer.read_bytes().replace(b"\n", b"\r\n"))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (drop_a_row, "differs from a fresh build in more than the header"),
        (older_format, f"has index format {INDEX_FORMAT_VERSION + 1}, but this library writes"),
        (crlf_pointer, "isn't the pointer validate_index writes"),
    ],
    ids=["rrf-changed", "other-index-format", "pointer-changed"],
)
def test_a_stale_sample_fails_the_check(
    tmp_path: Path, change: Callable[[Path], None], message: str
) -> None:
    # Task M12 "done when": a body that differs from a fresh build, or another index format,
    # fails. A format other than this library's stands in for an old one, which can't be made
    # while INDEX_FORMAT_VERSION is 0. A pointer changed by a CRLF checkout fails too.
    folder = copy_samples(tmp_path)
    change(folder)
    result = check(folder)
    assert result.returncode == 1
    assert message in result.stderr


def test_the_sample_holds_exactly_the_five_concepts() -> None:
    # Task M12, "What the sample is": 5 concepts, 41 distinct lowercased terms.
    data = samples.umls_index().with_suffix(".mantisdata").read_bytes()
    terms, concepts = (int.from_bytes(data[at : at + 8], "little") for at in (48, 56))
    assert (terms, concepts) == (41, 5)
    mrconso, mrsty = samples.umls_rrf()
    for path in (mrconso, mrsty):
        assert {line.split("|")[0] for line in path.read_text("utf-8").splitlines()} == CONCEPTS


def test_matcher_open_finds_c0000039() -> None:
    # Task M12, "What the sample is": the sentence finds C0000039 at similarity 1.0.
    matcher = Matcher.open(samples.umls_index(), validate=True)
    found = [(m.concept_id, m.text, m.similarity) for g in matcher.match(SENTENCE) for m in g]
    assert found == [("C0000039", "dipalmitoyllecithin", 1.0)]
    assert Vocabulary.open(samples.umls_index()).source_name == "umls_sample"


def test_the_rrf_files_build_the_same_matches() -> None:
    # Decision 2: umls_rrf() gives files that build_index and from_rrf read as they are.
    matcher = Matcher.from_rrf(*samples.umls_rrf(), lowercase=True)
    found = [(m.concept_id, m.text, m.semtypes) for g in matcher.match(SENTENCE) for m in g]
    assert found == [("C0000039", "dipalmitoyllecithin", ("T119", "T121"))]


def test_the_spacy_component_finds_c0000039() -> None:
    nlp = spacy.blank("en")
    nlp.add_pipe(
        "mantis_extractor",
        config={"sources": {"umls": {"index": str(samples.umls_index())}}, "result_type": "ents"},
    )
    doc = nlp(SENTENCE)
    assert [(e.label_, e.text, e.id_) for e in doc.ents] == [
        ("C0000039", "dipalmitoyllecithin", "umls")
    ]


@pytest.mark.parametrize(
    ("config", "match"),
    [
        ({}, "exactly one of the settings 'sources' and 'extractor'"),
        ({"sources": {"umls": {}}}, "give 'index'"),
    ],
    ids=["no-sources", "no-index"],
)
def test_the_component_still_needs_a_source(config: dict[str, object], match: str) -> None:
    # Decision 2: nothing loads the sample by default, so a forgotten setting stays an error.
    nlp = spacy.blank("en")
    with pytest.raises(Exception, match=match):
        nlp.add_pipe("mantis_extractor", config=config)


def test_importing_the_package_does_not_import_the_samples() -> None:
    # Decision 2: a submodule only, reached by importing it.
    code = "import sys, mantis_extractor; print('mantis_extractor.samples' in sys.modules)"
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, check=True, text=True
    )
    assert result.stdout.strip() == "False"


def test_the_readme_spacy_example_uses_the_bundled_index(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Part B step 6: the README's spaCy example runs as written and prints what it shows.
    readme = README.read_text(encoding="utf-8")
    section = readme[readme.index("### In a spaCy pipeline") : readme.index("## Architecture")]
    (kind, code), (_, output) = FENCE.findall(section)
    assert kind == "python"
    assert "samples.umls_index()" in code
    exec(compile(code, str(README), "exec"), {})
    assert capsys.readouterr().out == output
