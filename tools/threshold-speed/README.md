# Speed against threshold (X2)

Charts of QuickUMLS's and Speed Metal Oxide's matching time against the Jaccard threshold. Proposal and reading of the results: [docs/notes/X2-threshold-speed-proposal.md](../../docs/notes/X2-threshold-speed-proposal.md).

- `existing.csv`: per-document times already published by M7, M10a and X1, with the source of each row. Aggregate numbers only.
- `plot.py`: draws `speedup.svg` (QuickUMLS time ÷ Speed Metal Oxide time) and `times.svg` (time per document, log scale) from such a CSV. It uses only the standard library, so it runs in the uv environment or in either conda environment.

```console
uv run python tools/threshold-speed/plot.py tools/threshold-speed/existing.csv \
    --out tools/threshold-speed/results --title "Existing measurements"
```

CSV columns: `series`, `threshold`, `statistic` (`mean` or `median`), `quickumls_ms`, `smo_ms` (per document), `documents`, `source`. One row per series and threshold, and at most three series per file.
