"""Aggregate results of the GMDN index on MIMIC-IV-Note (task X10, Part B).

Reads what `tools/mimic/run.py full` left in its work folder (per-code mention and note counts,
per file, and the run's timings), adds each code's GMDN preferred term from gmdnTerms.txt, and
writes x10-mimic.json and x10-mimic.md. A code is listed only if it matched in at least
MIN_NOTES distinct notes over both files; totals and distinct counts count every match.

Nothing here reads note text. The results hold no MIMIC identifiers, matched strings or local
paths; `check` fails if they do.

    python tools/gudid/gmdn_report.py write --work target/gmdn-mimic --gmdn-terms <gmdnTerms.txt> \
        --build target/gmdn --wheel <wheel> --release <name> --downloaded <date> \
        --machine "<cpu, RAM, Windows>"
    python tools/gudid/gmdn_report.py check

Standard library only (run.py's shard reader is imported from tools/mimic). Run it in the
pipeline's environment to record its spaCy and medspaCy versions.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = HERE / "results"
sys.path.insert(0, str(ROOT / "tools/mimic"))

import run  # noqa: E402 - tools/mimic/run.py: load_shards and the run's file names

MIN_NOTES = 10
FILES = run.FILES
NAME = "x10-mimic"
COLUMNS = (
    "gmdn_code",
    "preferred_term",
    "status",
    "implantable",
    "notes",
    "mentions",
    "notes_discharge",
    "notes_radiology",
)
ATTRIBUTION = (
    "GMDN® is a registered trademark of the GMDN Agency (https://www.gmdnagency.org), which owns "
    "the copyright and database rights in GMDN terms. They are published in GUDID, through "
    "AccessGUDID (https://accessgudid.nlm.nih.gov), by NLM and FDA, under licence from the GMDN "
    "Agency. These results use publicly available data from NLM; NLM is not responsible for them."
)
# The commands as run, with local paths as placeholders ($MIMIC, $GUDID, $WHEEL).
COMMANDS = (
    "cargo build --release --bin mantis-extractor",
    "uv run --no-sync maturin build --release --locked",
    "python -m pip install --no-deps --force-reinstall $WHEEL  # in mantis-compare-p6",
    "python tools/retrieval-eval/measure_command.py --label x10-gmdn-build "
    "--out target/gmdn/build.json --stdout target/gmdn/build.log -- "
    "target/release/mantis-extractor build --mapping docs/examples/gmdn/gmdn.toml "
    "--output target/gmdn/gmdn.mantis --source-name gmdn --lowercase",
    "cp target/mimic/inputs.json target/gmdn-mimic/inputs.json  # X1's counts and hashes, "
    "rechecked",
    "python tools/mimic/run.py full --mimic-dir $MIMIC --work target/gmdn-mimic "
    "--mantis-index target/gmdn/gmdn.mantis --threshold 0.9 --workers 24 --estimate 1200",
    "python tools/gudid/gmdn_report.py write --work target/gmdn-mimic --gmdn-terms "
    "$GUDID/gmdnTerms.txt --build target/gmdn --wheel $WHEEL --release <release> "
    "--downloaded <date> --machine <machine> --commit <the run's commit>",
    "python tools/gudid/gmdn_report.py check",
)
FORBIDDEN_KEY = re.compile(
    r"^(note_?ids?|subject_?id|hadm_?id|stay_?id|patient_?id|row_?ids?|rows|pos|text|texts"
    r"|note_text|digests?)$",
    re.IGNORECASE,
)
LOCAL_PATH = re.compile(
    r"(?<![A-Za-z])[A-Za-z]:[\\/]|\\\\|/Users/|/home/|temp_datasets|mimic-iv-note-deidentified"
    r"|Dropbox",
    re.IGNORECASE,
)


# ---------------------------------------------------------------- inputs


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 22):
            digest.update(chunk)
    return digest.hexdigest()


def gmdn_names(path: Path) -> dict[str, str]:
    """gmdnCode -> gmdnPTName from gmdnTerms.txt (columns 3 and 1, pipe-delimited, header)."""
    names: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        header = handle.readline().rstrip("\r\n").split("|")
        name_at, code_at = header.index("gmdnPTName"), header.index("gmdnCode")
        for line in handle:
            fields = line.rstrip("\r\n").split("|")
            names.setdefault(fields[code_at], fields[name_at])
    return names


def versions() -> dict[str, str | None]:
    found: dict[str, str | None] = {"python": platform.python_version()}
    for package in ("mantis-extractor", "spacy", "medspacy"):
        try:
            found[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            found[package] = None
    try:
        found["rustc"] = subprocess.run(
            ["rustc", "--version"], capture_output=True, check=True, text=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        found["rustc"] = None
    return found


def git_commit(commit: str | None = None) -> dict[str, Any]:
    """The commit the run used (HEAD if not given), and whether the paths that decide the
    matches are unchanged between it and the working tree."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, check=True, text=True
        ).stdout.strip()

    # What decides the matches and their timing; this report script itself doesn't.
    watched = ["crates", "python", "tools/mimic", "Cargo.toml", "Cargo.lock"]
    watched += ["pyproject.toml", "uv.lock", "docs/examples/gmdn"]
    full = git("rev-parse", commit or "HEAD")
    changed = git("diff", "--name-only", full, "--", *watched)
    untracked = git("ls-files", "--others", "--exclude-standard", "--", *watched)
    return {"commit": full, "clean": not changed and not untracked}


# ---------------------------------------------------------------- the tables


def summarize(
    records: dict[str, dict[str, Any]], names: dict[str, str], minimum: int = MIN_NOTES
) -> dict[str, Any]:
    """Totals per file and both, and the codes with at least `minimum` notes over both files.

    records are run.load_shards() output: per file, the per-note arrays and the per-code
    Counters cui_mentions and cui_notes, and cui_sty (each code's categories).
    """
    mentions_all: Counter[str] = Counter()
    notes_all: Counter[str] = Counter()
    categories: dict[str, list[str]] = {}
    totals: dict[str, Any] = {}
    for file in FILES:
        record = records.get(file)
        if record is None:
            continue
        mentions_all.update(record["cui_mentions"])
        notes_all.update(record["cui_notes"])
        for code, found in record["cui_sty"].items():
            categories.setdefault(code, sorted(found))
        totals[file] = scope_totals(record["mentions"], record["cui_mentions"], record["errors"])
    totals["all"] = {
        "notes": sum(totals[f]["notes"] for f in totals),
        "notes_with_a_match": sum(totals[f]["notes_with_a_match"] for f in totals),
        "mentions": sum(mentions_all.values()),
        "distinct_codes": len(mentions_all),
        "errors": sum(totals[f]["errors"] for f in totals),
    }
    kept = sorted(
        (code for code, notes in notes_all.items() if notes >= minimum),
        key=lambda code: (-notes_all[code], code_order(code)),
    )
    rows = []
    for code in kept:
        found = categories.get(code, [])
        rows.append(
            {
                "gmdn_code": code,
                "preferred_term": names.get(code, ""),
                "status": category(found, "status:"),
                "implantable": category(found, "implantable:") == "true",
                "notes": notes_all[code],
                "mentions": mentions_all[code],
                "notes_discharge": records.get("discharge", {}).get("cui_notes", {}).get(code, 0),
                "notes_radiology": records.get("radiology", {}).get("cui_notes", {}).get(code, 0),
            }
        )
    left_out = [code for code in mentions_all if notes_all[code] < minimum]
    return {
        "totals": totals,
        "minimum_notes": minimum,
        "left_out": {
            "codes": len(left_out),
            "mentions": sum(mentions_all[code] for code in left_out),
        },
        "codes": rows,
    }


def scope_totals(
    mentions: list[int], code_mentions: dict[str, int], errors: dict[str, int]
) -> dict[str, int]:
    return {
        "notes": len(mentions),
        "notes_with_a_match": sum(1 for count in mentions if count),
        "mentions": sum(mentions),
        "distinct_codes": sum(1 for count in code_mentions.values() if count),
        "errors": sum(errors.values()),
    }


def code_order(code: str) -> tuple[int, str]:
    return (int(code), code) if code.isdigit() else (sys.maxsize, code)


def category(found: Iterable[str], prefix: str) -> str:
    values = [value.removeprefix(prefix) for value in found if value.startswith(prefix)]
    return ",".join(values)


def timing(work: Path, build: Path, records: dict[str, dict[str, Any]]) -> dict[str, Any]:
    run_dir = work / "runs/full-mantis"
    sessions = json.loads((run_dir / "sessions.json").read_text(encoding="utf-8"))
    if len(sessions) != 1 or not sessions[0]["complete"]:
        raise SystemExit("expected one complete session in sessions.json")
    session = sessions[0]
    notes = sum(len(record["mentions"]) for record in records.values())
    measured = json.loads((build / "build.json").read_text(encoding="utf-8"))
    built = json.loads((build / "build.log").read_text(encoding="utf-8"))
    per_file = {}
    for file, record in records.items():
        worker_ns = sum(record["tok_ns"]) + sum(record["comp_ns"])
        per_file[file] = {
            "notes": len(record["mentions"]),
            "characters": sum(record["chars"]),
            "worker_seconds": round(worker_ns / 1e9, 1),
            "tokenizer_share": round(sum(record["tok_ns"]) / worker_ns, 3) if worker_ns else None,
        }
    return {
        "build": {
            "wall_seconds": measured["seconds"],
            "peak_private_mib": measured["peak_private_mib"],
            "peak_working_set_mib": measured["peak_working_set_mib"],
            "index_bytes": built["file_size"],
            "concepts": built["concept_count"],
            "terms": built["term_count"],
            "lowercase": built["lowercase"],
            "prefix_filter": built["prefix_filter"],
        },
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
    }


# ---------------------------------------------------------------- writing


def write(args: argparse.Namespace) -> dict[str, Any]:
    records = run.load_shards(args.work / "runs/full-mantis")
    config = json.loads((args.work / "runs/full-mantis/config.json").read_text(encoding="utf-8"))
    inputs = json.loads((args.work / "inputs.json").read_text(encoding="utf-8"))
    result: dict[str, Any] = {
        "task": "X10 part B",
        "date": time.strftime("%Y-%m-%d"),
        "settings": {
            "threshold": config["threshold"],
            "pipeline": "medspacy.load() without PyRuSH, target matcher and context",
            "component": run.SETTINGS | {"threshold": config["threshold"]},
            "stopwords": config["stopword_count"],
            "best_match": True,
            "stop_at_invalid_middle": True,
        },
        "timing": timing(args.work, args.build, records),
    }
    result |= summarize(records, gmdn_names(args.gmdn_terms))
    result["provenance"] = {
        **git_commit(args.commit),
        "wheel": args.wheel.name,
        "wheel_sha256": sha256_file(args.wheel),
        "gudid_release": args.release,
        "gmdn_terms_sha256": sha256_file(args.gmdn_terms),
        "gmdn_terms_downloaded": args.downloaded,
        "mimic": {
            file: {"notes": inputs[file]["rows"], "sha256": inputs[file]["sha256"]}
            for file in FILES
        },
        "versions": versions(),
        "machine": args.machine,
        "commands": list(COMMANDS),
    }
    result["for_the_paper"] = for_the_paper(result)
    result["attribution"] = ATTRIBUTION
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{NAME}.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (args.out / f"{NAME}.md").write_text(markdown(result), encoding="utf-8")
    problems = check(args.out)
    if problems:
        raise SystemExit("\n".join(problems))
    return result


def for_the_paper(result: dict[str, Any]) -> list[str]:
    """Points the paper can make from this run (maintainer, 2026-12-22)."""
    run_ = result["timing"]["run"]
    build = result["timing"]["build"]
    totals = result["totals"]["all"]
    return [
        "**Speed for research iteration.** A public, non-UMLS vocabulary went from a downloaded "
        f"file to results on all {totals['notes']:,} MIMIC-IV notes in under ten minutes: "
        f"{build['wall_seconds']:g} s to build the index and {run_['wall_seconds'] / 60:.1f} "
        f"minutes to match every note with {run_['workers']} workers. A researcher can change "
        "the vocabulary or its mapping and see the effect on a whole corpus the same afternoon.",
        "**Reproducible by others.** Every input is public or available under a data use "
        "agreement: GUDID's `gmdnTerms.txt` from AccessGUDID, and MIMIC-IV-Note 2.2 from "
        "PhysioNet. The mapping, the commands and this report are in the repository, so anyone "
        "with MIMIC access can repeat the run.",
        "**Variant forms were not handled.** The mapping uses GMDN preferred terms exactly as "
        'GUDID publishes them. About half of them carry comma qualifiers, such as "Dental '
        'appliance fabrication material, ceramic" or "Breast pump, electric", and clinical '
        'text rarely writes them that way. Abbreviations and shorthand ("PICC line", '
        '"G-tube", "Foley") and names longer than the matching window were not handled either. '
        "Writing such variants as more terms for the same code, in a step before the index is "
        "built, is future work, and would raise coverage beyond the "
        f"{totals['notes_with_a_match'] / totals['notes']:.1%} of notes matched here.",
        "**Next: Veterans Affairs data.** The authors plan to repeat this in Veterans Affairs "
        "clinical text with other GUDID files, such as the device identifiers, to see how "
        "prevalent they are. In MIMIC-IV, none of GUDID's device identifiers appears in any note "
        "([X11](x11-mimic.md), all 2.65 million notes, exact matching), so de-identified public "
        "notes can't answer that question.",
    ]


def markdown(result: dict[str, Any]) -> str:
    t = result["timing"]
    b, r = t["build"], t["run"]
    p = result["provenance"]
    lines = [
        "# X10: GMDN device names on MIMIC-IV-Note",
        "",
        "The GMDN worked example's index ([docs/examples/gmdn](../../../docs/examples/gmdn/"
        "README.md)) on every note of MIMIC-IV-Note 2.2, through `tools/mimic/run.py full`: "
        f"medspaCy's tokenizer, Jaccard {result['settings']['threshold']:g}, window 5, minimum "
        "length 3, best match, QuickUMLS's stopwords. Task: [docs/tasks/X10-gmdn-example.md]"
        "(../../../docs/tasks/X10-gmdn-example.md). Aggregate counts only: no note text, matched "
        "strings or MIMIC identifiers.",
        "",
        "## Timing",
        "",
        "| | |",
        "|---|---|",
        f"| Index build | {b['wall_seconds']:g} s, peak private {b['peak_private_mib']} MiB, "
        f"index {b['index_bytes'] / 2**20:.1f} MiB, {b['concepts']:,} concepts, "
        f"{b['terms']:,} terms |",
        f"| Full run, wall time | **{r['wall_seconds'] / 60:.1f} minutes** ({r['wall_seconds']:g}"
        f" s), {r['workers']} workers on {r['logical_cpus']} logical CPUs |",
        f"| Throughput | {r['notes_per_second']:,.0f} notes/s |",
        f"| Main process reading the CSV files | {r['main_process_read_seconds']:g} s |",
        f"| First result | {r['first_result_seconds']:g} s after launch |",
        f"| Peak memory, all workers together | {r['max_total_private_mib']:,.0f} MiB private |",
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
        "## Totals",
        "",
        "Every match counts here, including codes under the minimum.",
        "",
        "| Scope | Notes | Notes with a match | Mentions | Distinct codes | Errors |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for scope, row in result["totals"].items():
        share = row["notes_with_a_match"] / row["notes"] if row["notes"] else 0.0
        lines.append(
            f"| {scope} | {row['notes']:,} | {row['notes_with_a_match']:,} ({share:.1%}) | "
            f"{row['mentions']:,} | {row['distinct_codes']:,} | {row['errors']:,} |"
        )
    left = result["left_out"]
    lines += [
        "",
        f"## Devices matched in at least {result['minimum_notes']} notes",
        "",
        f"{len(result['codes']):,} codes, sorted by notes and then by code. Left out by the "
        f"minimum: {left['codes']:,} codes with {left['mentions']:,} mentions. Notes are distinct "
        "notes with at least one match, over both files.",
        "",
        "| GMDN code | Preferred term | Status | Implantable | Notes | Mentions | Discharge "
        "notes | Radiology notes |",
        "|---:|---|---|---|---:|---:|---:|---:|",
    ]
    for row in result["codes"]:
        lines.append(
            f"| {row['gmdn_code']} | {row['preferred_term']} | {row['status']} | "
            f"{'yes' if row['implantable'] else ''} | {row['notes']:,} | {row['mentions']:,} | "
            f"{row['notes_discharge']:,} | {row['notes_radiology']:,} |"
        )
    versions_line = ", ".join(f"{k} {v}" for k, v in p["versions"].items())
    lines += ["", "## For the paper", ""]
    for paragraph in result["for_the_paper"]:
        lines += [f"- {paragraph}"]
    lines += [
        "",
        "## Provenance",
        "",
        f"- Commit `{p['commit']}`"
        + ("" if p["clean"] else " (the matching code has changed since)"),
        f"- Wheel `{p['wheel']}`, SHA-256 `{p['wheel_sha256']}`",
        f"- GUDID release `{p['gudid_release']}`, downloaded {p['gmdn_terms_downloaded']}; "
        f"`gmdnTerms.txt` SHA-256 `{p['gmdn_terms_sha256']}`",
    ]
    for file, row in p["mimic"].items():
        lines.append(
            f"- MIMIC-IV-Note 2.2 `{file}.csv`: {row['notes']:,} notes, SHA-256 `{row['sha256']}`"
        )
    lines += [
        f"- {versions_line}",
        f"- {p['machine']}; run started {r['started_utc']}",
        "",
        "Commands, with local paths as `$MIMIC`, `$GUDID` and `$WHEEL`:",
        "",
        "```console",
        *p["commands"],
        "```",
        "",
        result["attribution"],
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- checking


def keys(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():  # pyright: ignore[reportUnknownVariableType]
            yield str(key)  # pyright: ignore[reportUnknownArgumentType]
            yield from keys(item)
    elif isinstance(value, list):
        for item in value:  # pyright: ignore[reportUnknownVariableType]
            yield from keys(item)


def check(folder: Path = RESULTS) -> list[str]:
    """Problems in the results: identifier or text keys, local paths, unexpected columns, and
    rows under the minimum."""
    problems: list[str] = []
    for path in sorted(folder.glob(f"{NAME}.*")):
        text = path.read_text(encoding="utf-8")
        if LOCAL_PATH.search(text):
            problems.append(f"{path.name}: holds a local path")
    data_path = folder / f"{NAME}.json"
    if not data_path.exists():
        return [*problems, f"{data_path.name}: missing"]
    data = json.loads(data_path.read_text(encoding="utf-8"))
    problems += [f"{data_path.name}: key {key!r}" for key in keys(data) if FORBIDDEN_KEY.match(key)]
    minimum = data.get("minimum_notes", 0)
    if minimum < MIN_NOTES:
        problems.append(f"{data_path.name}: minimum_notes {minimum} is under {MIN_NOTES}")
    for row in data.get("codes", []):
        if tuple(row) != COLUMNS:
            problems.append(
                f"{data_path.name}: code {row.get('gmdn_code')} has columns {list(row)}"
            )
        if row.get("notes", 0) < MIN_NOTES:
            problems.append(f"{data_path.name}: code {row.get('gmdn_code')} is under the minimum")
    return problems


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["write", "check"])
    parser.add_argument("--work", type=Path, default=ROOT / "target/gmdn-mimic")
    parser.add_argument("--build", type=Path, default=ROOT / "target/gmdn")
    parser.add_argument("--gmdn-terms", type=Path)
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
    missing = [
        k
        for k in ("gmdn_terms", "wheel", "release", "downloaded", "machine")
        if getattr(args, k) is None
    ]
    if missing:
        parser.error("write needs " + ", ".join("--" + k.replace("_", "-") for k in missing))
    write(args)
    print(f"wrote {args.out / NAME}.json and .md", file=sys.stderr)


if __name__ == "__main__":
    main()
