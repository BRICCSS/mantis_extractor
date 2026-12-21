"""Shared by pilot.py, collect.py and measure.py (task X2): reading saved runs and statistics.

Standard library only. Saved runs hold per-document times and, for MIMIC, CSV row positions;
they stay under target/ (git-ignored). Nothing here prints a document's text or identifier.
"""

from __future__ import annotations

import gzip
import json
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261212
THRESHOLDS = (0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00)
REPEATED = (0.70, 0.85, 1.00)
CELLS = ("A", "B", "C")
CELL_NAMES = {
    "A": "MedMentions abstracts",
    "B": "MIMIC-IV radiology reports",
    "C": "MIMIC-IV discharge summaries",
}
MIMIC_FILE = {"B": "radiology", "C": "discharge"}
ENGINES = ("quickumls", "mantis")
BUCKETS = (250, 1_000, 2_500, 5_000)  # spaCy tokens, as X1
MIN_BUCKET = 10


@dataclass
class Doc:
    """One document's measurement in one run: a pairing key, time, length and mentions."""

    key: str
    seconds: float
    tokens: int | None
    mentions: int


def read_json(path: Path) -> Any:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def threshold_name(threshold: float) -> str:
    """As both harnesses write it in run names: 0.7, 0.85, 1."""
    return f"{threshold:g}"


def accuracy_run(path: Path, tokens: Sequence[int] | None = None) -> list[Doc]:
    """A tools/accuracy run: documents in saved order, keyed by position.

    The position is the key, not the PMID, so nothing identifying leaves this function; the
    caller checks that both engines saw the same documents with same_documents().
    """
    run = read_json(path)
    if not run["meta"]["complete"]:
        raise SystemExit(f"{path.name}: the run is incomplete")
    return [
        Doc(
            key=str(i),
            seconds=float(d["seconds"]),
            tokens=tokens[i] if tokens is not None else None,
            mentions=len(d["groups"]),
        )
        for i, d in enumerate(run["documents"])
    ]


def accuracy_pmid_digest(path: Path) -> str:
    """A digest of the run's document order, to check that two runs are paired."""
    import hashlib  # noqa: PLC0415

    run = read_json(path)
    return hashlib.sha256("\n".join(d["pmid"] for d in run["documents"]).encode()).hexdigest()


def mimic_run(folder: Path, file: str) -> list[Doc]:
    """One file's notes from a tools/mimic run, keyed by sample position, time = comp_ns."""
    sessions = read_json(folder / "sessions.json")
    if not sessions or not sessions[-1]["complete"]:
        raise SystemExit(f"{folder.name}: the run is incomplete")
    docs: list[Doc] = []
    for path in sorted((folder / "shards").glob(f"{file}-*.json.gz")):
        shard = read_json(path)
        if sum(shard["errors"].values()):
            raise SystemExit(f"{folder.name}: notes failed: {dict(shard['errors'])}")
        docs.extend(
            Doc(key=str(row), seconds=ns / 1e9, tokens=tokens, mentions=mentions)
            for row, ns, tokens, mentions in zip(
                shard["rows"], shard["comp_ns"], shard["tokens"], shard["mentions"], strict=True
            )
        )
    return docs


def pair(quickumls: list[Doc], mantis: list[Doc]) -> list[tuple[Doc, Doc]]:
    """Each document's two measurements, in QuickUMLS's order; both runs must hold the same keys."""
    by_key = {d.key: d for d in mantis}
    if len(by_key) != len(mantis) or sorted(by_key) != sorted(d.key for d in quickumls):
        raise SystemExit("the two engines' runs don't hold the same documents")
    return [(q, by_key[q.key]) for q in quickumls]


def ratio(pairs: Sequence[tuple[Doc, Doc]]) -> float:
    """The speedup: total QuickUMLS time over total Mantis Extractor time."""
    return math.fsum(q.seconds for q, _ in pairs) / math.fsum(s.seconds for _, s in pairs)


def quantile(sorted_values: Sequence[float], q: float) -> float:
    """Linear interpolation between order statistics (q in 0..1), as numpy's default."""
    if not sorted_values:
        return float("nan")
    position = (len(sorted_values) - 1) * q
    low = math.floor(position)
    high = min(low + 1, len(sorted_values) - 1)
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (position - low)


def median(values: Sequence[float]) -> float:
    return quantile(sorted(values), 0.5)


def subset_ratios(
    pairs: Sequence[tuple[Doc, Doc]], n: int, draws: int, chooser: random.Random
) -> list[float]:
    """Speedups of `draws` random subsets of n documents, without replacement, sorted."""
    q = [p[0].seconds for p in pairs]
    s = [p[1].seconds for p in pairs]
    out = []
    for _ in range(draws):
        chosen = chooser.sample(range(len(pairs)), n)
        out.append(math.fsum(q[i] for i in chosen) / math.fsum(s[i] for i in chosen))
    return sorted(out)


def bootstrap_indices(n: int, draws: int, chooser: random.Random) -> list[list[int]]:
    """`draws` resamples of n documents with replacement (pairs stay together)."""
    return [[chooser.randrange(n) for _ in range(n)] for _ in range(draws)]


def slope(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Least-squares slope of ys on xs."""
    mx = math.fsum(xs) / len(xs)
    my = math.fsum(ys) / len(ys)
    sxx = math.fsum((x - mx) ** 2 for x in xs)
    return math.fsum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sxx


def bucket_of(tokens: int) -> int:
    """Index of the X1 length bucket: <250, 250-1k, 1k-2.5k, 2.5k-5k, >=5k."""
    return sum(1 for edge in BUCKETS if tokens >= edge)


BUCKET_LABELS = ("under 250", "250-1k", "1k-2.5k", "2.5k-5k", "5k and over")


def bucket_label(index: int) -> str:
    return BUCKET_LABELS[index]
