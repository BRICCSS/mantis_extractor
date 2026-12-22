# Building the UMLS 2026AB index: Mantis Extractor against QuickUMLS (X6)

Wall time, peak memory and size on disk of building each engine's index from every English row of UMLS 2026AB. Task: [X6](../../../docs/tasks/X6-index-build-comparison.md), reduced first pass: one pair of builds, placed beside M11's builds. Notes: [X6-index-build-comparison.md](../../../docs/notes/X6-index-build-comparison.md). Aggregate numbers only.

## Setup

- **Commit:** `9ca1bb12176a1bf477941f6dfaed0fa3d0ee0fb9`, no tag (version 0.0.3 plus the rename). The CLI was built at `dd71e2f3383bd3a490783705e069b92925782757`; `9ca1bb1` differs from it only in task files under `docs/`.
- **CLI:** `cargo build --release -p mantis-extractor-cli`, `mantis-extractor.exe` SHA-256 `c9d84f33e6e7bbe4fc62596cb53af24c275421081bfd4f5838a08bababfe5638`; rustc 1.100.1 (20ddd0171 2026-11-25).
- **QuickUMLS:** the `mantis-compare` environment: Python 3.11.9, medspacy_quickumls 3.2, pysimstring 1.3.0. The installer's database backend is `unqlite` (medspacy-unqlite 0.9.8), its default.
- **UMLS 2026AB:** `MRCONSO.RRF` 2,373,345,692 bytes, SHA-256 `9f201ea5bae5b790bd299deede2797f20b39d5dcfcf4d0f27e14fff0be679109`; `MRSTY.RRF` 214,225,716 bytes, SHA-256 `24b61f6ea7a4e41e545817db1e8b426ba63cd82b474990aa99962c4e71b60518`. Both were read once before the builds, so the builds read them from a warm page cache.
- **Machine:** Intel Core i9-12900K, 128 GB RAM (127.8 GiB), Windows 11 Pro build 26300. Output on drive C:, an NVMe SSD (WD Black SN850, 2 TB) with 434 GiB free at the start. The input files are on another drive (D:).
- **Date:** 2026-12-21, from 20:07 local time. One build at a time, each after a check that the whole machine's CPU load was at most 5%.
- **Windows Defender:** real-time protection on. Whether `target/` is excluded from scanning couldn't be read without administrator rights; nothing was changed.

## Commands

Each wrapped in [measure_command.py](../measure_command.py), which reads the builder's own peak counters after it exits:

```console
<env>\python.exe tools/retrieval-eval/measure_command.py --label x6-q1-quickumls-install --out target/x6/q1.json --stdout target/x6/logs/q1.log -- \
  <env>\python.exe -m quickumls.install --lowercase "$META" <repo>\target\x6\q1
<env>\python.exe tools/retrieval-eval/measure_command.py --label x6-m1-mantis-build --out target/x6/m1.json --stdout target/x6/logs/m1.log -- \
  <repo>\target\release\mantis-extractor.exe build --mrconso "$META\MRCONSO.RRF" --mrsty "$META\MRSTY.RRF" \
  --output <repo>\target\x6\m1\umls-2026AB.mantis --lowercase --source-name umls
```

Each build wrote into a new, empty folder. The Mantis Extractor build uses the default settings, so the index has the prefix filter.

## Counts

| Count | Value | What it is |
|---|---:|---|
| MRCONSO rows | 18,302,757 | every row, all languages |
| English rows (`LAT = ENG`) | 10,906,659 | the rows both builders read |
| Distinct CUIs among them | 3,549,700 | |
| Mantis Extractor: distinct terms | 8,463,997 | distinct lowercased strings in the index |
| Mantis Extractor: concepts | 3,549,700 | equals the distinct CUIs |
| QuickUMLS: rows inserted | 10,906,659 | equals the English rows |

QuickUMLS's rows inserted aren't distinct terms: it inserts one entry for every English row, so a string that several rows share is counted once per row.

## Every build

| Engine | Order | Wall time (s) | Peak private (MiB) | Peak working set (MiB) | Size on disk (MiB) |
|---|---:|---:|---:|---:|---:|
| QuickUMLS | Q1 | 1,064.3 | 15,641 | 14,762 | 4,640 |
| Mantis Extractor | M1 | 112.6 | 9,737 | 7,971 | 3,486 |

Both builds exited with code 0. Size on disk is the sum of `st_size` over every file in the build's folder. Mantis Extractor's is two files: the pointer (116 bytes) and the data file (3,655,193,724 bytes). Its data file has the same SHA-256 (`77452413327c658e…`) as an untimed build from the same commit made earlier the same day, so the build is byte-for-byte repeatable (R8.6).

## Summary

One build per engine on this night, so each figure is that build's.

| | Mantis Extractor | QuickUMLS | Mantis Extractor / QuickUMLS |
|---|---:|---:|---:|
| Wall time | 112.6 s | 1,064.3 s | QuickUMLS takes **9.5×** as long |
| Peak private memory | 9,737 MiB | 15,641 MiB | 62% |
| Peak working set | 7,971 MiB | 14,762 MiB | 54% |
| Size on disk | 3,486 MiB | 4,640 MiB | **75%** |

With [M11's builds](m11.md#building-the-umls-index), the time ratio on each night:

| Night | Mantis Extractor, with the filter | QuickUMLS | Time ratio |
|---|---|---:|---:|
| 2026-12-21 (this file) | 112.6 s (1 build) | 1,064.3 s | 9.5× |
| 2026-12-19, M11 | 140–148 s (3 builds) | 1,507 s | 10.2–10.8× |

Over both nights, the ratio is 9.5–10.8×. The sizes are the same on both nights: 3,486 and 4,640 MiB.

## Reference probes

`retrieval-eval profile-loop` on `target/m10a/mantis/umls-2026AB.mantis` (an index built from the same commit, with the filter, byte-identical to M1), 50 MedMentions abstracts, Jaccard 0.9, 30 s, pinned to logical CPU 2, with QuickUMLS's 180 stopwords:

| When | Time per abstract |
|---|---:|
| Before the night's runs, after Q1 | 1.654 ms |
| After the night's runs | 1.653 ms |
| M11, with the filter, at 0.9 (two processes of four passes, pinned) | 1.64 ms |

The two probes agree, so the machine's speed didn't change during the night, and they are within 1% of M11's figure at 0.9. M11's builds ran on a night that M11 found about 30% slower (see below), which is why this night's builds are faster than M11's.

## Earlier builds

| Result | Index | Mantis Extractor | QuickUMLS | Time ratio | Size ratio |
|---|---|---|---|---:|---:|
| this file, 2026-12-21 | all English, with the prefix filter | 112.6 s (1 build), 3,486 MiB | 1,064 s (1 install), 4,640 MiB | 9.5× | 75% |
| [m11.md](m11.md#building-the-umls-index), 2026-12-19 | all English, with the prefix filter | 140–148 s (3 builds), 3,486 MiB | 1,507 s (1 install), 4,640 MiB | 10.2–10.8× | 75% |
| the same | all English, without the filter | 123–130 s (2 builds), 1,988 MiB | the same install | 11.6–12.3× | 43% |
| [umls-2026AB.md](umls-2026AB.md#build) (M10a), 0.0.1 | all English, no prefix filter (it didn't exist yet) | 100 s (1 build), 1,988 MiB | 1,036 s (1 install), 4,640 MiB | 10.4× | 43% |
| [accuracy/results/medmentions-umls-2026AB.md](../../accuracy/results/medmentions-umls-2026AB.md) (M7), 0.0.1 | st21pv's 18 sources, no prefix filter | 56 s, 1.14 GB | 585 s, 2.8 GB | 10.4× | 41% |

The sizes differ only by the prefix filter, which adds about 1,500 MiB to Mantis Extractor's index. The times differ by night: M11 found every build slower on its night, by about 30% (the same Mantis Extractor build took 112 s that afternoon), and QuickUMLS took 1,036 s in M10a against 1,507 s in M11. Tonight's builds (112.6 s and 1,064 s) are close to M11's afternoon build and M10a's install. Peak memory hasn't changed: M10a's QuickUMLS install peaked at 15,644 MiB private and 14,764 MiB working set, and M11's Mantis Extractor builds at 9,738 MiB private.
