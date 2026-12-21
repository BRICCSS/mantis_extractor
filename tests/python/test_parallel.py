"""Long-running thread tests (R2.7, R7.1). Skipped unless pytest gets ``--run-slow``."""

import threading
import time
from pathlib import Path

import pytest

from mantis_extractor import Matcher, build_index

FIXTURES = Path(__file__).resolve().parents[2] / "crates/core/tests/fixtures/synthetic"
TEXT = "the amber spindlx, cinder whorl and zzzzy drovex; " * 3000
THREADS = 4
CALLS = 3
# With the GIL released, four threads should finish four times the work in well under twice
# the time of one thread. Holding the GIL would make it about four times.
MIN_SPEEDUP = 1.5


@pytest.fixture
def matcher(tmp_path: Path) -> Matcher:
    pointer = tmp_path / "fixture.mantis"
    build_index(FIXTURES / "MRCONSO.RRF", FIXTURES / "MRSTY.RRF", pointer)
    return Matcher.open(pointer)


def run_threads(matcher: Matcher, threads: int) -> tuple[float, list[tuple[int, float, float]]]:
    """Run CALLS matches on each thread at once. Returns wall time and (thread, start, end)."""
    intervals: list[tuple[int, float, float]] = []
    lock = threading.Lock()
    start = threading.Barrier(threads)
    expected = matcher.match(TEXT, threshold=0.5)
    errors: list[str] = []

    def work(index: int) -> None:
        start.wait()
        for _ in range(CALLS):
            begun = time.perf_counter()
            found = matcher.match(TEXT, threshold=0.5)
            ended = time.perf_counter()
            if [[e.to_dict() for e in g] for g in found] != [
                [e.to_dict() for e in g] for g in expected
            ]:
                errors.append(f"thread {index} got different results")
            with lock:
                intervals.append((index, begun, ended))

    workers = [threading.Thread(target=work, args=(i,)) for i in range(threads)]
    began = time.perf_counter()
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert not errors, errors
    return time.perf_counter() - began, intervals


@pytest.mark.slow
def test_threads_calling_match_overlap_in_time(matcher: Matcher) -> None:
    # R2.7: matches on different threads run at the same time, because match releases the GIL.
    one, _ = run_threads(matcher, 1)
    wall, intervals = run_threads(matcher, THREADS)
    overlaps = 0
    for i, (thread_a, start_a, end_a) in enumerate(intervals):
        for thread_b, start_b, end_b in intervals[i + 1 :]:
            shared = min(end_a, end_b) - max(start_a, start_b)
            shorter = min(end_a - start_a, end_b - start_b)
            if thread_a != thread_b and shared > shorter / 2:
                overlaps += 1
    speedup = THREADS * one / wall
    print(f"{THREADS} threads: {speedup:.2f}x the throughput of one; {overlaps} overlapping pairs")
    assert overlaps >= THREADS - 1
    assert speedup > MIN_SPEEDUP
