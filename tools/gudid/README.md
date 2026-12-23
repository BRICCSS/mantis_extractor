# GUDID on MIMIC-IV-Note (X10, X11)

Runs vocabularies from GUDID, the FDA's Global Unique Device Identification Database, on every note of MIMIC-IV-Note 2.2, and reports how long it took and what they found. One section per run:

- [X10: GMDN device names](#x10-gmdn-device-names), with one source;
- [X11: device identifiers, model and catalog numbers](#x11-device-identifiers-model-and-catalog-numbers), with three sources in one run.

The runs themselves are [tools/mimic/run.py](../mimic/README.md) `full`. This folder adds the mappings, the reports that turn a run's counts into `results/`, and their tests.

## What is committed, and what isn't

The same rules as [tools/mimic](../mimic/README.md#what-is-committed-and-what-isnt). MIMIC-IV-Note is credentialed data under the PhysioNet data use agreement, and only the maintainer reads note text.

| Committed, in `results/` | Never committed |
|---|---|
| Times, rates, memory, sizes, counts and hashes | Note text, matched strings in context |
| GMDN codes and their terms, GUDID device IDs, brand and company names, model and catalog numbers, with counts | `note_id`, `subject_id`, `hadm_id` or any other MIMIC identifier, and per-note data |
| | Local paths, the indexes, the GUDID files (`data/` is ignored) |

**Minimum count, on purpose.** A table lists a code or value only if it matched in **at least 10 distinct notes** over both files together. Mention counts are shown beside. Totals and distinct counts count every match, and the results say how many codes and mentions the minimum left out. Each report's `check` fails on identifier keys, local paths, unexpected columns and rows under the minimum; `write` runs it too.

GMDN terms are the GMDN Agency's; see the attribution in the results and in the example.

## Setup

- **Environment:** the `mantis-compare-p6` conda environment, as for [tools/mimic](../mimic/README.md#setup), with a release wheel of this repository installed.
- **MIMIC:** the `note/` folder of MIMIC-IV-Note 2.2.
- **GUDID:** AccessGUDID's delimited full release. X10 needs `gmdnTerms.txt`, unzipped beside `docs/examples/gmdn/gmdn.toml` (see the example's step 1). X11 needs `identifiers.txt` and `device.txt`, in `tools/gudid/data/`.

The CLI's path is absolute below because `measure_command.py` starts it directly, and Windows doesn't resolve a relative path given with forward slashes. `--commit` names the commit the run used, if it was a different one from `HEAD`; each report checks that nothing that decides the matches has changed since.

## X10: GMDN device names

The [GMDN worked example](../../docs/examples/gmdn/README.md)'s index, with one source. `gmdn_report.py` writes [results/x10-mimic.md](results/x10-mimic.md) and `x10-mimic.json`. Task: [docs/tasks/X10-gmdn-example.md](../../docs/tasks/X10-gmdn-example.md). Notes: [docs/notes/X10-gmdn-example.md](../../docs/notes/X10-gmdn-example.md).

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

python tools/gudid/gmdn_report.py write --gmdn-terms docs/examples/gmdn/gmdnTerms.txt \
    --wheel target/wheels/mantis_extractor-*.whl \
    --release AccessGUDID_Delimited_Full_Release_20261201 --downloaded 2026-12-09 \
    --machine "Intel i9-12900K, 128 GB RAM, Windows 11 Pro" --commit <the run's commit>
python tools/gudid/gmdn_report.py check
```

## X11: device identifiers, model and catalog numbers

Three exact-match vocabularies (Jaccard 1.0) from one GUDID release, matched together in one run: every note is tokenized once, and each source is counted as if it ran alone. `ids_report.py` writes `results/x11-mimic.md` and `.json`. Task: [docs/tasks/X11-gudid-identifiers.md](../../docs/tasks/X11-gudid-identifiers.md). Notes: [docs/notes/X11-gudid-identifiers.md](../../docs/notes/X11-gudid-identifiers.md).

| Source | Mapping | Reads | Concept | Terms | Categories |
|---|---|---|---|---|---|
| `ids` | [mappings/identifiers.toml](mappings/identifiers.toml) | `identifiers.txt` | `PrimaryDI` | every `deviceId` (primary, package, unit of use and so on) | `type:`, `agency:` |
| `models` | [mappings/models.toml](mappings/models.toml) | `models.txt` | the model number | the same | `company:` |
| `catalog` | [mappings/catalog.toml](mappings/catalog.toml) | `catalog.txt` | the catalog number | the same | `company:` |

`models.txt` and `catalog.txt` come from `device.txt` through [split_device.py](split_device.py): one row per device that has a value, as `PrimaryDI|value|companyName`. A mapping treats a row with an empty ID as malformed before its `keep_if` runs, and 2.25 million devices have no catalog number, so the mappings can't read `device.txt` directly. No value is changed or dropped.

Every value is indexed, short ones and words included. After matching, the report filters model and catalog numbers in stages: values made only of digits and punctuation with at most 4 digits (`1000`, `1.0`, `2-1`) and placeholders (`N/A`, `NA`), then values with no digit at all (`AND`, `Left`, `WBC`). It gives the figures after each stage. Each table lists the top 50 values per source, and counts the rest.

The run uses `--ignore-syntax`: with QuickUMLS's span rules a value that is one number token, such as every 14-digit GS1 ID, can't match, and neither can a value with a slash (task X11, question 3).

From the repository root, in bash, with `mantis-compare-p6` activated, after building and installing as for X10:

```console
cp "$GUDID"/identifiers.txt "$GUDID"/device.txt tools/gudid/data/
python tools/gudid/split_device.py tools/gudid/data/device.txt tools/gudid/data

mkdir -p target/gudid target/gudid-mimic
for pair in ids:identifiers models:models catalog:catalog; do
  source=${pair%%:*} mapping=${pair##*:}
  python tools/retrieval-eval/measure_command.py --label "x11-$source-build" \
      --out "target/gudid/build-$source.json" --stdout "target/gudid/build-$source.log" -- \
      "$PWD/target/release/mantis-extractor" build --mapping "tools/gudid/mappings/$mapping.toml" \
      --output "target/gudid/$mapping.mantis" --source-name "$source" --lowercase
done

cp target/mimic/inputs.json target/gudid-mimic/inputs.json  # after checking its hashes

python tools/mimic/run.py full --mimic-dir "$MIMIC" --work target/gudid-mimic \
    --mantis-index ids=target/gudid/identifiers.mantis \
    --mantis-index models=target/gudid/models.mantis \
    --mantis-index catalog=target/gudid/catalog.mantis \
    --threshold 1.0 --ignore-syntax --workers 24 --estimate 1200

python tools/gudid/ids_report.py write --wheel target/wheels/mantis_extractor-*.whl \
    --release AccessGUDID_Delimited_Full_Release_20261201 --downloaded <date> \
    --machine "Intel i9-12900K, 128 GB RAM, Windows 11 Pro" --commit <the run's commit>
python tools/gudid/ids_report.py check
```

## Tests

```console
uv run pytest tools/gudid/tests tools/mimic/tests
```

They use made-up counts, the synthetic `gmdnTerms.txt` fixture, and the made-up `identifiers.txt` and `device.txt` in [tests/fixtures](tests/fixtures/) (real headers, invented devices), and need neither MIMIC nor GUDID.
