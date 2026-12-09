"""Time one Extractor with 1, 2 and 4 sources against the same number of separate Matchers.

For the M5 notes. Synthetic vocabularies with made-up IDs (D5); nothing is downloaded. Run with
`uv run python tests/python/bench_sources.py`. Not collected by pytest.
"""

import random
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from speed_metal_oxide import Extractor, Matcher, Source, Vocabulary

TERMS = 50_000
DOCUMENTS = 300
ROUNDS = 3
SYLLABLES = [
    "ab",
    "ac",
    "al",
    "an",
    "ar",
    "ba",
    "be",
    "ca",
    "ce",
    "da",
    "de",
    "el",
    "en",
    "er",
    "fa",
    "ga",
    "ha",
    "ia",
    "in",
    "is",
    "la",
    "le",
    "ma",
    "me",
    "na",
    "ne",
    "ol",
    "on",
    "or",
    "pa",
    "ra",
    "re",
    "sa",
    "se",
    "ta",
    "te",
    "ul",
    "va",
    "xy",
    "zé",
]
FILLER = ["the", "of", "and", "no", ",", "(", ")", "-", "with", "2", "."]
FILLER_SHARE = 0.25  # of words: filler
EDITED_SHARE = 0.25  # of words: a vocabulary term with one character replaced


def word(rng: random.Random) -> str:
    return "".join(rng.choice(SYLLABLES) for _ in range(rng.randint(1, 3)))


def term(rng: random.Random) -> str:
    return " ".join(word(rng) for _ in range(rng.randint(1, 3)))


def write_vocabulary(folder: Path, seed: int) -> tuple[Path, Path, list[str]]:
    rng = random.Random(seed)
    terms = [term(rng) for _ in range(TERMS)]
    conso, sty = folder / f"conso{seed}.RRF", folder / f"sty{seed}.RRF"
    cuis = [f"C9{rng.randrange(TERMS * 2 // 3):06d}" for _ in terms]
    conso.write_text(
        "".join(
            f"{cui}|ENG|||||Y||||||||{text}||||\n" for cui, text in zip(cuis, terms, strict=True)
        ),
        encoding="utf-8",
    )
    sty.write_text(
        "".join(f"{cui}|T90{int(cui) % 10 if cui.isdigit() else 1}|||||\n" for cui in cuis),
        encoding="utf-8",
    )
    return conso, sty, terms


def document(rng: random.Random, terms: list[str]) -> str:
    parts: list[str] = []
    for _ in range(100):
        roll = rng.random()
        if roll < FILLER_SHARE:
            parts.append(rng.choice(FILLER))
        elif roll < FILLER_SHARE + EDITED_SHARE:
            text = list(rng.choice(terms))
            text[rng.randrange(len(text))] = "x"
            parts.append("".join(text))
        else:
            parts.append(rng.choice(terms))
    return " ".join(parts)


def best(work: Callable[[], int]) -> tuple[float, int]:
    results: list[tuple[float, int]] = []
    for _ in range(ROUNDS):
        started = time.perf_counter()
        groups = work()
        results.append(((time.perf_counter() - started) * 1e3 / DOCUMENTS, groups))
    return min(results)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        files = [write_vocabulary(Path(folder), seed) for seed in (11, 22, 33, 44)]
        vocabularies = [Vocabulary.from_rrf(c, s, lowercase=True) for c, s, _ in files]
        matchers = [Matcher.from_rrf(c, s, lowercase=True) for c, s, _ in files]
    all_terms = [t for _, _, terms in files for t in terms]
    rng = random.Random(5)
    documents = [document(rng, all_terms) for _ in range(DOCUMENTS)]
    print(f"{TERMS} terms per vocabulary, {DOCUMENTS} documents, best of {ROUNDS} rounds")
    print("| sources | one Extractor ms/doc | separate Matchers ms/doc | ratio |")
    print("|---:|---:|---:|---:|")
    for n in (1, 2, 4):
        extractor = Extractor([Source(v, f"v{k}") for k, v in enumerate(vocabularies[:n])])
        separate = matchers[:n]

        def together_work(extractor: Extractor = extractor) -> int:
            return sum(len(extractor.match(d)) for d in documents)

        def apart_work(separate: list[Matcher] = separate) -> int:
            return sum(len(m.match(d)) for d in documents for m in separate)

        together, found = best(together_work)
        apart, expected = best(apart_work)
        assert found == expected
        print(f"| {n} | {together:.3f} | {apart:.3f} | {together / apart:.3f} |")


if __name__ == "__main__":
    main()
