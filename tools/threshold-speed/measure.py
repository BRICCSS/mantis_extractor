"""Task X2 step 3: prepare the work folder, record the setup, and run every measurement.

    uv run python tools/threshold-speed/measure.py prepare --python-a <mantis-compare python> \
        --python-mimic <mantis-compare-p6 python>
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

`--series builds` (task X3) runs QuickUMLS once and Mantis Extractor once per `--build
NAME=SITE[@FILTER]`, all in one shuffled order with the same repeats. SITE is a folder that holds
one installed wheel; it goes first on PYTHONPATH. FILTER sets MANTIS_EXTRACTOR_X3_FILTER, which X3's
experimental build reads. Each engine or build has its own folder under --work, laid out as
target/x2; `collect.py builds` pairs them. `--deadline` starts no run whose estimate ends later,
and `--wait-idle` waits for an idle CPU before each run and records the load.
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
MANTIS_INDEX = "target/m10a/mantis/umls-2026AB.mantis"
QUICKUMLS_INDEX = "target/m10a/quickumls-index"
AFFINITY = "0x4"  # logical CPU 2, a P-core, as the X1 probe
TIME_LIMIT = 45 * 60.0
OVERRUN = 1.5
POLL_SECONDS = 5.0
VERSIONS_SCRIPT = """
import json, platform
from importlib import metadata
found = {"python": platform.python_version()}
for name in ("mantis_extractor", "spacy", "en_core_web_sm", "medspacy", "medspacy_quickumls",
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
    for name, python in (
        ("mantis-compare", args.python_a),
        ("mantis-compare-p6", args.python_mimic),
    ):
        found = subprocess.run(
            [str(python), "-c", VERSIONS_SCRIPT],
            capture_output=True,
            text=True,
            check=True,
            env=environment(python),
        )
        envs[name] = json.loads(found.stdout)
    wheels = sorted((ROOT / "target/wheels").glob("mantis_extractor-*.whl"))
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
            "mantis": index_files(ROOT / MANTIS_INDEX),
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
            "mantis_options": "defaults (stop_at_invalid_middle and rank_by_similarity on)",
            "pythonhashseed": 0,
            "affinity": AFFINITY,
            "time_limit_seconds": args.time_limit,
        },
    }
    common.write_json(work / "setup.json", setup)
    print(json.dumps(setup["environments"], indent=1), file=sys.stderr)


def prepare_builds(args: argparse.Namespace) -> None:
    """One folder per engine and build under --work, with X2's inputs, estimates and setup."""
    source, work = args.source, args.work
    names = ["quickumls", *(b["name"] for b in args.build)]
    for name in names:
        for part in ("medmentions", "medmentions-r2"):
            (work / name / part).mkdir(parents=True, exist_ok=True)
            for file in ("docs.spacy", "docs.json"):
                shutil.copy2(source / part / file, work / name / part / file)
        shutil.copytree(source / "mimic/samples", work / name / "mimic/samples", dirs_exist_ok=True)
        shutil.copy2(source / "medmentions-tokens.json", work / name)
    shutil.copy2(source / "pilot.json", work)
    setup = common.read_json(source / "setup.json")
    # The environments hold no wheel of ours that is used here: every build comes from its folder.
    setup["environments"] = {
        env: {k: v for k, v in versions.items() if k != "mantis_extractor"}
        for env, versions in setup["environments"].items()
    }
    setup["commit"] = git("rev-parse", "HEAD")
    setup["uncommitted_changes_outside_tools"] = [
        line[3:]
        for line in git("status", "--porcelain").splitlines()
        if not line[3:].startswith(("tools/", "docs/notes/"))
    ]
    setup.pop("wheel", None)
    setup["builds"] = {
        b["name"]: {
            "filter": b["filter"],
            "extension_sha256": [
                sha256(p) for p in sorted((Path(b["site"]) / "mantis_extractor").glob("_core*"))
                if p.suffix in (".pyd", ".so")
            ],
        }
        for b in args.build
    }  # fmt: skip
    setup["indexes"]["mantis"] = index_files(ROOT / args.mantis_index)
    setup["settings"]["time_limit_seconds"] = args.time_limit
    common.write_json(work / "setup.json", setup)


COMPAT = "mantis-compat"  # Mantis Extractor with QuickUMLS's span and entry-order rules
COMPAT_FACTOR = 1.2  # estimate: compat runs take about this much longer than the defaults
FILTER_VARIABLE = "MANTIS_EXTRACTOR_X3_FILTER"  # read by X3's experimental build only
IDLE_PERCENT = 5.0
IDLE_WAIT = 120.0  # seconds to wait for an idle CPU before a run starts anyway
OUT_OF_TIME = 75  # exit code: stopped before a run that would end after --deadline


def parse_build(text: str) -> dict[str, Any]:
    """NAME=SITE[@FILTER], as given to --build."""
    name, _, rest = text.partition("=")
    site, _, tag = rest.partition("@")
    if not name.isalnum() or name == "quickumls" or not site:
        raise argparse.ArgumentTypeError("expected NAME=SITE[@FILTER], NAME letters and digits")
    return {"name": name, "site": site, "filter": tag or None}


def plan_builds(names: list[str]) -> list[dict[str, Any]]:
    """QuickUMLS and every build in every cell at every threshold, then the repeats; shuffled."""
    engines = [("quickumls", None), *(("mantis", name) for name in names)]

    def runs(thresholds: tuple[float, ...], repeat: int) -> list[dict[str, Any]]:
        return [
            {"cell": c, "engine": e, "build": b, "threshold": t, "repeat": repeat}
            for c in common.CELLS
            for e, b in engines
            for t in thresholds
        ]

    main, again = runs(common.THRESHOLDS, 1), runs(common.REPEATED, 2)
    random.Random(f"{common.SEED}-builds").shuffle(main)
    random.Random(f"{common.SEED}-builds-repeats").shuffle(again)
    return main + again


def run_work(work: Path, item: dict[str, Any]) -> Path:
    """The folder a run writes to: --work, or the engine's or build's own one under it."""
    return work / (item["build"] or item["engine"]) if "build" in item else work


def build_environment(env: dict[str, str], build: dict[str, Any] | None) -> dict[str, str]:
    """Select a build: its folder first on PYTHONPATH, and its filter data if it has any."""
    out = dict(env)
    out.pop(FILTER_VARIABLE, None)
    if build is None:
        return out
    site = str(Path(build["site"]).resolve())
    out["PYTHONPATH"] = os.pathsep.join(p for p in (site, env.get("PYTHONPATH", "")) if p)
    if build["filter"]:
        out[FILTER_VARIABLE] = build["filter"]
    return out


def cpu_load() -> float | None:
    """The whole machine's CPU load in percent over one second (Windows), else None."""
    if sys.platform != "win32":
        return None
    query = (
        "(Get-Counter '\\Processor(_Total)\\% Processor Time' -SampleInterval 1)"
        ".CounterSamples[0].CookedValue.ToString([cultureinfo]::InvariantCulture)"
    )
    found = subprocess.run(
        ["powershell", "-NoProfile", "-Command", query], capture_output=True, text=True, check=False
    )
    try:
        return round(float(found.stdout.strip()), 1)
    except ValueError:
        return None


def wait_idle() -> float | None:
    """Wait up to IDLE_WAIT for the CPU to be idle; the load the run starts at."""
    started = time.perf_counter()
    while True:
        load = cpu_load()
        if load is None or load <= IDLE_PERCENT or time.perf_counter() - started > IDLE_WAIT:
            return load
        time.sleep(2)


def plan(series: str = "main") -> list[dict[str, Any]]:
    """main: the 42 runs in shuffled order, then the 18 repeats in shuffled order.
    compat: Mantis Extractor with --compat in every cell at every threshold (21), shuffled."""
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
    """The pilot's estimate for a run; compat runs scale Mantis Extractor's."""
    if item["engine"] == COMPAT:
        return COMPAT_FACTOR * estimates[run_name(item | {"engine": "mantis", "repeat": 1})]
    return estimates[run_name(item | {"repeat": 1, "build": None})]


def run_name(item: dict[str, Any]) -> str:
    engine = f"{item['engine']}-{item['build']}" if item.get("build") else item["engine"]
    name = f"{item['cell']}-{engine}-{common.threshold_name(item['threshold'])}"
    return name + (f"-r{item['repeat']}" if item["repeat"] > 1 else "")


def is_complete(work: Path, item: dict[str, Any]) -> bool:
    work = run_work(work, item)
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
    engine = "mantis" if engine == COMPAT else engine
    folder = run_work(args.work, item)
    if item["cell"] == "A":
        work = folder / ("medmentions" if item["repeat"] == 1 else f"medmentions-r{item['repeat']}")
        return [
            str(args.python_a), "tools/accuracy/run.py", "run",
            "--engine", engine,
            "--index", QUICKUMLS_INDEX if engine == "quickumls" else args.mantis_index,
            "--label", "all", "--filter", "none", "--work", str(work),
            "--thresholds", threshold, "--count", str(args.sizes["A"]),
            "--budget", str(int(args.time_limit)), "--step-limit", "0", "--affinity", AFFINITY,
            *compat,
        ]  # fmt: skip
    index = (
        ["--quickumls-index", QUICKUMLS_INDEX]
        if engine == "quickumls"
        else ["--mantis-index", args.mantis_index]
    )
    return [
        str(args.python_mimic), "tools/mimic/run.py", "threshold",
        "--work", str(folder / "mimic"), "--engine", engine, *index,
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


def run_all(args: argparse.Namespace) -> None:  # noqa: PLR0915 - one loop, end to end
    work: Path = args.work
    pilot = common.read_json(work / "pilot.json")
    args.sizes = common.read_json(work / "setup.json")["sizes"]
    estimates = pilot["estimate"]["per_run_seconds"]
    log_path = work / ("measure.json" if args.series == "main" else f"measure-{args.series}.json")
    record = common.read_json(log_path) if log_path.exists() else {"runs": []}
    record.setdefault("started_utc", now_utc())
    builds = {b["name"]: b for b in args.build}
    items = plan_builds(list(builds)) if args.series == "builds" else plan(args.series)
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
        if args.deadline and time.time() + estimate > args.deadline:
            alert(work, f"{name} would end after the deadline; stopping before it")
            raise SystemExit(OUT_OF_TIME)
        load = wait_idle() if args.wait_idle else None
        python = args.python_a if item["cell"] == "A" else args.python_mimic
        env = environment(python)
        if args.series == "builds":
            env = build_environment(env, builds.get(item["build"]))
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
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            alerted = False
            while process.poll() is None:
                time.sleep(args.poll)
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
        if load is not None:
            entry["cpu_load_before_percent"] = load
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
    parser.add_argument("--python-a", type=Path, help="mantis-compare's python (cell A)")
    parser.add_argument("--python-mimic", type=Path, help="mantis-compare-p6's python (cells B, C)")
    parser.add_argument("--time-limit", type=float, default=TIME_LIMIT, help="seconds per run")
    parser.add_argument(
        "--series", choices=("main", "compat", "builds"), default="main", help="for run and plan"
    )
    parser.add_argument(
        "--build", type=parse_build, action="append", default=[], metavar="NAME=SITE[@FILTER]",
        help="with --series builds: a Mantis Extractor build to run (repeat the option)",
    )  # fmt: skip
    parser.add_argument(
        "--source", type=Path, default=WORK, help="prepare --series builds: X2's work folder"
    )
    parser.add_argument("--mantis-index", default=MANTIS_INDEX, help="default: M10a's UMLS index")
    parser.add_argument("--deadline", type=float, help="start no run that would end later (epoch)")
    parser.add_argument("--wait-idle", action="store_true", help="wait for an idle CPU before runs")
    parser.add_argument("--poll", type=float, default=POLL_SECONDS, help="seconds between checks")
    args = parser.parse_args()
    if (args.series == "builds") != bool(args.build):
        parser.error("--series builds and --build go together")
    if args.command == "plan":
        names = [b["name"] for b in args.build]
        items = plan_builds(names) if args.series == "builds" else plan(args.series)
        for position, item in enumerate(items, start=1):
            print(position, run_name(item))
        return
    if args.command == "prepare" and args.series == "builds":
        prepare_builds(args)
        return
    if not args.python_a or not args.python_mimic:
        parser.error("give --python-a and --python-mimic")
    if args.command == "prepare":
        prepare(args)
    else:
        run_all(args)


if __name__ == "__main__":
    main()
