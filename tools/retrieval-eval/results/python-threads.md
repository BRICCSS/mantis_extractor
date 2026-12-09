### Python threads, synthetic 1000000 terms

One `Matcher` shared by every thread through the Python API (`uv run python tools/retrieval-eval/python_threads.py`).

| Threads | Documents/s | Speed-up | Efficiency |
|---:|---:|---:|---:|
| 1 | 124.8 | 1.00 | 100% |
| 2 | 238.8 | 1.91 | 96% |
| 4 | 456.7 | 3.66 | 92% |
| 8 | 818.9 | 6.56 | 82% |
| 16 | 1213.4 | 9.73 | 61% |
| 24 | 1409.2 | 11.29 | 47% |
