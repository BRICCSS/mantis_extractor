# X6 notes: index build time, memory and size against QuickUMLS

**This was a reduced first pass** (the maintainer's decision, 2026-12-21, in the task's [Reduced scope](../tasks/X6-index-build-comparison.md#reduced-scope-for-the-first-pass)): one pair of builds, Q1 then M1, instead of three alternating pairs.
- **Dropped:** Q2, M2, Q3 and M3, and the byte-identical comparison of three Mantis Extractor builds.
- **Cited instead:** M11's three Mantis Extractor builds and one QuickUMLS install ([m11.md](../../tools/retrieval-eval/results/m11.md#building-the-umls-index)), which give "at least two builds per engine". With one new Mantis Extractor build, its counts and size are compared with M11's. Its data file was also compared with an untimed build from the same commit (below).

**Status:** done (2026-12-21). Result: [tools/retrieval-eval/results/umls-2026AB-build.md](../../tools/retrieval-eval/results/umls-2026AB-build.md).

## Summary

- **QuickUMLS's install took 9.5 times as long as Mantis Extractor's build:** 1,064.3 s against 112.6 s. M11's night gave 10.2–10.8×, so the two nights give 9.5–10.8×.
- **Mantis Extractor's index is 75% of QuickUMLS's size on disk:** 3,486 against 4,640 MiB, the same sizes as in M11.
- **Peak memory:** 9,737 against 15,641 MiB private (62%), and 7,971 against 14,762 MiB working set (54%).
- **Every check passed.** Both builds exited with 0. The Mantis Extractor index has the prefix filter, 8,463,997 terms and 3,549,700 concepts, which equal the distinct English CUIs. QuickUMLS inserted 10,906,659 rows, which equal the English rows. The Mantis Extractor data file is byte-identical to the setup session's untimed build from the same commit (SHA-256 `77452413327c658e…`).
- **Both README claims hold** (below).
- **This night was faster than M11's.** Tonight's builds (112.6 s and 1,064 s) are close to M11's afternoon build (112 s) and M10a's install (1,036 s), and M11 found its build night about 30% slow. The ratio barely moves with the night's speed.

## Commit and builds

- Commit `9ca1bb12176a1bf477941f6dfaed0fa3d0ee0fb9`, which is `dd71e2f` plus task-file edits only. Nothing under `crates/`, `python/`, the Cargo files, `pyproject.toml` or `uv.lock` differs, so the CLI built at `dd71e2f` by the setup session (`target/setup/setup.md`, not committed) was used without rebuilding. Its SHA-256 (`c9d84f33…`) was checked again before the night and after the AGENTS.md commands.
- QuickUMLS in `mantis-compare`: Python 3.11.9, medspacy_quickumls 3.2, pysimstring 1.3.0, backend `unqlite` (medspacy-unqlite 0.9.8).

## The night

All times local, 2026-12-21. Each timed step waited for the whole machine's CPU load to be 5% or less over one second (as `measure.py --wait-idle`), and logged it. One step ran at a time; nothing else ran during a build. Log: `target/overnight/log.md`; driver: `target/overnight/driver.py` (both under `target/`, not committed).

| Step | Estimate | Actual | Start |
|---|---:|---:|---|
| Warm read of MRCONSO and MRSTY, with the input counts (untimed) | | 11 s | 20:04 |
| Preflight: each command on the synthetic fixture (untimed) | | 2 s | 20:04 |
| Q1, QuickUMLS install | 25 min (M11; M10a: 17) | **17.7 min** (1,064.3 s) | 20:07 |
| `stopwords.json` from Q1 (untimed) | | 2 s | 20:24 |
| Reference probe 1 | 45 s | 30.3 s | 20:25 |
| M1, Mantis Extractor build | 140–148 s | **112.6 s** | 20:25 |
| (X4 run 8 and X5, see their notes) | | | 20:27–21:09 |
| Reference probe 2 | 45 s | 32.1 s | 21:09 |

No step passed 1.5 times its estimate. The task estimated about 1.5 hours for three pairs; one pair took 21 minutes.

## Reference probes

`retrieval-eval profile-loop --index target/m10a/mantis/umls-2026AB.mantis --medmentions tools/medmentions/data/full/data/corpus_pubtator.txt --stopwords target/m10a/stopwords.json --docs 50 --threshold 0.9 --seconds 30`, pinned with `cmd /c start "" /b /wait /affinity 4`. The index is the setup session's build, byte-identical to M1.

| Probe | Passes of 50 abstracts | Seconds | ms per abstract | Groups per pass |
|---|---:|---:|---:|---:|
| 1, after Q1, before M1 (20:25) | 364 | 30.1 | 1.654 | 5,547 |
| 2, after X5, at the end (21:10) | 363 | 30.0 | 1.653 | 5,547 |

The tool prints 1.7 ms; the figures above divide the seconds by the documents matched. M11's figure at 0.9 with the filter is 1.64 ms. The machine ran at the same speed all night. The same probes serve X4 and X5.

## The README's claims

[README.md](../../README.md) says: "Building indexes for concepts is also about 10x faster, using about three quarters of the size on disk."

- **"about 10x faster": holds.** Tonight's ratio is 9.5×, and M11's night gave 10.2–10.8×. Over the two nights the ratio is 9.5–10.8×, which is "about 10x".
- **"about three quarters of the size on disk": holds.** 3,486 / 4,640 = 0.751, within 0.70–0.80.

**Proposed wording:** keep the sentence and link it to the new result, which today links to nothing:

> Building indexes for concepts is also [about 10x faster, using about three quarters of the size on disk](tools/retrieval-eval/results/umls-2026AB-build.md).

If the maintainer wants peak memory too, one sentence:

> Building the full English UMLS index peaks at about 60% of QuickUMLS's memory (9.5 against 15.3 GiB).

## Places that quote older build numbers

Not updated (out of scope), for the maintainer:

- [tools/retrieval-eval/results/m11.md](../../tools/retrieval-eval/results/m11.md#building-the-umls-index): 140–148 s, 1,507 s, 10 times, 75%.
- [tools/retrieval-eval/results/umls-2026AB.md](../../tools/retrieval-eval/results/umls-2026AB.md#build) and [M10a's notes](M10a-umls-benchmarks.md): 100 s and 1,036 s, before the filter.
- [M11's notes](M11-prefix-filter.md#part-d-measurements): 10.2–10.8× and 75%; 112 s and 97 s builds in Part B.
- [docs/guides/index-lifecycle.md](../guides/index-lifecycle.md#choose-between-speed-and-size): build time 112–148 s with the filter (tonight's 112.6 s is inside that range).
- [tools/accuracy/results/medmentions-umls-2026AB.md](../../tools/accuracy/results/medmentions-umls-2026AB.md): st21pv's sources, 56 s against 585 s.
- [docs/notes/performance-predictions.md](performance-predictions.md), P5: the M10a build numbers.

## Deviations

1. **One pair instead of three,** as the Reduced scope says.
2. **NLTK stopwords restored to the 179-word list.** The setup session's NLTK download had 198 English stopwords; every committed result used 179. After setup, `stopwords.zip` and `stopwords/english` in both conda environments were replaced with the versions from nltk_data commit `3a8fde4` (`target/setup/setup.md`, last section). Before the night I checked, in both environments with `NLTK_DATA` set to the environment's `nltk_data`: 179 words, and 180 from `tools/mimic/run.py`'s `quickumls_stopwords()`. `target/m10a/stopwords.json`, written from Q1, has 180 words. Stopwords don't affect either build; they affect the probes.
3. **The first reference probe ran after Q1, not before it.** The probe needs `target/m10a/stopwords.json`, which is written from a loaded QuickUMLS install, and this clone had none until Q1. So the night's order was Q1, the stopwords file, probe 1, M1.
4. **The probes used the setup session's index, not M1.** Both come from the same commit and their data files are byte-identical.
5. **Defender's exclusions couldn't be read** without administrator rights. Real-time protection was on; nothing was changed.
6. **QuickUMLS's rows inserted** come from the last line of its installer's log (`COMPLETED: 10,906,659`), read with a pattern that matches only that counter, so no vocabulary text was printed.
7. **Builds from `dd71e2f`, results at `9ca1bb1`,** as above.
8. **The results file's table of earlier builds rewords two cells** of the task's table ("no prefix filter" instead of "before the filter"): `check_no_umls.py` flags "before the filter" as a three-word English UMLS string. Then it passes.

## The input-count script

`target/x6/input_counts.py`, run as `<env>\python.exe -I target/x6/input_counts.py "$META"`; it also served as the warm read:

```python
"""X6: read-only input counts for MRCONSO.RRF and MRSTY.RRF (rows, English rows, distinct
English CUIs) and their SHA-256. Prints aggregate numbers only. Reading both files also warms
the page cache before the builds."""

import hashlib
import json
import sys
from pathlib import Path

meta = Path(sys.argv[1])
out = {}
for name in ("MRCONSO.RRF", "MRSTY.RRF"):
    path = meta / name
    digest = hashlib.sha256()
    rows = english = 0
    cuis: set[str] = set()
    with path.open("rb") as f:
        for line in f:
            digest.update(line)
            rows += 1
            if name == "MRCONSO.RRF":
                fields = line.split(b"|", 2)
                if fields[1] == b"ENG":
                    english += 1
                    cuis.add(fields[0].decode("ascii"))
    entry = {"bytes": path.stat().st_size, "sha256": digest.hexdigest(), "rows": rows}
    if name == "MRCONSO.RRF":
        entry |= {"english_rows": english, "english_distinct_cuis": len(cuis)}
    out[name] = entry
print(json.dumps(out, indent=1))
```

Output: MRCONSO 18,302,757 rows, 10,906,659 English, 3,549,700 distinct English CUIs; MRSTY 3,899,899 rows; the SHA-256 values in the result file.

## Checks run

- `tools/compare/check_no_umls.py --meta <META>` on the result file: passes (after deviation 8).
- Every command in [AGENTS.md](../../AGENTS.md) passes: `cargo test` 147 passed and 7 ignored, `pytest` 144 passed and 1 skipped.

## Builds kept

`target/x6/q1` (QuickUMLS, 4,640 MiB) and `target/x6/m1` (Mantis Extractor, 3,486 MiB), with their `measure_command.py` JSON and logs under `target/x6/`.

## Draft commit message

```
Compare index builds with QuickUMLS on UMLS 2026AB (X6, first pass)

One QuickUMLS install and one Mantis Extractor build of every English row, at 9ca1bb1.
QuickUMLS took 1,064 s against 113 s (9.5x; 10.2-10.8x in M11), and the index is 75% of
QuickUMLS's size on disk (3,486 against 4,640 MiB). Peak private memory is 9.5 against
15.3 GiB. Both README claims about building hold.
```
