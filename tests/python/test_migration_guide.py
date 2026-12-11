"""Execute the standalone spaCy example and the QuickUMLS migration walkthrough."""

import json
import re
import shutil
import zipfile
from pathlib import Path

import pytest
from spacy.util import load_config, load_model_from_config

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "docs/guides/migrating-from-medspacy-quickumls.md"
FIXTURE = ROOT / "crates/core/tests/fixtures/synthetic"
FENCE = re.compile(r"^```(\w+)\n(.*?)^```$", re.MULTILINE | re.DOTALL)


def prepare_migration_inputs() -> None:
    for name in ("MRCONSO.RRF", "MRSTY.RRF"):
        shutil.copyfile(FIXTURE / name, name)
    # M3 saved the old component's stopwords. Stand in for its exported type filter with
    # synthetic types so the new environment needs neither QuickUMLS nor an NLTK download.
    with zipfile.ZipFile(ROOT / "tools/compare/results/raw.zip") as archive:
        words = json.loads(archive.read("options.json"))["stopwords"]
    Path("quickumls-settings.json").write_text(
        json.dumps({"stopwords": words, "accepted_semtypes": ["T901", "T902"]}), encoding="utf-8"
    )


@pytest.mark.parametrize("standalone", [True, False], ids=["plain-spacy", "quickumls"])
def test_migration_examples(
    standalone: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    guide = GUIDE.read_text(encoding="utf-8")
    migration_start = guide.index("\n## Rebuild a UMLS index\n")
    if standalone:
        blocks = list(FENCE.finditer(guide, 0, migration_start))
        assert [block[1] for block in blocks] == ["python", "text"]
    else:
        prepare_migration_inputs()
        blocks = list(FENCE.finditer(guide, migration_start))
        assert {block[1] for block in blocks} == {"python", "ini", "text"}
    namespace: dict[str, object] = {}
    for index, block in enumerate(blocks):
        kind, code = block.groups()
        line = guide.count("\n", 0, block.start(2)) + 1
        if code.startswith("# Before (medspaCy)\n") or kind == "text":
            continue
        try:
            if kind == "ini":
                path = tmp_path / "config.cfg"
                path.write_text(code, encoding="utf-8")
                nlp = load_model_from_config(load_config(path), auto_fill=True)
                # Reference §§6-7: ents mode takes the first concept of the surviving span.
                assert [span.label_ for span in nlp("amber spindle").ents] == ["C9000002"]
            else:
                exec(compile("\n" * (line - 1) + code, str(GUIDE), "exec"), namespace)
            next_block = blocks[index + 1] if index + 1 < len(blocks) else None
            expected = next_block[2] if next_block is not None and next_block[1] == "text" else ""
            assert capsys.readouterr().out == expected
        except Exception as error:
            raise AssertionError(f"{GUIDE.name}:{line}: {kind} example failed") from error
