"""Generate place-dense synthetic text from a GeoNames main table, offline.

    python tools/geonames/synthtext.py tools/geonames/data/cities500.txt
    python tools/geonames/synthtext.py FILE --seed 2 --docs 100 --words 500

Writes one .txt file per document, and manifest.json, into data/synthetic/<file stem>-<seed>/.
The text is sentences of 8 to 20 words over a fixed list of common English words. About one word
in five starts a place name instead: 70% exactly as in the file, 30% with one character
changed, inserted or deleted. Place names are the file's distinct `name` and `asciiname` values.

The same file, seed and sizes give byte-identical output on every Python version: every choice
is drawn from random.Random.random(), the one generator method whose output Python keeps the
same across versions. Standard library only, no network. The output contains GeoNames names, so
it carries GeoNames' attribution, and it is never committed.
"""

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from random import Random
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "data" / "synthetic"
GEONAMES_COLUMNS = 19
NAME, ASCIINAME = 1, 2
PLACE_SHARE = 0.2
EXACT_SHARE = 0.7
MIN_SENTENCE, MAX_SENTENCE = 8, 20
TYPO_LETTERS = "aeiounrstlcm"

# Common English words, written for this script. Nothing here is copied from another text.
_FILLER_TEXT = (
    "a about after again all also always an and any as at away back be because been before "
    "being best better big both but by call came can city could country day did do does done "
    "down each end even every few find first for from full gave get give go going good great "
    "group had hand hard has have he head help her here high him his home house how i if in "
    "into is it its just keep know land large last later left let life like little live long "
    "look made make many may me more most much must my name need never new next night no not "
    "now number of off old on one only open or other our out over own part people place put "
    "read right river road room run said same saw say school sea second see set she should "
    "show side small so some start still such take tell than that the their them then there "
    "these they thing think this those three through time to today together too took town two "
    "under until up us use very want was water way we well went were what when where which "
    "who why will with word work world would write year you your"
)
FILLER = _FILLER_TEXT.split()


@dataclass
class Counts:
    """Slots drawn while generating: place names (exact or with a typo) and filler words."""

    exact: int = 0
    typo: int = 0
    filler: int = 0

    @property
    def place_share(self) -> float:
        total = self.exact + self.typo + self.filler
        return (self.exact + self.typo) / total if total else 0.0


def below(rng: Random, n: int) -> int:
    """A whole number in [0, n), from Random.random() only."""
    return min(int(rng.random() * n), n - 1)


def read_names(path: Path) -> list[str]:
    """The distinct, nonblank `name` and `asciiname` values of a GeoNames file, in file order."""
    names: dict[str, None] = {}
    with path.open("rb") as rows:
        for number, raw in enumerate(rows, start=1):
            line = raw.rstrip(b"\r\n")
            if not line:
                continue
            fields = line.split(b"\t")
            if len(fields) != GEONAMES_COLUMNS:
                raise SystemExit(f"{path.name} line {number}: expected {GEONAMES_COLUMNS} fields")
            for column in (NAME, ASCIINAME):
                try:
                    value = fields[column].decode("utf-8")
                except UnicodeDecodeError:
                    raise SystemExit(f"{path.name} line {number}: not UTF-8") from None
                if value.strip():
                    names[value] = None
    if not names:
        raise SystemExit(f"{path.name} has no names")
    return list(names)


def typo(name: str, rng: Random) -> str:
    """name with one character changed, inserted or deleted."""
    kind = below(rng, 3)
    at = below(rng, len(name))
    letter = TYPO_LETTERS[below(rng, len(TYPO_LETTERS))]
    if kind == 0 and name[at] != letter:
        return name[:at] + letter + name[at + 1 :]
    if kind == 1 and len(name) > 1:
        return name[:at] + name[at + 1 :]
    return name[:at] + letter + name[at:]


def document(names: list[str], words: int, rng: Random, counts: Counts) -> str:
    """About `words` words of sentences; see the module docstring."""
    sentences: list[str] = []
    pieces: list[str] = []
    in_sentence = 0
    length = MIN_SENTENCE + below(rng, MAX_SENTENCE - MIN_SENTENCE + 1)
    total = 0
    while total < words:
        if rng.random() < PLACE_SHARE:
            name = names[below(rng, len(names))]
            if rng.random() < EXACT_SHARE:
                piece = name
                counts.exact += 1
            else:
                piece = typo(name, rng)
                counts.typo += 1
        else:
            piece = FILLER[below(rng, len(FILLER))]
            counts.filler += 1
        if not pieces:
            piece = piece[:1].upper() + piece[1:]
        pieces.append(piece)
        size = len(piece.split())
        in_sentence += size
        total += size
        if in_sentence >= length or total >= words:
            sentences.append(" ".join(pieces) + ".")
            pieces = []
            in_sentence = 0
            length = MIN_SENTENCE + below(rng, MAX_SENTENCE - MIN_SENTENCE + 1)
    return " ".join(sentences) + "\n"


def generate(names: list[str], *, seed: int, docs: int, words: int) -> tuple[list[str], Counts]:
    rng = Random(seed)
    counts = Counts()
    return [document(names, words, rng, counts) for _ in range(docs)], counts


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def write(source: Path, out: Path, *, seed: int, docs: int, words: int) -> Path:
    """Generate the text for source and write it under out. Returns the folder written."""
    if docs < 1 or words < 1:
        raise SystemExit("--docs and --words must be at least 1")
    names = read_names(source)
    texts, counts = generate(names, seed=seed, docs=docs, words=words)
    folder = out / f"{source.stem}-{seed}"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.txt"):
        old.unlink()
    hashes: dict[str, str] = {}
    width = max(4, len(str(docs - 1)))
    for i, text in enumerate(texts):
        data = text.encode("utf-8")
        name = f"{i:0{width}d}.txt"
        (folder / name).write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    manifest: dict[str, Any] = {
        "generator": "tools/geonames/synthtext.py",
        "source": source.name,
        "source_sha256": sha256_file(source),
        "seed": seed,
        "docs": docs,
        "words": words,
        "distinct_names": len(names),
        "slots": {"exact": counts.exact, "typo": counts.typo, "filler": counts.filler},
        "documents": hashes,
    }
    text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    (folder / "manifest.json").write_text(text, encoding="utf-8", newline="\n")
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("geonames", type=Path, help="a GeoNames main table, such as cities500.txt")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--docs", type=int, default=1000)
    parser.add_argument("--words", type=int, default=200, help="words per document")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    folder = write(args.geonames, args.out, seed=args.seed, docs=args.docs, words=args.words)
    print(f"wrote {args.docs} documents and manifest.json to {folder}")


if __name__ == "__main__":
    main()
