"""Run a command and report its wall time and peak memory as one JSON line (Windows).

Used for the M10a full-UMLS builds, where the builder is a separate program (the CLI, or
QuickUMLS's installer). The command's own output goes to the files given, never to this
script's output, so nothing the builder prints (which may hold vocabulary text) is echoed.

    python tools/retrieval-eval/measure_command.py --label mantis-build --out <json> \
        --stdout <log> -- <command> [args...]

Peaks come from the process's own counters (PeakWorkingSetSize and PeakPagefileUsage, which
is peak private memory), read through the process handle after it exits. Child processes of
the command aren't counted; both builders measured here run in one process.
"""

import argparse
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path


class _Counters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("page_fault_count", ctypes.c_uint32),
        ("peak_working_set_size", ctypes.c_size_t),
        ("working_set_size", ctypes.c_size_t),
        ("quota_peak_paged_pool_usage", ctypes.c_size_t),
        ("quota_paged_pool_usage", ctypes.c_size_t),
        ("quota_peak_non_paged_pool_usage", ctypes.c_size_t),
        ("quota_non_paged_pool_usage", ctypes.c_size_t),
        ("pagefile_usage", ctypes.c_size_t),
        ("peak_pagefile_usage", ctypes.c_size_t),
    ]


def _peaks(handle: int) -> tuple[float, float]:
    """Peak working set and peak private memory of a process, in MiB."""
    counters = _Counters()
    counters.cb = ctypes.sizeof(_Counters)
    kernel32 = ctypes.WinDLL("kernel32")
    ok = kernel32.K32GetProcessMemoryInfo(
        ctypes.c_void_p(handle), ctypes.byref(counters), counters.cb
    )
    if not ok:
        return float("nan"), float("nan")
    return counters.peak_working_set_size / 2**20, counters.peak_pagefile_usage / 2**20


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    parser.add_argument("--out", type=Path, required=True, help="JSON file for the result")
    parser.add_argument("--stdout", type=Path, required=True, help="file for the command's output")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if sys.platform != "win32" or not command:
        parser.error("needs Windows and a command after --")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.stdout.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    with args.stdout.open("wb") as log:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT
        )
        returncode = process.wait()
        seconds = time.perf_counter() - started
        handle = int(process._handle)  # type: ignore[attr-defined]
        peak_working_set, peak_private = _peaks(handle)
    result = {
        "label": args.label,
        "returncode": returncode,
        "seconds": round(seconds, 1),
        "peak_working_set_mib": round(peak_working_set),
        "peak_private_mib": round(peak_private),
    }
    args.out.write_text(json.dumps(result) + "\n", encoding="utf-8")
    print(json.dumps(result))
    sys.exit(returncode)


if __name__ == "__main__":
    main()
