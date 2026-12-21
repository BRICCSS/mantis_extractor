"""Map MedMentions' gold CUIs from UMLS 2017AA to the current release (M7 step 1, D6).

For each distinct gold CUI in an annotation set:

- unchanged: the CUI is in the current MRCONSO (any language);
- merged: MRCUI's synonym (SY) rows lead, possibly through several retired CUIs, to exactly one
  current CUI;
- set aside, with a reason: deleted (DEL, or an SY chain that ends in a deleted CUI), split (SY
  rows lead to several current CUIs), related-only (only RB, RN or RO rows), cycle (SY rows
  that loop without reaching a current CUI), or not-found (no MRCUI row at all).

For st21pv, every kept CUI's current semantic types (MRSTY) must include one of the 21 st21pv
types or a descendant of one; otherwise it is set aside as type-changed. A type is a descendant
if its tree number (MRSTY's STN) equals a root's or extends it by a dot: A1.2 covers A1.2.1 but
not A1.21. The 21 types and 18 sources are read from the st21pv ReadMe that fetch.py downloads,
and the expanded type list is computed from the release at run time and written only under
--out (git-ignored).

Writes under --out: gold-full.json.gz and gold-st21pv.json.gz (every mention with its mapped CUI,
or null and the reason), st21pv-semtypes.json, st21pv-sources.json and mapping-summary.json
(aggregate counts). Prints the counts as Markdown. Exits with status 2 if more than --limit of
the st21pv mentions are set aside, so the run stops for review.

    python tools/accuracy/map_cuis.py --meta <folder with MRCONSO, MRCUI, MRSTY> [--out <dir>]

--meta defaults to $MANTIS_EXTRACTOR_UMLS_DIR. Standard library only.
"""

import argparse
import gzip
import json
import os
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MEDMENTIONS = ROOT / "tools/medmentions/data"
SETS = ("full", "st21pv")
KEPT = ("unchanged", "merged")
SET_ASIDE = ("deleted", "split", "related-only", "cycle", "not-found", "type-changed")
RELATED = {"RB", "RN", "RO"}

sys.path.insert(0, str(ROOT / "tools/medmentions"))
from pubtator import Document, read  # noqa: E402


@dataclass(frozen=True)
class Outcome:
    """Where one gold CUI ends up: status is one of KEPT or SET_ASIDE; cui is the current CUI."""

    status: str
    cui: str | None


def rrf_rows(path: Path, fields: int) -> Iterator[list[str]]:
    """The first `fields` columns of each row of a pipe-delimited RRF table."""
    with path.open(encoding="utf-8") as table:
        for line in table:
            yield line.split("|", fields)[:fields]


def read_current_cuis(mrconso: Path) -> set[str]:
    """Every CUI in MRCONSO, in any language."""
    return {row[0] for row in rrf_rows(mrconso, 1)}


def read_mrcui(mrcui: Path) -> dict[str, list[tuple[str, str]]]:
    """Retired CUI -> its (REL, CUI2) rows, in file order. CUI2 is empty for deletions."""
    history: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for row in rrf_rows(mrcui, 6):
        history[row[0]].append((row[2], row[5]))
    return dict(history)


def read_mrsty(mrsty: Path, cuis: set[str]) -> tuple[dict[str, str], dict[str, set[str]]]:
    """Each type's tree number, and the current types of the given CUIs."""
    tree: dict[str, str] = {}
    types: dict[str, set[str]] = defaultdict(set)
    for cui, tui, stn in rrf_rows(mrsty, 3):
        tree.setdefault(tui, stn)
        if cui in cuis:
            types[cui].add(tui)
    return tree, dict(types)


def descendant_types(roots: Iterable[str], tree: dict[str, str]) -> set[str]:
    """The roots and every type whose tree number extends a root's as a path."""
    stems = [tree[root] for root in roots if root in tree]
    return {
        tui for tui, stn in tree.items() if any(stn == s or stn.startswith(s + ".") for s in stems)
    }


class Mapper:
    """Classifies retired CUIs by following MRCUI forward. Results are cached."""

    def __init__(self, current: set[str], history: dict[str, list[tuple[str, str]]]) -> None:
        self.current = current
        self.history = history
        self._cache: dict[str, Outcome] = {}

    def _follow(self, cui: str, path: set[str]) -> tuple[set[str], bool, bool]:
        """Current CUIs reachable through SY rows; whether a loop or a deletion was met."""
        found: set[str] = set()
        loop = deleted = False
        path.add(cui)
        for rel, target in self.history.get(cui, []):
            if rel == "DEL":
                deleted = True
            if rel != "SY" or not target:
                continue
            if target in self.current:
                found.add(target)
            elif target in path:
                loop = True
            else:
                more, more_loop, more_deleted = self._follow(target, path)
                found |= more
                loop |= more_loop
                deleted |= more_deleted
        path.discard(cui)
        return found, loop, deleted

    def classify(self, cui: str) -> Outcome:
        if cui in self._cache:
            return self._cache[cui]
        outcome = self._classify(cui)
        self._cache[cui] = outcome
        return outcome

    def _classify(self, cui: str) -> Outcome:  # noqa: PLR0911 - one return per outcome
        if cui in self.current:
            return Outcome("unchanged", cui)
        rows = self.history.get(cui)
        if not rows:
            return Outcome("not-found", None)
        found, loop, deleted = self._follow(cui, set())
        if len(found) == 1:
            return Outcome("merged", next(iter(found)))
        if found:
            return Outcome("split", None)
        if loop:
            return Outcome("cycle", None)
        if deleted:
            return Outcome("deleted", None)
        rels = {rel for rel, _ in rows}
        if rels and rels <= RELATED:
            return Outcome("related-only", None)
        return Outcome("not-found", None)


def check_types(outcome: Outcome, types: dict[str, set[str]], accepted: set[str]) -> Outcome:
    """Set aside a kept CUI none of whose current types is accepted."""
    if outcome.cui is None or types.get(outcome.cui, set()) & accepted:
        return outcome
    return Outcome("type-changed", None)


def gold_cui(raw: str) -> str:
    """st21pv writes "UMLS:C9000001"; full writes the bare CUI."""
    return raw.removeprefix("UMLS:")


def st21pv_readme(path: Path) -> tuple[list[str], list[str]]:
    """The 21 semantic types and the source vocabularies the st21pv ReadMe lists."""
    text = path.read_text(encoding="utf-8")
    types = re.findall(r"^\*\s+(T\d{3}):", text, flags=re.MULTILINE)
    sources = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) == 2 and re.fullmatch(r"[A-Z][A-Z0-9_]+", cells[0]):  # noqa: PLR2004
            sources.append(cells[0])
    return types, sources


def map_documents(
    docs: list[Document], outcome_of: dict[str, Outcome]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Mapped gold per document, and counts of distinct CUIs and mentions per status."""
    mapped = []
    mentions: Counter[str] = Counter()
    for doc in docs:
        rows = []
        for m in doc.mentions:
            outcome = outcome_of[gold_cui(m.cui)]
            mentions[outcome.status] += 1
            status = outcome.status if outcome.cui is None else None
            rows.append([m.start, m.end, outcome.cui, status])
        mapped.append({"pmid": doc.pmid, "mentions": rows})
    cuis = Counter(o.status for o in outcome_of.values())
    total = sum(mentions.values())
    aside = sum(mentions[s] for s in SET_ASIDE)
    summary = {
        "documents": len(docs),
        "mentions": total,
        "distinct_cuis": len(outcome_of),
        "cuis_by_status": {s: cuis[s] for s in KEPT + SET_ASIDE},
        "mentions_by_status": {s: mentions[s] for s in KEPT + SET_ASIDE},
        "mentions_set_aside": aside,
        "share_set_aside": aside / total if total else 0.0,
    }
    return mapped, summary


def report(summaries: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| Status | " + " | ".join(f"{s} CUIs | {s} mentions" for s in summaries) + " |",
        "|---|" + "---:|---:|" * len(summaries),
    ]
    for status in KEPT + SET_ASIDE:
        cells = [
            f"{x['cuis_by_status'][status]:,} | {x['mentions_by_status'][status]:,}"
            for x in summaries.values()
        ]
        lines.append(f"| {status} | " + " | ".join(cells) + " |")
    cells = [f"{x['distinct_cuis']:,} | {x['mentions']:,}" for x in summaries.values()]
    lines.append("| total | " + " | ".join(cells) + " |")
    lines.append("")
    for name, x in summaries.items():
        lines.append(
            f"- {name}: {x['mentions_set_aside']:,} of {x['mentions']:,} mentions set aside "
            f"({x['share_set_aside']:.2%})"
        )
    return "\n".join(lines)


def write_gz(path: Path, value: Any) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as out:
        json.dump(value, out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meta", type=Path, default=os.environ.get("MANTIS_EXTRACTOR_UMLS_DIR"))
    parser.add_argument("--medmentions", type=Path, default=MEDMENTIONS)
    parser.add_argument("--out", type=Path, default=HERE / "data")
    parser.add_argument("--limit", type=float, default=0.05, help="st21pv share to stop at")
    args = parser.parse_args()
    if args.meta is None:
        parser.error("give --meta or set MANTIS_EXTRACTOR_UMLS_DIR")
    args.out.mkdir(parents=True, exist_ok=True)

    roots, sources = st21pv_readme(args.medmentions / "st21pv/ReadMe.md")
    docs = {s: read(args.medmentions / s / "data/corpus_pubtator.txt") for s in SETS}
    gold_types = {t for d in docs["st21pv"] for m in d.mentions for t in m.types}
    if set(roots) != gold_types or len(roots) != 21:  # noqa: PLR2004
        raise SystemExit("the ReadMe's types differ from the types in the st21pv gold")
    print(f"st21pv: {len(roots)} types and {len(sources)} sources in the ReadMe", file=sys.stderr)

    print("reading MRCONSO", file=sys.stderr)
    current = read_current_cuis(args.meta / "MRCONSO.RRF")
    print("reading MRCUI", file=sys.stderr)
    mapper = Mapper(current, read_mrcui(args.meta / "MRCUI.RRF"))
    distinct = {
        s: dict.fromkeys(gold_cui(m.cui) for d in docs[s] for m in d.mentions) for s in SETS
    }
    first = {s: {c: mapper.classify(c) for c in distinct[s]} for s in SETS}
    kept = {o.cui for s in SETS for o in first[s].values() if o.cui}
    print("reading MRSTY", file=sys.stderr)
    tree, types = read_mrsty(args.meta / "MRSTY.RRF", kept)
    missing_roots = sorted(set(roots) - tree.keys())
    if missing_roots:
        raise SystemExit(f"{len(missing_roots)} of the 21 types have no row in MRSTY")
    accepted = descendant_types(roots, tree)
    first["st21pv"] = {c: check_types(o, types, accepted) for c, o in first["st21pv"].items()}

    summaries = {}
    for s in SETS:
        mapped, summaries[s] = map_documents(docs[s], first[s])
        write_gz(args.out / f"gold-{s}.json.gz", {"set": s, "documents": mapped})
    present = sorted(set(sources) & sab_names(args.meta / "MRSAB.RRF"))
    (args.out / "st21pv-semtypes.json").write_text(json.dumps(sorted(accepted)), encoding="utf-8")
    (args.out / "st21pv-sources.json").write_text(
        json.dumps({"listed": sources, "current": present}), encoding="utf-8"
    )
    summaries_out = {
        "release_dir": str(args.meta),
        "accepted_types": len(accepted),
        "sources_listed": len(sources),
        "sources_missing": len(sources) - len(present),
        "sets": summaries,
    }
    (args.out / "mapping-summary.json").write_text(
        json.dumps(summaries_out, indent=2), encoding="utf-8"
    )
    print(report(summaries))
    print(
        f"\nst21pv filter: the 21 types and their descendants, {len(accepted)} types. "
        f"Sources: {len(present)} of the {len(sources)} listed are in this release; missing: "
        + (", ".join(sorted(set(sources) - set(present))) or "none")
    )
    share = summaries["st21pv"]["share_set_aside"]
    if share > args.limit:
        print(f"STOP: {share:.2%} of st21pv mentions set aside, over {args.limit:.0%}")
        sys.exit(2)


def sab_names(mrsab: Path) -> set[str]:
    """Root source abbreviations (RSAB) of the current versions in MRSAB."""
    return {row[3] for row in rrf_rows(mrsab, 22) if row[21] == "Y"}


if __name__ == "__main__":
    main()
