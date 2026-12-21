"""Thread scaling of the Python API (R2.7, P4): throughput of one shared Matcher at 1 to N threads.

Usage, from the repository root after ``uv sync``:

    uv run python tools/retrieval-eval/python_threads.py \
        target/retrieval-eval/synthetic-1000000.mantis
    uv run python tools/retrieval-eval/python_threads.py <index> 0.9     # another threshold

Matches the first 50 MedMentions abstracts (fetched by tools/medmentions/fetch.py) at Jaccard 0.7
(or the threshold given) and the other default options on every thread, and prints one Markdown
table row per thread count. Only aggregate numbers are printed.
"""

import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The default when the committed results were measured (before M10b raised it to 0.9). An
# optional second argument overrides it.
THRESHOLD = 0.7
sys.path.insert(0, str(ROOT / "tools/medmentions"))

from pubtator import read  # noqa: E402

from mantis_extractor import Matcher  # noqa: E402

CORPUS = ROOT / "tools/medmentions/data/full/data/corpus_pubtator.txt"
DOCUMENTS = 50


def run(matcher: Matcher, texts: list[str], threads: int, threshold: float) -> float:
    """Every thread matches every text once. Returns documents per second."""
    start = threading.Barrier(threads + 1)

    def work() -> None:
        start.wait()
        for text in texts:
            matcher.match(text, threshold=threshold)

    workers = [threading.Thread(target=work) for _ in range(threads)]
    for worker in workers:
        worker.start()
    start.wait()
    began = time.perf_counter()
    for worker in workers:
        worker.join()
    return threads * len(texts) / (time.perf_counter() - began)


def main() -> None:
    pointer = Path(sys.argv[1])
    threshold = float(sys.argv[2]) if len(sys.argv) > 2 else THRESHOLD  # noqa: PLR2004
    texts = [doc.text for doc in read(CORPUS)[:DOCUMENTS]]
    matcher = Matcher.open(pointer)
    for text in texts:
        matcher.match(text, threshold=threshold)
    cores = os.cpu_count() or 8
    counts = [n for n in (1, 2, 4, 8, 16, 24, 32) if n <= cores]
    base = 0.0
    print("| Threads | Documents/s | Speed-up | Efficiency |")
    print("|---:|---:|---:|---:|")
    for threads in counts:
        rate = run(matcher, texts, threads, threshold)
        base = base or rate
        print(f"| {threads} | {rate:.1f} | {rate / base:.2f} | {rate / base / threads:.0%} |")


if __name__ == "__main__":
    main()
