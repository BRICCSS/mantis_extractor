"""Every match on the X1 probe sample, and the candidates for false positives (task M10b, Part A).

    collect   A1: Mantis Extractor over the probe sample at one --threshold; saves each match
    rank      A2-A4: the most frequent matches below similarity 1.0 at the lowest threshold,
              with how many of them the higher thresholds keep, and the shares by similarity

Everything is written under --out (default target/m10b, git-ignored) and stays local:

    matches-j<t>.json.gz  every match: sample position, offsets, CUI, similarity, term,
                          semantic types and the matched string (A1)
    candidates.json, .md  the ranked candidates, with their most frequent matched strings but
                          no context (A2; the task's decision 1 lets the agent read these)
    review.md             the same candidates with short contexts, for the maintainer only (A3)
    shares.json           aggregate counts and shares by similarity band (A4)

Nothing is printed except counts and times: no note text, no matched strings, no identifiers.
Positions are within the probe sample, not CSV row positions.
"""

from __future__ import annotations

import argparse
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import report
import run

OUT = run.ROOT / "target/m10b"
SAMPLE = "probe"
TOP = 30
STRINGS = 5
CONTEXTS = 3
CONTEXT_CHARS = 40
SEED = 20261213
BANDS = (1.0, 0.9, 0.8)  # shares of matches with similarity below each
SHORT_TERM = 4  # characters
LOW_SIMILARITY = 0.8
SHARP_DROP = 0.5  # keeps under half of its 0.7 spans
PROGRESS_SECONDS = 30.0
TIME_LIMIT = 30 * 60

# One saved match: position in the sample, start, end, CUI, similarity, term, categories, string
Match = tuple[int, int, int, str, float, str, list[str], str]


def matches_path(out: Path, threshold: float) -> Path:
    return out / f"matches-j{threshold:g}.json.gz"


def config_for(args: argparse.Namespace) -> dict[str, Any]:
    if not args.mantis_index:
        raise SystemExit("give the Mantis Extractor index (--mantis-index)")
    return {
        "engine": "mantis",
        "base": args.base,
        "index": str(args.mantis_index),
        "threshold": args.threshold,
        "stopwords": run.quickumls_stopwords() if args.stopwords == "quickumls" else [],
        "affinity": None,
        "compat": False,
    }


def note_matches(nlp: Any, text: str, pos: int) -> list[Match]:
    doc = nlp(text)
    return [
        (
            pos,
            e.start_char,
            e.end_char,
            e.label_,
            round(float(e._.similarity), 6),
            str(e._.term),
            list(run.categories(e)),
            text[e.start_char : e.end_char],
        )
        for e in doc.ents
    ]


def collect(
    work: Path, out: Path, config: dict[str, Any], *, time_limit: float = TIME_LIMIT
) -> dict[str, Any]:
    """A1: every match over the probe sample at config's threshold, one note at a time."""
    started = time.perf_counter()
    nlp = run.build_pipeline(config)
    for _ in range(3):
        nlp(run.WARMUP_TEXT)
    built = time.perf_counter()
    files: dict[str, list[Match]] = {}
    notes: dict[str, int] = {}
    errors: Counter[str] = Counter()
    last = time.perf_counter()
    for file in run.FILES:
        sample = run.sample_notes(work, SAMPLE, file)
        found: list[Match] = []
        for pos, (_, text) in enumerate(sample):
            if time.perf_counter() - started > time_limit:
                raise SystemExit(f"time limit of {time_limit:.0f} s reached in {file} at {pos}")
            try:
                found.extend(note_matches(nlp, text, pos))
            except Exception as error:  # counted by type only (R12)
                errors[type(error).__name__] += 1
            if time.perf_counter() - last > PROGRESS_SECONDS:
                last = time.perf_counter()
                print(
                    f"j{config['threshold']:g} {file}: {pos + 1}/{len(sample)} notes, "
                    f"{len(found)} matches, {last - started:.0f} s",
                    file=sys.stderr,
                )
        files[file] = found
        notes[file] = len(sample)
        print(
            f"j{config['threshold']:g} {file}: {len(sample)} notes, {len(found)} matches",
            file=sys.stderr,
        )
    result = {
        "threshold": config["threshold"],
        "sample": SAMPLE,
        "notes": notes,
        "errors": dict(errors),
        "build_seconds": round(built - started, 1),
        "seconds": round(time.perf_counter() - started, 1),
        "files": files,
    }
    run.write_json(matches_path(out, config["threshold"]), result, compress=True)
    return {k: v for k, v in result.items() if k != "files"}


# ---------------------------------------------------------------- ranking


def load(out: Path) -> dict[float, dict[str, Any]]:
    runs: dict[float, dict[str, Any]] = {}
    for path in sorted(out.glob("matches-j*.json.gz")):
        data = run.read_json(path)
        runs[float(data["threshold"])] = data
    if not runs:
        raise SystemExit(f"no matches-j*.json.gz under {out}; run collect first")
    return runs


def quartiles(values: list[float]) -> list[float]:
    if len(values) == 1:
        return [values[0]] * 3
    return [round(q, 4) for q in statistics.quantiles(values, n=4, method="inclusive")]


def shares(runs: dict[float, dict[str, Any]]) -> dict[str, Any]:
    """A4: matches per threshold and file, and at the lowest threshold the share below each band."""
    low = min(runs)
    result: dict[str, Any] = {"thresholds": sorted(runs), "lowest": low, "files": {}}
    for file in run.FILES:
        matches = runs[low]["files"][file]
        entry: dict[str, Any] = {
            "notes": runs[low]["notes"][file],
            "matches": {f"{t:g}": len(runs[t]["files"][file]) for t in sorted(runs)},
        }
        for band in BANDS:
            below = sum(1 for m in matches if m[4] < band)
            entry[f"share_below_{band:g}"] = round(below / len(matches), 4) if matches else 0.0
        result["files"][file] = entry
    return result


def rank(
    runs: dict[float, dict[str, Any]], *, top: int = TOP, names: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    """A2: the most frequent (CUI, term) pairs below similarity 1.0 at the lowest threshold."""
    low = min(runs)
    kept = {
        t: {(file, *m[:4]) for file in run.FILES for m in data["files"][file]}
        for t, data in runs.items()
        if t != low
    }
    groups: dict[tuple[str, str], list[tuple[str, Match]]] = {}
    for file in run.FILES:
        for m in runs[low]["files"][file]:
            if m[4] < 1.0:
                groups.setdefault((m[3], m[5]), []).append((file, m))
    ordered = sorted(groups.items(), key=lambda item: (-len(item[1]), item[0]))[:top]
    candidates: list[dict[str, Any]] = []
    for number, ((cui, term), found) in enumerate(ordered, start=1):
        sims = sorted(m[4] for _, m in found)
        survive = {
            f"{t:g}": sum(1 for file, m in found if (file, *m[:4]) in keys)
            for t, keys in sorted(kept.items())
        }
        strings = Counter(m[7] for _, m in found)
        by_file = Counter(file for file, _ in found)
        candidate: dict[str, Any] = {
            "rank": number,
            "cui": cui,
            "preferred_name": (names or {}).get(cui, ""),
            "term": term,
            "term_chars": len(term),
            "categories": found[0][1][6],
            "count": len(found),
            "by_file": {file: by_file.get(file, 0) for file in run.FILES},
            "similarity_quartiles": quartiles(sims),
            "kept_at": survive,
            "strings": strings.most_common(STRINGS),
        }
        candidate["flags"] = flags(candidate)
        candidates.append(candidate)
    return candidates


def flags(candidate: dict[str, Any]) -> list[str]:
    """Vocabulary-side reasons to suspect a false positive (A2); the strings aren't used."""
    found: list[str] = []
    if candidate["term_chars"] <= SHORT_TERM:
        found.append("short term")
    term = candidate["term"]
    if term.isupper() and len(term) > 1:
        found.append("upper-case term")
    if candidate["similarity_quartiles"][1] < LOW_SIMILARITY:
        found.append("median similarity under 0.8")
    for t in ("0.8", "0.9"):
        kept = candidate["kept_at"].get(t)
        if kept is not None and kept < SHARP_DROP * candidate["count"]:
            found.append(f"under half kept at {t}")
            break
    return found


def candidates_md(candidates: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    """The agent-facing table: matched strings allowed (decision 1), no context."""
    thresholds = [f"{t:g}" for t in summary["thresholds"] if t != summary["lowest"]]
    lines = [
        "# M10b Part A candidates (local only; contains matched MIMIC strings, never commit)",
        "",
        f"Top {len(candidates)} (CUI, term) pairs by frequency among matches below similarity "
        f"1.0 at {summary['lowest']:g}, over the probe sample.",
        "",
        "| # | CUI | Preferred name | Term | Types | Count | Similarity Q1/Q2/Q3 | Kept at "
        + " / ".join(thresholds)
        + " | Flags | Matched strings |",
        "|---|---|---|---|---|---:|---|---|---|---|",
    ]
    for c in candidates:
        kept = " / ".join(str(c["kept_at"][t]) for t in thresholds)
        strings = "; ".join(f"{s!r} {n}" for s, n in c["strings"]).replace("|", "\\|")
        lines.append(
            f"| {c['rank']} | {c['cui']} | {c['preferred_name']} | {c['term']} | "
            f"{','.join(c['categories'])} | {c['count']} | "
            f"{'/'.join(f'{q:.3f}' for q in c['similarity_quartiles'])} | {kept} | "
            f"{', '.join(c['flags'])} | {strings} |"
        )
    return "\n".join(lines) + "\n"


def context(text: str, start: int, end: int) -> str:
    def flat(part: str) -> str:
        return " ".join(part.split())

    before = flat(text[max(0, start - CONTEXT_CHARS) : start])
    after = flat(text[end : end + CONTEXT_CHARS])
    return f"…{before} [[{flat(text[start:end])}]] {after}…"


def review_md(
    work: Path, runs: dict[float, dict[str, Any]], candidates: list[dict[str, Any]]
) -> str:
    """A3: the maintainer's sheet, with up to three contexts per candidate."""
    low = min(runs)
    texts: dict[str, list[tuple[int, str]]] = {
        file: run.sample_notes(work, SAMPLE, file) for file in run.FILES
    }
    lines = [
        "# M10b Part A review sheet (maintainer only; MIMIC text, never commit or share)",
        "",
        "Mark each candidate: false positive, correct or unclear. Pick 2 or 3 examples.",
        "",
    ]
    for c in candidates:
        found: list[tuple[str, Match]] = [
            (file, m)
            for file in run.FILES
            for m in runs[low]["files"][file]
            if m[3] == c["cui"] and m[5] == c["term"] and m[4] < 1.0
        ]
        chooser = random.Random(f"{SEED}-{c['cui']}-{c['term']}")
        picked = chooser.sample(found, min(CONTEXTS, len(found)))
        lines += [
            f"## {c['rank']}. {c['cui']} {c['preferred_name']} (term: {c['term']})",
            "",
            f"Count {c['count']}, kept at {c['kept_at']}, flags: {', '.join(c['flags']) or '-'}",
            "",
            "Strings: " + "; ".join(f"{s!r} ({n})" for s, n in c["strings"]),
            "",
        ]
        lines += [
            f"- {file}, similarity {m[4]:.3f}: {context(texts[file][m[0]][1], m[1], m[2])}"
            for file, m in sorted(picked, key=lambda fm: (fm[0], fm[1][0], fm[1][1]))
        ]
        lines += ["", "Verdict: ", ""]
    return "\n".join(lines)


def rank_all(work: Path, out: Path, umls: Path | None, top: int = TOP) -> dict[str, Any]:
    runs = load(out)
    summary = shares(runs)
    low = min(runs)
    cuis = {m[3] for file in run.FILES for m in runs[low]["files"][file] if m[4] < 1.0}
    names = report.preferred_names(umls, cuis) if umls else {}
    candidates = rank(runs, top=top, names=names)
    run.write_json(out / "shares.json", summary)
    run.write_json(out / "candidates.json", candidates)
    (out / "candidates.md").write_text(candidates_md(candidates, summary), encoding="utf-8")
    (out / "review.md").write_text(review_md(work, runs, candidates), encoding="utf-8")
    print(
        f"ranked {len(candidates)} candidates from thresholds {summary['thresholds']}; "
        f"wrote candidates.md, review.md, shares.json",
        file=sys.stderr,
    )
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("collect", help="A1: every match at one threshold")
    one.add_argument("--threshold", type=float, required=True)
    one.add_argument("--mantis-index", type=Path)
    one.add_argument("--base", choices=("medspacy", "blank"), default="medspacy")
    one.add_argument("--stopwords", choices=("quickumls", "none"), default="quickumls")
    one.add_argument("--time-limit", type=float, default=TIME_LIMIT)
    two = sub.add_parser("rank", help="A2-A4: candidates, review sheet and shares")
    two.add_argument("--umls-dir", type=Path, help="META folder, for preferred names")
    two.add_argument("--top", type=int, default=TOP)
    for each in (one, two):
        each.add_argument("--work", type=Path, default=run.ROOT / "target/x2/mimic")
        each.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if args.command == "collect":
        print(collect(args.work, args.out, config_for(args), time_limit=args.time_limit))
    else:
        rank_all(args.work, args.out, args.umls_dir, args.top)


if __name__ == "__main__":
    main()
