# GMDN device names on MIMIC-IV-Note (X10, Part B)

Runs the [GMDN worked example](../../docs/examples/gmdn/README.md)'s index on every note of MIMIC-IV-Note 2.2, and reports how long it took and which GMDN codes it found most often. Task: [docs/tasks/X10-gmdn-example.md](../../docs/tasks/X10-gmdn-example.md). Notes: [docs/notes/X10-gmdn-example.md](../../docs/notes/X10-gmdn-example.md).

The run itself is [tools/mimic/run.py](../mimic/README.md) `full`, unchanged, with the GMDN index in place of UMLS. This folder adds only `report.py`, which turns that run's counts into [results/x10-mimic.md](results/x10-mimic.md) and `x10-mimic.json`.

## What is committed, and what isn't

The same rules as [tools/mimic](../mimic/README.md#what-is-committed-and-what-isnt). MIMIC-IV-Note is credentialed data under the PhysioNet data use agreement, and only the maintainer reads note text.

| Committed, in `results/` | Never committed |
|---|---|
| Times, rates, memory, sizes, counts and hashes | Note text, matched strings |
| GMDN codes, their preferred terms and categories, with counts | `note_id`, `subject_id`, `hadm_id` or any other MIMIC identifier |
| | Local paths, the index, `gmdnTerms.txt` |

**Minimum count, on purpose.** The table lists a code only if it matched in **at least 10 distinct notes** over both files together. Mention counts are shown beside. Totals and distinct counts count every match, and the results say how many codes and mentions the minimum left out. `report.py check` fails on identifier keys, local paths, unexpected columns and rows under the minimum; `write` runs it too.

GMDN terms are the GMDN Agency's; see the attribution in the results and in the example.

## Setup

- **Environment:** the `mantis-compare-p6` conda environment, as for [tools/mimic](../mimic/README.md#setup), with a release wheel of this repository installed.
- **MIMIC:** the `note/` folder of MIMIC-IV-Note 2.2.
- **GUDID:** `gmdnTerms.txt` from AccessGUDID's delimited full release, unzipped beside `docs/examples/gmdn/gmdn.toml` (see the example's step 1).

## Reproduce

From the repository root, in bash, with `mantis-compare-p6` activated:

```console
cargo build --release --bin mantis-extractor
uv run --no-sync maturin build --release --locked
python -m pip install --no-deps --force-reinstall target/wheels/mantis_extractor-*.whl

mkdir -p target/gmdn target/gmdn-mimic
python tools/retrieval-eval/measure_command.py --label x10-gmdn-build \
    --out target/gmdn/build.json --stdout target/gmdn/build.log -- \
    "$PWD/target/release/mantis-extractor" build --mapping docs/examples/gmdn/gmdn.toml \
    --output target/gmdn/gmdn.mantis --source-name gmdn --lowercase

# Row counts and file hashes: X1's, if target/mimic/inputs.json exists and the files still
# match its hashes; otherwise `python tools/mimic/run.py prepare --work target/gmdn-mimic`.
cp target/mimic/inputs.json target/gmdn-mimic/inputs.json

python tools/mimic/run.py full --mimic-dir "$MIMIC" --work target/gmdn-mimic \
    --mantis-index target/gmdn/gmdn.mantis --threshold 0.9 --workers 24 --estimate 1200

python tools/gmdn/report.py write --gmdn-terms docs/examples/gmdn/gmdnTerms.txt \
    --wheel target/wheels/mantis_extractor-*.whl \
    --release AccessGUDID_Delimited_Full_Release_20261201 --downloaded 2026-12-09 \
    --machine "Intel i9-12900K, 128 GB RAM, Windows 11 Pro" --commit <the run's commit>
python tools/gmdn/report.py check
```

`--commit` names the commit the run used, if it was a different one from `HEAD`; the report checks that nothing that decides the matches has changed since.

The CLI's path is absolute because `measure_command.py` starts it directly, and Windows doesn't resolve a relative path given with forward slashes.

## Tests

```console
uv run pytest tools/gmdn/tests
```

They use made-up counts for the codes of the synthetic `gmdnTerms.txt` fixture, and need neither MIMIC nor GUDID.
