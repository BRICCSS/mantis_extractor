"""Task X2 step 3: prepare the work folder, record the setup, and run every measurement.

    uv run python tools/threshold-speed/measure.py prepare --python-a <smo-compare python> \
        --python-mimic <smo-compare-p6 python>
    uv run python tools/threshold-speed/measure.py run --python-a ... --python-mimic ...

`prepare` copies M7's saved parse into target/x2/medmentions (and medmentions-r2, for the
repeats), copies the X1 probe samples into target/x2/mimic and draws the threshold sample there
with the pilot's sizes, counts cell A's tokens, and writes target/x2/setup.json: machine, OS,
both environments' versions, the commit, and the index files' sizes and SHA-256. Python paths are
used to run the environments, never written.

`run` runs the 42 (cell, engine, threshold) runs in an order shuffled with seed 20261212, then
the 18 repeats (0.70, 0.85 and 1.00 again), each in its own process with one worker pinned to
logical CPU 2. Each run has a time limit (default 45 minutes, the maintainer's choice for X2);
an alert goes to stderr and target/x2/alerts.log as soon as a run, or the whole step, passes
1.5 times its estimate from pilot.json. Runs already complete are skipped, so `run` resumes.
Run order and times go to target/x2/measure.json; each run's stderr to target/x2/logs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import collect  # noqa: E402
import common  # noqa: E402

ROOT = common.ROOT
WORK = ROOT / "target/x2"
SMO_INDEX = "target/m10a/smo/umls-2026AB.smo"
QUICKUMLS_INDEX = "target/m10a/quickumls-index"
AFFINITY = "0x4"  # logical CPU 2, a P-core, as the X1 probe
TIME_LIMIT = 45 * 60.0
OVERRUN = 1.5
POLL_SECONDS = 5.0
VERSIONS_SCRIPT = """
import json, platform
from importlib import metadata
found = {"python": platform.python_version()}
for name in ("speed_metal_oxide", "spacy", "en_core_web_sm", "medspacy", "medspacy_quickumls",
             "pysimstring", "nltk"):
    try:
        found[name] = metadata.version(name)
    except metadata.PackageNotFoundError:
        found[name] = None
print(json.dumps(found))
"""


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def environment(python: Path) -> dict[str, str]:
    """Environment variables for running a conda environment's Python without activating it."""
    prefix = python.parent
    env = dict(os.environ)
    extra = [
        prefix,
        prefix / "Library/mingw-w64/bin",
        prefix / "Library/usr/bin",
        prefix / "Library/bin",
        prefix / "Scripts",
    ]
    env["PATH"] = os.pathsep.join([*(str(p) for p in extra), env.get("PATH", "")])
    env["PYTHONHASHSEED"] = "0"
    env.pop("VIRTUAL_ENV", None)
    if (prefix / "nltk_data").exists():
        env.setdefault("NLTK_DATA", str(prefix / "nltk_data"))
    return env


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 22):
            digest.update(chunk)
    return digest.hexdigest()


def index_files(path: Path) -> list[dict[str, Any]]:
    """Size and SHA-256 of every file of an index, by path relative to the repository."""
    files = sorted(p for p in (path.rglob("*") if path.is_dir() else [path]) if p.is_file())
    if path.is_file():
        files += sorted(path.parent.glob(path.name + ".*"))
    return [
        {"file": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size, "sha256": sha256(p)}
        for p in files
    ]


def machine() -> dict[str, Any]:
    out: dict[str, Any] = {
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "os": f"{platform.system()} {platform.release()} {platform.version()}",
    }
    if sys.platform == "win32":
        query = (
            "$c = Get-CimInstance Win32_Processor | Select-Object -First 1; "
            "$m = Get-CimInstance Win32_ComputerSystem; "
            "$o = Get-CimInstance Win32_OperatingSystem; "
            "@{cpu=$c.Name; cores=$c.NumberOfCores; ram_bytes=$m.TotalPhysicalMemory; "
            "os=$o.Caption; os_build=$o.BuildNumber} | ConvertTo-Json"
        )
        found = subprocess.run(
            ["powershell", "-NoProfile", "-Command", query],
            capture_output=True,
            text=True,
            check=False,
        )
        if found.returncode == 0:
            info = json.loads(found.stdout)
            out.update(
                cpu=info["cpu"].strip(),
                cores=info["cores"],
                ram_gib=round(int(info["ram_bytes"]) / 2**30, 1),
                os=f"{info['os']} (build {info['os_build']})",
            )
    return out


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True, cwd=ROOT
    ).stdout.rstrip("\n")  # keep each line's leading status columns (git status --porcelain)


def prepare(args: argparse.Namespace) -> None:
    work: Path = args.work
    pilot = common.read_json(work / "pilot.json")
    sizes = {
        "A": pilot["cells"]["A"]["n"],
        "B": pilot["cells"]["B"]["n"],
        "C": pilot["cells"]["C"]["n"],
    }
    for name in ("medmentions", "medmentions-r2"):
        folder = work / name
        folder.mkdir(parents=True, exist_ok=True)
        for file in ("docs.spacy", "docs.json"):
            shutil.copy2(ROOT / "target/m7" / file, folder / file)
    samples = work / "mimic/samples"
    samples.mkdir(parents=True, exist_ok=True)
    for file in ("discharge", "radiology"):
        shutil.copy2(ROOT / f"target/mimic/samples/probe-{file}.json.gz", samples)
    mimic_env = environment(args.python_mimic)
    subprocess.run(
        [
            str(args.python_mimic), "tools/mimic/run.py", "threshold-sample",
            "--work", str(work / "mimic"),
            "--sizes", str(sizes["C"]), str(sizes["B"]),
        ],
        check=True, cwd=ROOT, env=mimic_env,
    )  # fmt: skip
    subprocess.run(
        [str(args.python_a), str(HERE / "collect.py"), "tokens", "--work", str(work)],
        check=True,
        cwd=ROOT,
        env=environment(args.python_a),
    )
    envs = {}
    for name, python in (("smo-compare", args.python_a), ("smo-compare-p6", args.python_mimic)):
        found = subprocess.run(
            [str(python), "-c", VERSIONS_SCRIPT],
            capture_output=True,
            text=True,
            check=True,
            env=environment(python),
        )
        envs[name] = json.loads(found.stdout)
    wheels = sorted((ROOT / "target/wheels").glob("speed_metal_oxide-*.whl"))
    setup = {
        "machine": machine(),
        "environments": envs,
        "commit": git("rev-parse", "HEAD"),
        "uncommitted_changes_outside_tools": [
            line[3:]
            for line in git("status", "--porcelain").splitlines()
            if not line[3:].startswith(("tools/", "docs/notes/"))
        ],
        "wheel": [{"file": w.name, "sha256": sha256(w)} for w in wheels],
        "indexes": {
            "smo": index_files(ROOT / SMO_INDEX),
            "quickumls": index_files(ROOT / QUICKUMLS_INDEX),
        },
        "sizes": sizes,
        "settings": {
            "umls": "2026AB",
            "semantic_types": "all (--filter none in cell A)",
            "window": 5,
            "min_match_length": 3,
            "overlapping_criteria": "score",
            "best_match": True,
            "syntax_rules": True,
            "lowercase_index": True,
            "keep_uppercase": False,
            "stopwords": "QuickUMLS's",
            "smo_options": "defaults (stop_at_invalid_middle and rank_by_similarity on)",
            "pythonhashseed": 0,
            "affinity": AFFINITY,
            "time_limit_seconds": args.time_limit,
        },
    }
    common.write_json(work / "setup.json", setup)
    print(json.dumps(setup["environments"], indent=1), file=sys.stderr)


COMPAT = "smo-compat"  # Speed Metal Oxide with QuickUMLS's span and entry-order rules
COMPAT_FACTOR = 1.2  # estimate: compat runs take about this much longer than the defaults


def plan(series: str = "main") -> list[dict[str, Any]]:
    """main: the 42 runs in shuffled order, then the 18 repeats in shuffled order.
    compat: Speed Metal Oxide with --compat in every cell at every threshold (21), shuffled."""
    if series == "compat":
        runs = [
            {"cell": c, "engine": COMPAT, "threshold": t, "repeat": 1}
            for c in common.CELLS
            for t in common.THRESHOLDS
        ]
        random.Random(f"{common.SEED}-compat").shuffle(runs)
        return runs
    main = [
        {"cell": c, "engine": e, "threshold": t, "repeat": 1}
        for c in common.CELLS
        for e in common.ENGINES
        for t in common.THRESHOLDS
    ]
    random.Random(common.SEED).shuffle(main)
    again = [
        {"cell": c, "engine": e, "threshold": t, "repeat": 2}
        for c in common.CELLS
        for e in common.ENGINES
        for t in common.REPEATED
    ]
    random.Random(f"{common.SEED}-repeats").shuffle(again)
    return main + again


def estimate_of(estimates: dict[str, float], item: dict[str, Any]) -> float:
    """The pilot's estimate for a run; compat runs scale Speed Metal Oxide's."""
    if item["engine"] == COMPAT:
        return COMPAT_FACTOR * estimates[run_name(item | {"engine": "smo", "repeat": 1})]
    return estimates[run_name(item | {"repeat": 1})]


def run_name(item: dict[str, Any]) -> str:
    name = f"{item['cell']}-{item['engine']}-{common.threshold_name(item['threshold'])}"
    return name + (f"-r{item['repeat']}" if item["repeat"] > 1 else "")


def is_complete(work: Path, item: dict[str, Any]) -> bool:
    if item["cell"] == "A":
        path = collect.accuracy_path(work, item["engine"], item["threshold"], item["repeat"])
        return path.exists() and common.read_json(path)["meta"]["complete"]
    folder = collect.mimic_path(
        work, item["cell"], item["engine"], item["threshold"], item["repeat"]
    )
    sessions = folder / "sessions.json"
    return sessions.exists() and bool(common.read_json(sessions)[-1]["complete"])


def command(args: argparse.Namespace, item: dict[str, Any], estimate: float) -> list[str]:
    engine, threshold = item["engine"], str(item["threshold"])
    compat = ["--compat"] if engine == COMPAT else []
    engine = "smo" if engine == COMPAT else engine
    if item["cell"] == "A":
        work = args.work / (
            "medmentions" if item["repeat"] == 1 else f"medmentions-r{item['repeat']}"
        )
        return [
            str(args.python_a), "tools/accuracy/run.py", "run",
            "--engine", engine,
            "--index", QUICKUMLS_INDEX if engine == "quickumls" else SMO_INDEX,
            "--label", "all", "--filter", "none", "--work", str(work),
            "--thresholds", threshold, "--count", str(args.sizes["A"]),
            "--budget", str(int(args.time_limit)), "--step-limit", "0", "--affinity", AFFINITY,
            *compat,
        ]  # fmt: skip
    index = (
        ["--quickumls-index", QUICKUMLS_INDEX]
        if engine == "quickumls"
        else ["--smo-index", SMO_INDEX]
    )
    return [
        str(args.python_mimic), "tools/mimic/run.py", "threshold",
        "--work", str(args.work / "mimic"), "--engine", engine, *index,
        "--threshold", threshold, "--file", common.MIMIC_FILE[item["cell"]],
        "--repeat", str(item["repeat"]),
        "--time-limit", str(int(args.time_limit)), "--estimate", str(int(estimate)),
        *compat,
    ]  # fmt: skip


def alert(work: Path, message: str) -> None:
    line = f"{now_utc()} ALERT: {message}"
    print(line, file=sys.stderr, flush=True)
    with (work / "alerts.log").open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def run_all(args: argparse.Namespace) -> None:
    work: Path = args.work
    pilot = common.read_json(work / "pilot.json")
    args.sizes = common.read_json(work / "setup.json")["sizes"]
    estimates = pilot["estimate"]["per_run_seconds"]
    log_path = work / ("measure.json" if args.series == "main" else f"measure-{args.series}.json")
    record = common.read_json(log_path) if log_path.exists() else {"runs": []}
    record.setdefault("started_utc", now_utc())
    items = plan(args.series)
    record["order"] = [run_name(i) for i in items]
    total_estimate = sum(estimate_of(estimates, i) for i in items)
    step_started = time.perf_counter()
    step_alerted = False
    (work / "logs").mkdir(parents=True, exist_ok=True)
    for position, item in enumerate(items, start=1):
        name = run_name(item)
        estimate = estimate_of(estimates, item)
        if is_complete(work, item):
            print(f"[{position}/{len(items)}] {name}: already complete", file=sys.stderr)
            continue
        python = args.python_a if item["cell"] == "A" else args.python_mimic
        started_utc = now_utc()
        started = time.perf_counter()
        print(
            f"[{position}/{len(items)}] {started_utc} start {name}, estimate "
            f"{estimate / 60:.1f} min",
            file=sys.stderr,
            flush=True,
        )
        with (work / "logs" / f"{name}.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                command(args, item, estimate),
                cwd=ROOT,
                env=environment(python),
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            alerted = False
            while process.poll() is None:
                time.sleep(POLL_SECONDS)
                elapsed = time.perf_counter() - started
                if not alerted and elapsed > OVERRUN * estimate:
                    alerted = True
                    alert(work, f"{name} at {elapsed / 60:.1f} min, over 1.5x its estimate "
                                f"of {estimate / 60:.1f} min")  # fmt: skip
                step = time.perf_counter() - step_started
                if not step_alerted and step > OVERRUN * total_estimate:
                    step_alerted = True
                    alert(work, f"step 3 at {step / 3600:.2f} h, over 1.5x its estimate of "
                                f"{total_estimate / 3600:.2f} h")  # fmt: skip
                if elapsed > args.time_limit + 600:
                    process.kill()
                    alert(work, f"{name} killed after {elapsed / 60:.1f} min")
        elapsed = time.perf_counter() - started
        entry = {
            "run": name,
            "position": position,
            "started_utc": started_utc,
            "ended_utc": now_utc(),
            "seconds": round(elapsed, 1),
            "estimate_seconds": round(estimate, 1),
            "exit_code": process.returncode,
        }
        record["runs"].append(entry)
        common.write_json(log_path, record)
        print(
            f"[{position}/{len(items)}] {name}: {elapsed / 60:.1f} min, exit {process.returncode}",
            file=sys.stderr,
            flush=True,
        )
        if process.returncode or not is_complete(work, item):
            alert(work, f"{name} failed or is incomplete; stopping (see logs/{name}.log)")
            raise SystemExit(1)
    record["ended_utc"] = now_utc()
    common.write_json(log_path, record)
    print(f"all {len(items)} runs complete", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("command", choices=("prepare", "run", "plan"))
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--python-a", type=Path, help="smo-compare's python (cell A)")
    parser.add_argument("--python-mimic", type=Path, help="smo-compare-p6's python (cells B, C)")
    parser.add_argument("--time-limit", type=float, default=TIME_LIMIT, help="seconds per run")
    parser.add_argument(
        "--series", choices=("main", "compat"), default="main", help="for run and plan"
    )
    args = parser.parse_args()
    if args.command == "plan":
        for position, item in enumerate(plan(args.series), start=1):
            print(position, run_name(item))
        return
    if not args.python_a or not args.python_mimic:
        parser.error("give --python-a and --python-mimic")
    if args.command == "prepare":
        prepare(args)
    else:
        run_all(args)


if __name__ == "__main__":
    main()
