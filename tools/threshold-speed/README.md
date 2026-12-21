# Speed against threshold (X2)

Charts of QuickUMLS's and Mantis Extractor's matching time against the Jaccard threshold. Proposal and reading of the results: [docs/notes/X2-threshold-speed-proposal.md](../../docs/notes/X2-threshold-speed-proposal.md).

- `existing.csv`: per-document times already published by M7, M10a and X1, with the source of each row. Aggregate numbers only.
- `plot.py`: draws `speedup.svg` (QuickUMLS time ÷ Mantis Extractor time) and `times.svg` (time per document, log scale) from such a CSV. It uses only the standard library, so it runs in the uv environment or in either conda environment.

```console
uv run python tools/threshold-speed/plot.py tools/threshold-speed/existing.csv \
    --out tools/threshold-speed/results --title "Existing measurements"
```

CSV columns: `series`, `threshold`, `statistic` (`mean` or `median`), `quickumls_ms`, `mantis_ms` (per document), `documents`, `source`. One row per series and threshold, and at most three series per file.

CSV columns: optional `ci_low` and `ci_high` (the speedup's interval) are drawn as whiskers on `speedup.svg`. `--length <csv>` adds `length.svg`, the speedup by document-length bucket, from a CSV with columns `threshold`, `bucket_index`, `bucket`, `documents`, `speedup` (at most three thresholds).

## Task X2

Task: [docs/tasks/X2-threshold-speed.md](../../docs/tasks/X2-threshold-speed.md). Notes: [docs/notes/X2-threshold-speed.md](../../docs/notes/X2-threshold-speed.md). Results: [results/x2/summary.md](results/x2/summary.md).

| File | What it does |
|---|---|
| `pilot.py` | Step 2: sample sizes from the saved M7 and X1 runs, and an estimate of step 3. Writes `target/x2/pilot.json`. |
| `measure.py` | Step 3: `prepare` (work folders, the MIMIC threshold sample, setup record) and `run` (the 42 shuffled runs and 18 repeats, each pinned to logical CPU 2, with a time limit and overrun alerts). |
| `collect.py` | Step 4: pairs the runs, computes speedups, intervals, slopes, length buckets and repeats, writes `results/x2` and checks it. `collect.py tokens` (in `mantis-compare`) counts cell A's spaCy tokens. |
| `common.py` | Reading saved runs, and the statistics the three share. |

From the repository root, with both conda environments from [tools/compare](../compare/README.md), a release wheel installed in each, and the M10a indexes, M7's saved parse and runs, and X1's probe samples and runs under `target/`:

```console
A=<mantis-compare python>; M=<mantis-compare-p6 python>
uv run python tools/threshold-speed/pilot.py
uv run python tools/threshold-speed/measure.py prepare --python-a $A --python-mimic $M
uv run python tools/threshold-speed/measure.py run --python-a $A --python-mimic $M
uv run python tools/threshold-speed/measure.py run --series compat --python-a $A --python-mimic $M
uv run python tools/threshold-speed/collect.py
```

`--series compat` runs Mantis Extractor again with `--compat` in every cell at every threshold (21 runs); `collect.py` then adds a compat section, `speedup-compat.csv`, `speedup-compat.svg` and `times-compat.svg`. `plot.py --suffix=-compat` names the charts.

`--series builds` (task X3) compares several builds of Mantis Extractor with each other and with one set of QuickUMLS runs; the docstrings of `measure.py` and `collect.py` give the commands. Results: [results/x3/summary.md](results/x3/summary.md), and [results/m11/summary.md](results/m11/summary.md) for the library with the prefix filter (M11, `--builds lib`).

Everything per document stays under `target/x2/` (git-ignored); `results/x2` holds aggregates only.

```console
uv run pytest tools/threshold-speed/tests
```
