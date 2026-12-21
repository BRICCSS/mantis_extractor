"""Write tools/mimic/results from the runs in the work folder (task X1, step 5).

Committed outputs hold aggregate numbers, CUIs, semantic types and preferred names only: no
note text, matched strings, MIMIC identifiers or paths. Concept and semantic-type tables keep
rows with at least MIN_COUNT mentions over both files together (decision 7).
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import gzip
import hashlib
import json
import os
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import run

ENGINES = ("mantis", "quickumls")
SCALING_NUMBERS = ("notes", "tokens", "chars")


def cpu_name() -> str:
    if sys.platform == "win32":
        import winreg  # noqa: PLC0415

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        ) as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    return platform.processor()


def ram_gib() -> float | None:
    if sys.platform != "win32":
        return None

    class Status(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_uint32),
            ("load", ctypes.c_uint32),
            ("total_phys", ctypes.c_uint64),
            ("avail_phys", ctypes.c_uint64),
            ("total_page", ctypes.c_uint64),
            ("avail_page", ctypes.c_uint64),
            ("total_virtual", ctypes.c_uint64),
            ("avail_virtual", ctypes.c_uint64),
            ("avail_extended", ctypes.c_uint64),
        ]

    status = Status()
    status.length = ctypes.sizeof(Status)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return round(status.total_phys / 2**30, 1)


def versions() -> dict[str, str]:
    from importlib.metadata import PackageNotFoundError, version  # noqa: PLC0415

    found = {"python": platform.python_version()}
    for name in ("spacy", "medspacy", "medspacy_quickumls", "pysimstring", "mantis-extractor"):
        with contextlib.suppress(PackageNotFoundError):
            found[name] = version(name)
    with contextlib.suppress(ImportError):
        import mantis_extractor  # noqa: PLC0415

        found["mantis_extractor.version()"] = mantis_extractor.version()
    return found


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=run.ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def index_files(pointer: Path) -> dict[str, Any]:
    """Size and SHA-256 of a Mantis Extractor index: the pointer and its data files."""
    files = sorted(p for p in pointer.parent.iterdir() if p.name.startswith(pointer.name))
    return {p.name: {"bytes": p.stat().st_size, "sha256": run.sha256_file(p)} for p in files}


def folder_bytes(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


def environment(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "machine": {
            "cpu": cpu_name(),
            "logical_cpus": os.cpu_count(),
            "ram_gib": ram_gib(),
            "os": platform.platform(),
        },
        "versions": versions(),
        "commit": git("rev-parse", "HEAD"),
        "library_code_changed_since_commit": bool(
            git("status", "--porcelain", "--", "crates", "python", "pyproject.toml", "Cargo.lock")
        ),
        "umls_release": "2026AB",
        "mantis_index": index_files(args.mantis_index) if args.mantis_index else None,
        "quickumls_index_bytes": (
            folder_bytes(args.quickumls_index) if args.quickumls_index else None
        ),
        "mimic_iv_note_version": "2.2",
    }


def clean_config(config: dict[str, Any]) -> dict[str, Any]:
    """Settings without local paths: the index is named by file name only."""
    value = dict(config)
    value["index"] = Path(value["index"]).name
    if value.get("index_copies"):
        value["index_copies"] = "one copy of the index per worker"
    return value


def throughput(summary: dict[str, Any]) -> dict[str, Any]:
    """Wall-clock throughput for a run's last complete session and its notes."""
    sessions = summary["sessions"]
    wall = sum(s["wall_seconds"] for s in sessions)
    workers = sessions[-1]["workers"]
    scope = summary["scopes"]["all"]
    mib = 2**20
    return {
        "workers": workers,
        "sessions": len(sessions),
        "wall_seconds": wall,
        "first_result_seconds": sessions[0]["first_result_seconds"],
        "finishing_seconds": sessions[-1]["finishing_seconds"],
        "notes_per_second": scope["notes"] / wall,
        "tokens_per_second": scope["tokens"] / wall,
        "mb_per_second": scope["chars"] / mib / wall,
        "core_hours": workers * wall / 3600,
        "worker_cpu_seconds": sum(s["worker_cpu_seconds"] for s in sessions),
        "worker_cpu_utilization": sum(s["worker_cpu_seconds"] for s in sessions) / (workers * wall),
        "read_seconds": sum(s["read_seconds"] for s in sessions),
        "memory_mib": sessions[-1]["memory_mib"],
        "worker_init_seconds": sessions[-1]["worker_init_seconds"],
    }


def public_scope(scope: dict[str, Any]) -> dict[str, Any]:
    """A scope's statistics without the per-semantic-type table (that goes in semtypes.tsv)."""
    return {k: v for k, v in scope.items() if k != "semtypes"}


def load_run(work: Path, name: str) -> dict[str, Any] | None:
    folder = work / "runs" / name
    if not (folder / "sessions.json").exists():
        return None
    return run.summarize_run(folder)


def scaling_table(work: Path, pattern: str, extra: list[str] = ()) -> list[dict[str, Any]]:  # type: ignore[assignment]
    """Throughput rows for runs matching pattern (plus extra run names), by worker count."""
    folders = sorted((work / "runs").glob(pattern)) + [work / "runs" / name for name in extra]
    rows = []
    for folder in folders:
        summary = run.summarize_run(folder)
        rows.append(
            {
                **throughput(summary),
                "digest": summary["scopes"]["all"]["digest"],
                "per_file": {
                    file: {k: summary["scopes"][file][k] for k in SCALING_NUMBERS}
                    | {"digest": summary["scopes"][file]["digest"]}
                    for file in run.FILES
                },
            }
        )
    rows.sort(key=lambda r: r["workers"])
    if rows:
        base = rows[0]["wall_seconds"] * rows[0]["workers"]
        for row in rows:
            row["speedup"] = base / row["wall_seconds"]
            row["efficiency"] = row["speedup"] / row["workers"]
    return rows


def engine_results(work: Path, engine: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    smoke = work / f"smoke-{engine}.json"
    if smoke.exists():
        result["smoke"] = run.read_json(smoke)
    probe = load_run(work, f"probe-{engine}")
    if probe:
        result["probe"] = {
            "config": clean_config(probe["config"]),
            "throughput": throughput(probe),
            "scopes": {k: public_scope(v) for k, v in probe["scopes"].items()},
            "estimate": run.read_json(work / f"probe-{engine}-estimate.json"),
        }
    scaling = scaling_table(work, f"scaling-{engine}-w*")
    if scaling:
        result["scaling"] = scaling
        result["scaling_digests_identical"] = len({r["digest"] for r in scaling}) == 1
    sample = scaling_table(work, f"probe-sample-{engine}-w*", [f"probe-{engine}"])
    if len(sample) > 1:
        result["probe_sample_scaling"] = {
            "note": "The probe sample (2,000 notes) at several worker counts, for both engines; "
            "the 1-worker row is the probe, pinned to a P-core.",
            "by_workers": sample,
            "digests_identical": len({r["digest"] for r in sample}) == 1,
        }
    pipe = work / f"pipe-check-{engine}-blank.json"
    if pipe.exists():
        check = run.read_json(pipe)
        blank = scaling_table(work, f"scaling-{engine}-blank-w*")
        check["pipeline"] = 'spacy.blank("en") plus the component'
        check["worker_pool_wall_seconds"] = blank[0]["wall_seconds"] if blank else None
        check["worker_pool_workers"] = blank[0]["workers"] if blank else None
        check["digest_matches_worker_pool"] = bool(blank) and check["digest"] == blank[0]["digest"]
        check["medspacy_load_pipeline"] = (
            "nlp.pipe(n_process>1) fails on Windows with a medspacy.load() pipeline: spaCy "
            "passes the registered extensions to each spawned child, and medspaCy registers some "
            "with lambdas, which don't pickle (PicklingError; at n_process=24 the parent hung). "
            "So the check ran on a blank pipeline, against the worker pool on the same pipeline."
        )
        result["pipe_check"] = check
    full = load_run(work, f"full-{engine}")
    if full:
        result["full"] = {
            "config": clean_config(full["config"]),
            "throughput": throughput(full),
            "scopes": {k: public_scope(v) for k, v in full["scopes"].items()},
            "complete": all(s["complete"] for s in full["sessions"][-1:]),
        }
    return result


# ---------------------------------------------------------------- concept tables


def semtype_names(umls: Path) -> dict[str, str]:
    names: dict[str, str] = {}
    with (umls / "MRSTY.RRF").open(encoding="utf-8") as handle:
        for line in handle:
            fields = line.rstrip("\n").split("|")
            names.setdefault(fields[1], fields[3])
    return names


def preferred_names(umls: Path, cuis: set[str]) -> dict[str, str]:
    """The UMLS preferred name: the first English MRCONSO row with TS=P, STT=PF, ISPREF=Y."""
    names: dict[str, str] = {}
    with (umls / "MRCONSO.RRF").open(encoding="utf-8") as handle:
        for line in handle:
            fields = line.split("|", 15)
            cui = fields[0]
            if (
                cui in cuis
                and cui not in names
                and fields[1] == "ENG"
                and fields[2] == "P"
                and fields[4] == "PF"
                and fields[6] == "Y"
            ):
                names[cui] = fields[14]
    return names


def concept_rows(records: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    totals: Counter[str] = Counter()
    for record in records.values():
        totals.update(record["cui_mentions"])
    cui_sty: dict[str, list[str]] = {}
    for record in records.values():
        for cui, found in record["cui_sty"].items():
            cui_sty.setdefault(cui, found)
    rows = []
    for cui, count in totals.items():
        row: dict[str, Any] = {"cui": cui, "semantic_types": ",".join(cui_sty.get(cui, []))}
        for file in run.FILES:
            record = records.get(file)
            row[f"{file}_mentions"] = record["cui_mentions"].get(cui, 0) if record else 0
            row[f"{file}_notes"] = record["cui_notes"].get(cui, 0) if record else 0
        row["all_mentions"] = count
        row["all_notes"] = sum(row[f"{file}_notes"] for file in run.FILES)
        rows.append(row)
    rows.sort(key=lambda r: (-r["all_mentions"], r["cui"]))
    return rows, {}


CONCEPT_COLUMNS = (
    "cui",
    "preferred_name",
    "semantic_types",
    *(f"{scope}_{kind}" for scope in run.SCOPES for kind in ("mentions", "notes")),
)
SEMTYPE_COLUMNS = (
    "tui",
    "semantic_type",
    *(
        f"{scope}_{kind}"
        for scope in run.SCOPES
        for kind in (
            "mentions",
            "notes",
            "share_notes",
            "median_per_note",
            "median_per_note_with_type",
        )
    ),
)


def write_tsv(path: Path, columns: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    lines = ["\t".join(columns)]
    for row in rows:
        lines.append("\t".join(format_cell(row[c]) for c in columns))
    text = "\n".join(lines) + "\n"
    if path.suffix == ".gz":
        with gzip.GzipFile(path, "wb", mtime=0) as handle:
            handle.write(text.encode("utf-8"))
    else:
        path.write_text(text, encoding="utf-8")


def format_cell(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value).replace("\t", " ").replace("\n", " ")


def concept_tables(work: Path, umls: Path, results: Path) -> dict[str, Any]:
    folder = work / "runs" / "full-mantis"
    records = run.load_shards(folder)
    summary = run.summarize_run(folder)
    rows, _ = concept_rows(records)
    names = preferred_names(umls, {r["cui"] for r in rows})
    for row in rows:
        row["preferred_name"] = names.get(row["cui"], "")
    kept = [r for r in rows if r["all_mentions"] >= run.MIN_COUNT]
    write_tsv(work / "concepts-all.tsv.gz", CONCEPT_COLUMNS, rows)
    write_tsv(results / "concepts.tsv.gz", CONCEPT_COLUMNS, kept)
    sty_names = semtype_names(umls)
    sty_rows = []
    for tui in summary["scopes"]["all"]["semtypes"]:
        row = {"tui": tui, "semantic_type": sty_names.get(tui, "")}
        for scope in run.SCOPES:
            found = summary["scopes"].get(scope, {}).get("semtypes", {}).get(tui)
            for kind in (
                "mentions",
                "notes",
                "share_notes",
                "median_per_note",
                "median_per_note_with_type",
            ):
                row[f"{scope}_{kind}"] = found[kind] if found else 0
        sty_rows.append(row)
    sty_rows.sort(key=lambda r: (-r["all_mentions"], r["tui"]))
    sty_kept = [r for r in sty_rows if r["all_mentions"] >= run.MIN_COUNT]
    write_tsv(work / "semtypes-all.tsv", SEMTYPE_COLUMNS, sty_rows)
    write_tsv(results / "semtypes.tsv", SEMTYPE_COLUMNS, sty_kept)
    return {
        "minimum_mentions": run.MIN_COUNT,
        "cuis_total": len(rows),
        "cuis_kept": len(kept),
        "cuis_left_out": len(rows) - len(kept),
        "mentions_left_out": sum(r["all_mentions"] for r in rows[len(kept) :]),
        "cuis_without_preferred_name": sum(1 for r in kept if not r["preferred_name"]),
        "semtypes_total": len(sty_rows),
        "semtypes_left_out": len(sty_rows) - len(sty_kept),
        "concepts_tsv_sha256": hashlib.sha256(
            (results / "concepts.tsv.gz").read_bytes()
        ).hexdigest(),
    }


def agreement(work: Path, kind: str = "full") -> dict[str, Any] | None:
    """Notes whose (start, end, CUI) digests are identical between the two engines' runs."""
    mantis = work / "runs" / f"{kind}-mantis"
    quickumls = work / "runs" / f"{kind}-quickumls"
    if not (mantis / "sessions.json").exists() or not (quickumls / "sessions.json").exists():
        return None
    a = run.load_shards(mantis)
    b = run.load_shards(quickumls)
    result: dict[str, Any] = {}
    for file in run.FILES:
        left = dict(zip(a[file]["pos"], a[file]["digests"], strict=True))
        right = dict(zip(b[file]["pos"], b[file]["digests"], strict=True))
        shared = left.keys() & right.keys()
        same = sum(1 for pos in shared if left[pos] == right[pos])
        result[file] = {
            "notes_compared": len(shared),
            "identical": same,
            "share_identical": same / len(shared) if shared else None,
            "mentions": {"mantis": sum(a[file]["mentions"]), "quickumls": sum(b[file]["mentions"])},
            "distinct_cuis": {
                "mantis": len(a[file]["cui_mentions"]),
                "quickumls": len(b[file]["cui_mentions"]),
            },
        }
    return result


def quickumls_extras(work: Path, mantis: dict[str, Any], quickumls: dict[str, Any]) -> None:
    """The cold first probe, the projection of a full run, and the runs set aside."""
    cold = work / "runs" / "probe-quickumls-cold"
    if (cold / "sessions.json").exists():
        summary = run.summarize_run(cold)
        quickumls["probe_cold_cache"] = {
            "note": "The first QuickUMLS probe, with its database not yet in the file cache. "
            "The probe above ran right after it, warm.",
            "wall_seconds": throughput(summary)["wall_seconds"],
            "digest": summary["scopes"]["all"]["digest"],
        }
    rows = quickumls.get("probe_sample_scaling", {}).get("by_workers", [])
    mantis_rows = {
        r["workers"]: r for r in mantis.get("probe_sample_scaling", {}).get("by_workers", [])
    }
    for row in rows:
        other = mantis_rows.get(row["workers"])
        row["mantis_wall_seconds"] = other["wall_seconds"] if other else None
        row["quickumls_over_mantis"] = (
            row["wall_seconds"] / other["wall_seconds"] if other else None
        )
    estimate = quickumls.get("probe", {}).get("estimate")
    if estimate and rows:
        speedup = {r["workers"]: rows[0]["wall_seconds"] / r["wall_seconds"] for r in rows}
        top = max(speedup)
        quickumls["full_run_projection"] = {
            "note": "Not run: projected from the probe (one worker) and QuickUMLS's own measured "
            "speedup on the probe sample. Over the 8-hour limit, so the maintainer chose the "
            "sample comparison instead (2026-12-11).",
            "one_worker_hours": estimate["one_worker_hours"],
            "workers": top,
            "measured_speedup": speedup[top],
            "projected_hours": estimate["one_worker_hours"] / speedup[top],
        }
    quickumls["runs_set_aside"] = (
        "QuickUMLS runs with 4, 8 and 24 workers sharing one install found 10-35% of the "
        "mentions of a single worker, with no errors: pysimstring returns no candidates when "
        "another process has the same database files open. They were set aside and rerun with "
        "one copy of the install per worker (--index-copies); those reruns match the 1-worker "
        "digest exactly."
    )


def write(args: argparse.Namespace) -> None:
    results = run.RESULTS
    results.mkdir(parents=True, exist_ok=True)
    work: Path = args.work
    inputs = run.read_json(work / "inputs.json")
    manifest: dict[str, Any] = {
        "task": "X1: throughput on MIMIC-IV-Note in a medspaCy pipeline",
        "environment": environment(args),
        "inputs": {
            file: {
                "bytes": inputs[file]["bytes"],
                "notes": inputs[file]["rows"],
                "sha256": inputs[file]["sha256"],
            }
            for file in run.FILES
        },
        "samples": inputs["samples"],
        "pipeline": {
            "medspacy_load_disable": run.DISABLE,
            "settings": run.SETTINGS,
            "result_type": "ents",
            "stopwords": "QuickUMLS's (nltk English plus QuickUMLS's domain stopwords), 180 words",
            "batch_limits": {"notes": run.MAX_BATCH_NOTES, "chars": run.MAX_BATCH_CHARS},
        },
        "mantis": engine_results(work, "mantis"),
    }
    if args.umls_dir and (work / "runs" / "full-mantis" / "sessions.json").exists():
        manifest["concept_tables"] = concept_tables(work, Path(args.umls_dir), results)
    run.write_json(results / "manifest.json", manifest)
    quickumls = engine_results(work, "quickumls")
    if quickumls:
        quickumls_extras(work, manifest["mantis"], quickumls)
        quickumls["agreement_with_mantis"] = {
            "full": agreement(work),
            "probe_sample": agreement(work, "probe"),
        }
        run.write_json(results / "quickumls-manifest.json", quickumls)
    print(json.dumps({"wrote": sorted(p.name for p in results.iterdir())}), file=sys.stderr)
