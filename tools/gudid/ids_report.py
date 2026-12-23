"""Aggregate results of GUDID's identifiers, model and catalog numbers on MIMIC-IV-Note (task X11).

Reads the work folder of one `tools/mimic/run.py full` run with three sources (ids, models and
catalog), splits its counts by source from their source:concept keys, filters short numbers and
placeholders out of the model and catalog matches afterwards, and writes x11-mimic.json and
x11-mimic.md. A concept is listed only if it matched in at least MIN_NOTES distinct notes over
both files, after the filter; totals count every match.

Nothing here reads note text. The results hold no MIMIC identifiers, per-note data or local
paths; `check` fails if they do.

    python tools/gudid/ids_report.py write --work target/gudid-mimic --build target/gudid \
        --gudid tools/gudid/data --wheel <wheel> --release <name> --downloaded <date> \
        --machine "<cpu, RAM, Windows>" --commit <the run's commit>
    python tools/gudid/ids_report.py check

Standard library only (run.py's shard reader is imported from tools/mimic). Run it in the
pipeline's environment to record its spaCy and medspaCy versions.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = HERE / "results"
sys.path.insert(0, str(ROOT / "tools/mimic"))
sys.path.insert(0, str(HERE))

import gmdn_report  # noqa: E402 - sha256_file, versions, keys and the local-path pattern
import run  # noqa: E402 - tools/mimic/run.py: load_shards and the run's file names

MIN_NOTES = 10
TABLE_ROWS = 50  # maintainer, 2026-12-22: the tables list the top 50 per source
FILES = run.FILES
NAME = "x11-mimic"
SOURCES = ("ids", "models", "catalog")
NUMBERS = ("models", "catalog")  # the sources the filters apply to
X10 = RESULTS / "x10-mimic.json"
ID_COLUMNS = (
    "primary_di",
    "brand_name",
    "company",
    "id_types",
    "agency",
    "notes",
    "mentions",
    "notes_discharge",
    "notes_radiology",
)
NUMBER_COLUMNS = (
    "value",
    "companies",
    "company_names",
    "notes",
    "mentions",
    "notes_discharge",
    "notes_radiology",
)
# Values that say there is no number. Compared lowercased, without anything but letters and
# digits, so N/A, n.a. and NA are one placeholder (question 1's second, named filter).
PLACEHOLDERS = frozenset({"na", "none", "unknown", "notapplicable"})
# The commands as run, with local paths as placeholders ($MIMIC, $GUDID, $WHEEL, $CLI).
COMMANDS = (
    "cargo build --release --bin mantis-extractor",
    "uv run --no-sync maturin build --release --locked",
    "python -m pip install --no-deps --force-reinstall $WHEEL  # in mantis-compare-p6",
    "cp $GUDID/identifiers.txt $GUDID/device.txt tools/gudid/data/",
    "python tools/gudid/split_device.py tools/gudid/data/device.txt tools/gudid/data",
    *(
        f"python tools/retrieval-eval/measure_command.py --label x11-{source}-build "
        f"--out target/gudid/build-{source}.json --stdout target/gudid/build-{source}.log -- "
        f"$CLI build --mapping tools/gudid/mappings/{mapping}.toml "
        f"--output target/gudid/{mapping}.mantis --source-name {source} --lowercase"
        for source, mapping in zip(SOURCES, ("identifiers", "models", "catalog"), strict=True)
    ),
    "cp target/mimic/inputs.json target/gudid-mimic/inputs.json  # X1's counts and hashes, "
    "rechecked",
    "python tools/mimic/run.py full --mimic-dir $MIMIC --work target/gudid-mimic "
    "--mantis-index ids=target/gudid/identifiers.mantis "
    "--mantis-index models=target/gudid/models.mantis "
    "--mantis-index catalog=target/gudid/catalog.mantis "
    "--threshold 1.0 --ignore-syntax --workers 24 --estimate 1200",
    "python tools/gudid/ids_report.py write --work target/gudid-mimic --build target/gudid "
    "--gudid tools/gudid/data --wheel $WHEEL --release <release> --downloaded <date> "
    "--machine <machine> --commit <the run's commit>",
    "python tools/gudid/ids_report.py check",
)
FORBIDDEN_KEY = re.compile(gmdn_report.FORBIDDEN_KEY.pattern[:-2] + r"|labels|positions)$", re.I)


# ---------------------------------------------------------------- the filters


def short_number(value: str) -> bool:
    """Digits and punctuation only, with at most 4 digits: 1000, 1.0 and 2-1, not 12345 or A12."""
    return not any(c.isalpha() for c in value) and sum(c.isdigit() for c in value) <= 4  # noqa: PLR2004


def placeholder(value: str) -> bool:
    """A value that says there is no number, such as N/A or NA."""
    return "".join(c for c in value.lower() if c.isalnum()) in PLACEHOLDERS


def no_digit(value: str) -> bool:
    """A value without a digit, such as AND, Left or WBC: a word, not a number (Part B)."""
    return not any(c.isdigit() for c in value)


FILTERS: dict[str, Callable[[str], bool]] = {
    "short_number": short_number,
    "placeholder": placeholder,
    "no_digit": no_digit,
}
# Totals are given after each of these, cumulatively: the number filters of decision 4 and
# question 1, then the digit rule the maintainer added after seeing the first tables.
STAGES = {"number_filters": ("short_number", "placeholder"), "all_filters": tuple(FILTERS)}


def dropped_by(value: str) -> str | None:
    """The first filter that drops a value, or None if every filter keeps it."""
    return next((name for name, drops in FILTERS.items() if drops(value)), None)


# ---------------------------------------------------------------- splitting and counting


def split_key(key: str) -> tuple[str, str]:
    """(source, concept) of a source:concept key. Concepts may hold colons; sources can't."""
    source, _, concept = key.partition(":")
    return source, concept


def totals(
    records: dict[str, dict[str, Any]], source: str, keep: Callable[[str], bool] | None = None
) -> dict[str, dict[str, int]]:
    """Per file and over both: notes, notes with a match, mentions and distinct concepts of one
    source, counting only the concepts `keep` accepts (every one if keep is None)."""

    def wanted(key: str) -> bool:
        mine, concept = split_key(key)
        return mine == source and (keep is None or keep(concept))

    found: dict[str, dict[str, int]] = {}
    seen: set[str] = set()
    for file in FILES:
        record = records.get(file)
        if record is None:
            continue
        concepts = {key for key, count in record["cui_mentions"].items() if count and wanted(key)}
        seen |= concepts
        found[file] = {
            "notes": len(record["pos"]),
            "notes_with_a_match": sum(
                1 for labels in record["labels"] if any(wanted(key) for key in labels)
            ),
            "mentions": sum(record["cui_mentions"][key] for key in concepts),
            "distinct_concepts": len(concepts),
        }
    found["all"] = {
        name: sum(found[file][name] for file in found)
        for name in ("notes", "notes_with_a_match", "mentions")
    }
    found["all"]["distinct_concepts"] = len(seen)
    return found


def notes_by_agency(records: dict[str, dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Notes with an identifier match, per file and over both, by the matched device's agency."""
    agencies: dict[str, list[str]] = {}
    for record in records.values():
        for key, found in record["cui_sty"].items():
            if split_key(key)[0] == "ids":
                agencies.setdefault(key, category(found, "agency:").split(","))
    result: dict[str, dict[str, int]] = {}
    for file in FILES:
        record = records.get(file)
        if record is None:
            continue
        counted: Counter[str] = Counter()
        for labels in record["labels"]:
            counted.update({a for key in labels if key in agencies for a in agencies[key] if a})
        result[file] = dict(sorted(counted.items()))
    every: Counter[str] = Counter()
    for counted in result.values():
        every.update(counted)
    result["all"] = dict(sorted(every.items()))
    return result


def category(found: Iterable[str], prefix: str) -> str:
    return ",".join(sorted(v.removeprefix(prefix) for v in found if v.startswith(prefix)))


def kept_by(decided: dict[str, str | None], applied: Iterable[str]) -> Callable[[str], bool]:
    """Whether a concept passed the applied filters, from what they decided for it."""
    applied = frozenset(applied)
    return lambda concept: decided[concept] not in applied


def filtered(records: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The filters on the model and catalog matches: what they dropped, the totals after each
    stage, and how long it took, over every match of the run."""
    started = time.perf_counter()
    result: dict[str, Any] = {}
    for source in NUMBERS:
        drops: dict[str, Counter[str]] = {name: Counter() for name in FILTERS}
        decided: dict[str, str | None] = {}
        for record in records.values():
            for key, count in record["cui_mentions"].items():
                mine, concept = split_key(key)
                if mine != source:
                    continue
                if concept not in decided:
                    decided[concept] = dropped_by(concept)
                reason = decided[concept]
                if reason is not None:
                    drops[reason]["mentions"] += count
        for reason in decided.values():
            if reason is not None:
                drops[reason]["concepts"] += 1
        result[source] = {
            "dropped": {
                name: {"concepts": c["concepts"], "mentions": c["mentions"]}
                for name, c in drops.items()
            },
            "stages": {
                stage: totals(records, source, keep=kept_by(decided, applied))
                for stage, applied in STAGES.items()
            },
        }
    result["seconds"] = round(time.perf_counter() - started, 3)
    return result


def table(
    records: dict[str, dict[str, Any]],
    source: str,
    devices: dict[str, tuple[str, str]],
    minimum: int = MIN_NOTES,
    limit: int = TABLE_ROWS,
) -> dict[str, Any]:
    """The first `limit` concepts of one source with at least `minimum` notes over both files,
    after the filters for model and catalog numbers, sorted by notes and then by value."""
    mentions: Counter[str] = Counter()
    notes: Counter[str] = Counter()
    per_file: dict[str, Counter[str]] = {file: Counter() for file in FILES}
    found: dict[str, list[str]] = {}
    for file, record in records.items():
        for key, count in record["cui_mentions"].items():
            mine, concept = split_key(key)
            if mine == source and (source not in NUMBERS or dropped_by(concept) is None):
                mentions[concept] += count
                notes[concept] += record["cui_notes"][key]
                per_file[file][concept] += record["cui_notes"][key]
                found.setdefault(concept, list(record["cui_sty"].get(key, [])))
    kept = sorted((c for c, n in notes.items() if n >= minimum), key=lambda c: (-notes[c], c))
    rows: list[dict[str, Any]] = []
    for concept in kept[:limit]:
        counts = {
            "notes": notes[concept],
            "mentions": mentions[concept],
            "notes_discharge": per_file["discharge"][concept],
            "notes_radiology": per_file["radiology"][concept],
        }
        if source == "ids":
            brand, company = devices.get(concept, ("", ""))
            rows.append(
                {
                    "primary_di": concept,
                    "brand_name": brand,
                    "company": company,
                    "id_types": category(found[concept], "type:"),
                    "agency": category(found[concept], "agency:"),
                    **counts,
                }
            )
        else:
            companies = sorted(v.removeprefix("company:") for v in found[concept])
            rows.append(
                {
                    "value": concept,
                    "companies": len(companies),
                    "company_names": companies[:3],
                    **counts,
                }
            )
    left_out = [c for c in notes if notes[c] < minimum]
    return {
        "minimum_notes": minimum,
        "left_out": {"concepts": len(left_out), "mentions": sum(mentions[c] for c in left_out)},
        "table_rows": limit,
        "at_minimum": len(kept),
        "not_listed": {
            "concepts": len(kept[limit:]),
            "mentions": sum(mentions[c] for c in kept[limit:]),
        },
        "table": rows,
    }


def device_names(path: Path, wanted: Iterable[str]) -> dict[str, tuple[str, str]]:
    """PrimaryDI -> (brandName, companyName) from device.txt, for the wanted devices only."""
    wanted = set(wanted)
    names: dict[str, tuple[str, str]] = {}
    if not wanted:
        return names
    with path.open(encoding="utf-8", newline="") as handle:
        header = handle.readline().rstrip("\r\n").split("|")
        di, brand, company = (header.index(c) for c in ("PrimaryDI", "brandName", "companyName"))
        for line in handle:
            fields = line.rstrip("\r\n").split("|")
            if fields[di] in wanted:
                names[fields[di]] = (fields[brand], fields[company])
    return names


# ---------------------------------------------------------------- timing and provenance


def find_run(work: Path) -> Path:
    """The one full run in the work folder that has several sources."""
    found = [
        config.parent
        for config in sorted((work / "runs").glob("full-*/config.json"))
        if json.loads(config.read_text(encoding="utf-8")).get("sources")
    ]
    if len(found) != 1:
        raise SystemExit(
            f"expected one full run with several sources in {work}, found {len(found)}"
        )
    return found[0]


def timing(run_dir: Path, build: Path, records: dict[str, dict[str, Any]]) -> dict[str, Any]:
    sessions = json.loads((run_dir / "sessions.json").read_text(encoding="utf-8"))
    if len(sessions) != 1 or not sessions[0]["complete"]:
        raise SystemExit("expected one complete session in sessions.json")
    session = sessions[0]
    notes = sum(len(record["pos"]) for record in records.values())
    per_file = {}
    for file, record in records.items():
        worker_ns = sum(record["tok_ns"]) + sum(record["comp_ns"])
        per_file[file] = {
            "notes": len(record["pos"]),
            "characters": sum(record["chars"]),
            "worker_seconds": round(worker_ns / 1e9, 1),
            "tokenizer_share": round(sum(record["tok_ns"]) / worker_ns, 3) if worker_ns else None,
        }
    builds = {}
    for source in SOURCES:
        measured = json.loads((build / f"build-{source}.json").read_text(encoding="utf-8"))
        built = json.loads((build / f"build-{source}.log").read_text(encoding="utf-8"))
        builds[source] = {
            "wall_seconds": measured["seconds"],
            "peak_private_mib": measured["peak_private_mib"],
            "peak_working_set_mib": measured["peak_working_set_mib"],
            "index_bytes": built["file_size"],
            "concepts": built["concept_count"],
            "terms": built["term_count"],
            "lowercase": built["lowercase"],
            "prefix_filter": built["prefix_filter"],
        }
    x10 = json.loads(X10.read_text(encoding="utf-8"))["timing"]["run"] if X10.exists() else None
    return {
        "builds": builds,
        "run": {
            "workers": session["workers"],
            "logical_cpus": session["logical_cpus"],
            "wall_seconds": round(session["wall_seconds"], 1),
            "first_result_seconds": round(session["first_result_seconds"], 1),
            "main_process_read_seconds": round(session["read_seconds"], 1),
            "worker_cpu_seconds": round(session["worker_cpu_seconds"], 1),
            "notes_per_second": round(notes / session["wall_seconds"], 1),
            "max_total_private_mib": round(session["memory_mib"]["max_total_private_sampled"], 1),
            "started_utc": session["started_utc"],
            "per_file": per_file,
        },
        "x10_one_source": None
        if x10 is None
        else {"wall_seconds": x10["wall_seconds"], "workers": x10["workers"]},
    }


def git_commit(commit: str | None = None) -> dict[str, Any]:
    """The commit the run used (HEAD if not given), and whether the paths that decide the
    matches are unchanged between it and the working tree."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, check=True, text=True
        ).stdout.strip()

    # What decides the matches and their timing; the report scripts themselves don't.
    watched = ["crates", "python", "tools/mimic", "Cargo.toml", "Cargo.lock"]
    watched += ["pyproject.toml", "uv.lock", "tools/gudid/mappings", "tools/gudid/split_device.py"]
    full = git("rev-parse", commit or "HEAD")
    changed = git("diff", "--name-only", full, "--", *watched)
    untracked = git("ls-files", "--others", "--exclude-standard", "--", *watched)
    return {"commit": full, "clean": not changed and not untracked}


# ---------------------------------------------------------------- writing


def summarize(
    records: dict[str, dict[str, Any]], devices: Callable[[Iterable[str]], dict[str, Any]]
) -> dict[str, Any]:
    """Raw totals, the filters and the tables, per source. devices gives brand and company
    names for the identifiers listed."""
    after = filtered(records)
    per_source: dict[str, Any] = {}
    for source in SOURCES:
        listed = table(records, source, {})
        if source == "ids":
            names = devices(row["primary_di"] for row in listed["table"])
            listed = table(records, source, names)
        per_source[source] = {
            "raw": totals(records, source),
            **(
                {
                    "after_number_filters": after[source]["stages"]["number_filters"],
                    "filtered": after[source]["stages"]["all_filters"],
                    "dropped": after[source]["dropped"],
                }
                if source in NUMBERS
                else {"notes_by_agency": notes_by_agency(records)}
            ),
            **listed,
        }
    return {"filter_seconds": after["seconds"], "sources": per_source}


def write(args: argparse.Namespace) -> dict[str, Any]:
    run_dir = find_run(args.work)
    records = run.load_shards(run_dir)
    config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    inputs = json.loads((args.work / "inputs.json").read_text(encoding="utf-8"))
    device = args.gudid / "device.txt"
    result: dict[str, Any] = {
        "task": "X11 part B",
        "date": time.strftime("%Y-%m-%d"),
        "settings": {
            "threshold": config["threshold"],
            "sources": list(config["sources"]),
            "pipeline": "medspacy.load() without PyRuSH, target matcher and context",
            "component": run.SETTINGS | {"threshold": config["threshold"]},
            "result_type": "group",
            "cross_source": None,
            "stopwords": config["stopword_count"],
            "best_match": True,
            "ignore_syntax": bool(config.get("ignore_syntax")),
            "filters": {
                "short_number": "digits and punctuation only, with at most 4 digits",
                "placeholder": "lowercased letters and digits in "
                + ", ".join(sorted(PLACEHOLDERS)),
                "no_digit": "no digit at all",
            },
        },
        "timing": timing(run_dir, args.build, records),
    }
    result |= summarize(records, lambda wanted: device_names(device, wanted))
    result["what_a_match_means"] = what_a_match_means(result["settings"]["ignore_syntax"])
    result["provenance"] = {
        **git_commit(args.commit),
        "wheel": args.wheel.name,
        "wheel_sha256": gmdn_report.sha256_file(args.wheel),
        "gudid_release": args.release,
        "gudid_downloaded": args.downloaded,
        "identifiers_sha256": gmdn_report.sha256_file(args.gudid / "identifiers.txt"),
        "device_sha256": gmdn_report.sha256_file(device),
        "mimic": {
            file: {"notes": inputs[file]["rows"], "sha256": inputs[file]["sha256"]}
            for file in FILES
        },
        "versions": gmdn_report.versions(),
        "machine": args.machine,
        "commands": list(COMMANDS),
    }
    result["for_the_paper"] = for_the_paper(result)
    result["attribution"] = (
        "GUDID data from AccessGUDID (https://accessgudid.nlm.nih.gov), by NLM and FDA. These "
        "results use publicly available data from NLM; NLM is not responsible for them."
    )
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{NAME}.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (args.out / f"{NAME}.md").write_text(markdown(result), encoding="utf-8")
    problems = check(args.out)
    if problems:
        raise SystemExit("\n".join(problems))
    return result


def what_a_match_means(ignore_syntax: bool) -> list[str]:
    """What the run can and can't find, from the pipeline check in Part A (section 4)."""
    if ignore_syntax:
        rules = [
            "Every window of up to 5 tokens is a candidate (`ignore_syntax`), so a value that "
            "is one number token, such as a 14-digit GS1 ID or `12345`, can match, and so can "
            "values with slashes (`AB/12`).",
        ]
    else:
        rules = [
            "QuickUMLS's span rules apply (reference §5a): a span can't start at a number "
            "token unless it has more than one token, so a value that is a single number token "
            "can't match except as a note's last token. That covers every 14-digit GS1 ID, and "
            "model or catalog numbers such as `12345` or `010.7179`. **No GS1 match here doesn't "
            "mean no GS1 ID in the notes.**",
            "A slash ends a span (only dashes are allowed inside one), so values such as `AB/12` "
            "can't match.",
        ]
    return [
        *rules,
        "Matching is exact and ignores case: the indexes are lowercased.",
        "A GS1 ID matches alone, after `(01)` and inside `(01)…(17)…` barcode text, because "
        "the tokenizer splits the brackets off. A 12-digit UPC form isn't in the index "
        "(decision 3).",
        "A HIBCC ID matches with or without the `+` a barcode prints, and when followed by "
        "`/` and more characters.",
        "Hyphens and dots inside a value are fine (`VX-5076-52`, `QX.4417`).",
        "A value of more than 5 tokens, such as `AA-1-BB-2-CC-3-DD` (13 tokens), can't match "
        "whole at window 5.",
    ]


def for_the_paper(result: dict[str, Any]) -> list[str]:
    """Points the paper can make from this run (decision 9 and section 5)."""
    r = result["timing"]["run"]
    builds = result["timing"]["builds"]
    sources = result["sources"]
    terms = sum(b["terms"] for b in builds.values())
    notes = sources["ids"]["raw"]["all"]["notes"]
    x10 = result["timing"]["x10_one_source"]
    compared = (
        f" X10 matched one vocabulary, GMDN's device names, in {x10['wall_seconds'] / 60:.1f} "
        "minutes on the same machine."
        if x10
        else ""
    )
    ids = sources["ids"]["raw"]["all"]
    by_agency = sources["ids"]["notes_by_agency"]["all"]
    agencies = ", ".join(f"{a} {n:,}" for a, n in by_agency.items()) or "none"

    def shares(stage: str) -> str:
        parts: list[str] = []
        for s in NUMBERS:
            row = sources[s][stage]["all"]
            parts.append(f"{s} {row['notes_with_a_match'] / row['notes']:.1%}")
        return ", ".join(parts)

    raw = {s: sources[s]["raw"]["all"]["mentions"] for s in NUMBERS}
    kept = {s: sources[s]["filtered"]["all"]["mentions"] for s in NUMBERS}
    removed = ", ".join(
        f"{s} {1 - kept[s] / raw[s]:.1%} of {raw[s]:,}" if raw[s] else f"{s} none" for s in NUMBERS
    )
    top = {s: ", ".join(f"`{row['value']}`" for row in sources[s]["table"][:5]) for s in NUMBERS}
    return [
        "**A worked example of several sources.** Three vocabularies from one GUDID release, "
        f"{terms:,} terms together, with different concept schemes (a device per `PrimaryDI` for "
        "the identifiers, a value per model or catalog number) and their own categories (ID type "
        f"and agency, companies), matched in one pass over all {notes:,} MIMIC-IV notes in "
        f"{r['wall_seconds'] / 60:.1f} minutes with {r['workers']} workers: every note is "
        f"tokenized once, for all three.{compared} The output keeps the sources apart: each "
        "match carries its source's name, and its `qualified_id` is `source:concept_id`. Each "
        "source finds what it would find alone (a test in `tools/mimic/tests` checks this), and a "
        "value that two sources match on the same span, such as a number that is both a model "
        "and a catalog number, counts for both.",
        identifiers(ids, notes, builds["ids"]["terms"], agencies, result["settings"]),
        "**A model or catalog number alone doesn't identify a device in clinical text.** "
        "Matched exactly, ignoring case, they are found in most notes: share of notes with a "
        f"match, raw: {shares('raw')}. Many are ordinary words that companies registered as "
        "numbers, such as `AND`, `Left` and `Normal`; after dropping short numbers and "
        f"placeholders: {shares('after_number_filters')}. Requiring a digit leaves "
        f"{shares('filtered')}, and the most frequent remaining values are clinical shorthand "
        f"rather than devices (models: {top['models']}; catalog: {top['catalog']}). A number "
        "would need context, such as a company or brand name nearby, to count as a device.",
        "**Cleaning up after matching is practical.** Every value was indexed, short numbers, "
        "placeholders and words included, and filtered after matching. The three filters "
        f"removed these shares of the mentions: {removed}. Applying them and recounting every "
        f"stage over every match of the run took {result['filter_seconds']:g} s. The digit "
        "rule was added after the first tables were seen, without rebuilding an index or "
        "rerunning the match: a researcher can match everything once and try cleaning rules "
        "afterwards, rather than deciding before the build what to leave out.",
    ]


def identifiers(
    ids: dict[str, int], notes: int, terms: int, agencies: str, settings: dict[str, Any]
) -> str:
    """The paper's point on device identifiers, worded for a zero result too."""
    found = ids["notes_with_a_match"]
    rules = (
        ", with the span rules off so that a 14-digit GS1 ID can match"
        if settings["ignore_syntax"]
        else ""
    )
    if not found:
        return (
            "**No MIMIC-IV note contains a GUDID device identifier.** None of the "
            f"{terms:,} identifiers in the release appears, as published, in any of the "
            f"{notes:,} notes{rules}. De-identified public notes can't show how often device "
            "identifiers are written in clinical text, which is the question for the Veterans "
            "Affairs run. This replaces X10's scan of 2,000 notes."
        )
    return (
        f"**Device identifiers over the whole corpus.** {found:,} of {notes:,} notes contain a "
        f"GUDID device identifier, as published{rules}, by agency: {agencies}. This replaces "
        "X10's scan of 2,000 notes."
    )


def markdown(result: dict[str, Any]) -> str:
    t = result["timing"]
    r = t["run"]
    p = result["provenance"]
    sources = result["sources"]
    lines = [
        "# X11: GUDID device identifiers, model and catalog numbers on MIMIC-IV-Note",
        "",
        "Three exact-match vocabularies from one GUDID release, matched together in one "
        "`tools/mimic/run.py full` run over every note of MIMIC-IV-Note 2.2: medspaCy's "
        f"tokenizer, Jaccard {result['settings']['threshold']:g}, window 5, minimum length 3, "
        "best match, QuickUMLS's stopwords, one span group with no cross-source mode. Task: "
        "[docs/tasks/X11-gudid-identifiers.md](../../../docs/tasks/X11-gudid-identifiers.md). "
        "Aggregate counts only: no note text, matched strings in context or MIMIC identifiers.",
        "",
        "## Timing",
        "",
        "| | |",
        "|---|---|",
        f"| Full run, wall time | **{r['wall_seconds'] / 60:.1f} minutes** ({r['wall_seconds']:g}"
        f" s), {r['workers']} workers on {r['logical_cpus']} logical CPUs, three sources |",
    ]
    if t["x10_one_source"]:
        x10 = t["x10_one_source"]
        lines.append(
            f"| X10, one source (GMDN) | {x10['wall_seconds'] / 60:.1f} minutes, "
            f"{x10['workers']} workers |"
        )
    lines += [
        f"| Throughput | {r['notes_per_second']:,.0f} notes/s |",
        f"| Main process reading the CSV files | {r['main_process_read_seconds']:g} s |",
        f"| First result | {r['first_result_seconds']:g} s after launch |",
        f"| Peak memory, all workers together | {r['max_total_private_mib']:,.0f} MiB private |",
        f"| The filters, over every match | {result['filter_seconds']:g} s |",
        "",
        "| File | Notes | Characters | Worker seconds | Tokenizer share |",
        "|---|---:|---:|---:|---:|",
    ]
    for file, row in r["per_file"].items():
        lines.append(
            f"| {file} | {row['notes']:,} | {row['characters']:,} | {row['worker_seconds']:,} | "
            f"{row['tokenizer_share']:.0%} |"
        )
    lines += [
        "",
        "| Index | Build | Peak private | Index size | Concepts | Terms |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for source, b in t["builds"].items():
        lines.append(
            f"| {source} | {b['wall_seconds']:g} s | {b['peak_private_mib']:,} MiB | "
            f"{b['index_bytes'] / 2**20:,.1f} MiB | {b['concepts']:,} | {b['terms']:,} |"
        )
    lines += [
        "",
        "## Totals",
        "",
        "Raw counts every match. The model and catalog numbers are then filtered in two "
        "stages, each counted over every match: `after_number_filters` drops values made only "
        "of digits and punctuation with at most 4 digits (`1000`, `1.0`, `2-1`) and "
        "placeholders (`N/A`, `NA`); `filtered` also drops values with no digit at all "
        "(`AND`, `Left`, `WBC`), which some companies registered as model or catalog numbers.",
        "",
        "| Source | Counted | Scope | Notes with a match | Mentions | Distinct concepts |",
        "|---|---|---|---:|---:|---:|",
    ]
    for source in SOURCES:
        for counted in ("raw", "after_number_filters", "filtered"):
            for scope, row in sources[source].get(counted, {}).items():
                share = row["notes_with_a_match"] / row["notes"] if row["notes"] else 0.0
                lines.append(
                    f"| {source} | {counted} | {scope} | {row['notes_with_a_match']:,} "
                    f"({share:.2%}) | {row['mentions']:,} | {row['distinct_concepts']:,} |"
                )
    lines += [
        "",
        "Notes with an identifier match, by the device's issuing agency:",
        "",
        "| Scope | " + " | ".join(["Agency", "Notes"]) + " |",
        "|---|---|---:|",
    ]
    for scope, counted in sources["ids"]["notes_by_agency"].items():
        for agency, count in counted.items():
            lines.append(f"| {scope} | {agency} | {count:,} |")
    if not sources["ids"]["notes_by_agency"]["all"]:
        lines.append("| all | none | 0 |")
    lines += [
        "",
        "What the filters dropped:",
        "",
        "| Source | Filter | Concepts | Mentions |",
        "|---|---|---:|---:|",
    ]
    for source in NUMBERS:
        for name, row in sources[source]["dropped"].items():
            lines.append(f"| {source} | {name} | {row['concepts']:,} | {row['mentions']:,} |")
    lines += table_lines(sources)
    lines += ["", "## What a match means", ""]
    lines += [f"- {point}" for point in result["what_a_match_means"]]
    lines += ["", "## For the paper", ""]
    lines += [f"- {point}" for point in result["for_the_paper"]]
    versions_line = ", ".join(f"{k} {v}" for k, v in p["versions"].items())
    lines += [
        "",
        "## Provenance",
        "",
        f"- Commit `{p['commit']}`"
        + ("" if p["clean"] else " (the matching code has changed since)"),
        f"- Wheel `{p['wheel']}`, SHA-256 `{p['wheel_sha256']}`",
        f"- GUDID release `{p['gudid_release']}`, downloaded {p['gudid_downloaded']}; "
        f"`identifiers.txt` SHA-256 `{p['identifiers_sha256']}`, `device.txt` SHA-256 "
        f"`{p['device_sha256']}`",
    ]
    for file, row in p["mimic"].items():
        lines.append(
            f"- MIMIC-IV-Note 2.2 `{file}.csv`: {row['notes']:,} notes, SHA-256 `{row['sha256']}`"
        )
    lines += [
        f"- {versions_line}",
        f"- {p['machine']}; run started {r['started_utc']}",
        "",
        "Commands, with local paths as `$MIMIC`, `$GUDID`, `$WHEEL` and `$CLI` (the release "
        "CLI, given as an absolute path):",
        "",
        "```console",
        *p["commands"],
        "```",
        "",
        result["attribution"],
        "",
    ]
    return "\n".join(lines)


def table_lines(sources: dict[str, Any]) -> list[str]:
    """The Markdown tables, one per source."""
    lines: list[str] = []
    for source, title in zip(
        SOURCES, ("Device identifiers", "Model numbers", "Catalog numbers"), strict=True
    ):
        listed = sources[source]
        left = listed["left_out"]
        lines += [
            "",
            f"## {title} matched in at least {listed['minimum_notes']} notes",
            "",
            f"{listed_part(listed['table_rows'], listed['at_minimum'])} concepts"
            f"{', after the filters' if source in NUMBERS else ''}, sorted by notes and then by "
            f"value. Not listed: {listed['not_listed']['concepts']:,} more concepts at the "
            f"minimum, with {listed['not_listed']['mentions']:,} mentions. Left out by the "
            f"minimum: {left['concepts']:,} concepts with {left['mentions']:,} mentions.",
            "",
        ]
        if not listed["table"]:
            lines.append("None.")
        elif source == "ids":
            lines += [
                "| PrimaryDI | Brand | Company | ID types | Agency | Notes | Mentions | "
                "Discharge notes | Radiology notes |",
                "|---|---|---|---|---|---:|---:|---:|---:|",
            ]
            lines += [
                f"| {row['primary_di']} | {cell(row['brand_name'])} | {cell(row['company'])} | "
                f"{row['id_types']} | {row['agency']} | {row['notes']:,} | {row['mentions']:,} | "
                f"{row['notes_discharge']:,} | {row['notes_radiology']:,} |"
                for row in listed["table"]
            ]
        else:
            lines += [
                "| Value | Companies | First companies | Notes | Mentions | Discharge notes | "
                "Radiology notes |",
                "|---|---:|---|---:|---:|---:|---:|",
            ]
            lines += [
                f"| `{cell(row['value'])}` | {row['companies']:,} | "
                f"{cell('; '.join(row['company_names']))} | {row['notes']:,} | "
                f"{row['mentions']:,} | {row['notes_discharge']:,} | {row['notes_radiology']:,} |"
                for row in listed["table"]
            ]
    return lines


def listed_part(rows: int, at_minimum: int) -> str:
    """'The first 50 of 2,102', 'All 12' or 'No', for the sentence above a table."""
    if not at_minimum:
        return "No"
    return f"All {at_minimum:,}" if at_minimum <= rows else f"The first {rows} of {at_minimum:,}"


def cell(value: str) -> str:
    """A value safe inside a Markdown table cell."""
    return value.replace("|", "\\|")


# ---------------------------------------------------------------- checking


def check(folder: Path = RESULTS) -> list[str]:
    """Problems in the results: identifier, text or per-note keys, local paths, unexpected
    columns, and rows under the minimum."""
    problems: list[str] = []
    for path in sorted(folder.glob(f"{NAME}.*")):
        if gmdn_report.LOCAL_PATH.search(path.read_text(encoding="utf-8")):
            problems.append(f"{path.name}: holds a local path")
    data_path = folder / f"{NAME}.json"
    if not data_path.exists():
        return [*problems, f"{data_path.name}: missing"]
    data = json.loads(data_path.read_text(encoding="utf-8"))
    problems += [
        f"{data_path.name}: key {key!r}"
        for key in gmdn_report.keys(data)
        if FORBIDDEN_KEY.match(key)
    ]
    found = data.get("sources", {})
    if sorted(found) != sorted(SOURCES):
        problems.append(f"{data_path.name}: sources {sorted(found)}")
    for source, listed in found.items():
        columns = ID_COLUMNS if source == "ids" else NUMBER_COLUMNS
        minimum = listed.get("minimum_notes", 0)
        if minimum < MIN_NOTES:
            problems.append(
                f"{data_path.name}: {source} minimum_notes {minimum} is under {MIN_NOTES}"
            )
        if len(listed.get("table", [])) > TABLE_ROWS:
            problems.append(f"{data_path.name}: {source} lists more than {TABLE_ROWS} rows")
        for row in listed.get("table", []):
            label = row.get(columns[0])
            if tuple(row) != columns:
                problems.append(f"{data_path.name}: {source} {label} has columns {list(row)}")
            if row.get("notes", 0) < MIN_NOTES:
                problems.append(f"{data_path.name}: {source} {label} is under the minimum")
            if source in NUMBERS and dropped_by(str(label)) is not None:
                problems.append(f"{data_path.name}: {source} {label} should have been filtered")
    return problems


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["write", "check"])
    parser.add_argument("--work", type=Path, default=ROOT / "target/gudid-mimic")
    parser.add_argument("--build", type=Path, default=ROOT / "target/gudid")
    parser.add_argument(
        "--gudid", type=Path, default=HERE / "data", help="identifiers.txt, device.txt"
    )
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--release", help="the GUDID release, such as ..._20261201")
    parser.add_argument("--downloaded", help="the release's download date")
    parser.add_argument("--machine", help="CPU, RAM and Windows build")
    parser.add_argument("--out", type=Path, default=RESULTS)
    parser.add_argument("--commit", help="the commit the run used (default: HEAD)")
    args = parser.parse_args(argv)
    if args.command == "check":
        problems = check(args.out)
        print("\n".join(problems) or "ok")
        raise SystemExit(1 if problems else 0)
    missing = [k for k in ("wheel", "release", "downloaded", "machine") if getattr(args, k) is None]
    if missing:
        parser.error("write needs " + ", ".join("--" + k for k in missing))
    write(args)
    print(f"wrote {args.out / NAME}.json and .md", file=sys.stderr)


if __name__ == "__main__":
    main()
