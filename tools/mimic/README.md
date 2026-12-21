# MIMIC-IV-Note throughput (X1)

Measures how long Mantis Extractor takes to extract every UMLS concept from every note in MIMIC-IV-Note 2.2 (331,794 discharge summaries and 2,321,355 radiology reports) inside a medspaCy pipeline, and describes the concepts it finds. medspaCy's QuickUMLS component then runs the same measurements, for a speed comparison. Task: [docs/tasks/X1-mimic-iv-throughput.md](../../docs/tasks/X1-mimic-iv-throughput.md). Notes: [docs/notes/X1-mimic-iv-throughput.md](../../docs/notes/X1-mimic-iv-throughput.md).

Results from the maintainer's machine are in [results/](results/), with a readable summary in [results/summary.md](results/summary.md).

## What is committed, and what isn't

MIMIC-IV-Note is credentialed data under the PhysioNet data use agreement, and the UMLS is licensed. Neither is in this repository.

| Committed, in `results/` | Never committed |
|---|---|
| Times, rates, memory, sizes, counts, distribution statistics and hashes | Note text, matched strings |
| CUIs, semantic types and CUI preferred names, with counts | `note_id`, `subject_id`, `hadm_id` or any other MIMIC identifier |
| SHA-256 of the input files and of the index | Local paths |
| | UMLS files, indexes, and other UMLS strings |

Everything else stays in the work folder, `target/mimic/`, which git ignores: the random samples (they contain note text), the shard files and per-note hashes (keyed by CSV row position), and the full concept tables.

**Minimum count, on purpose.** `results/concepts.tsv.gz` and `results/semtypes.tsv` keep only rows with **at least 10 mentions** over both files together. This small-cell rule for counts derived from MIMIC is intentional. The manifest (`concept_tables`) reports how many CUIs and mentions it left out. Every other statistic, including totals, distinct counts and medians, counts every mention.

Run `check_results.py` before committing. It fails on identifier columns or keys, text columns, local paths, unexpected table columns, and rows under the minimum.

## Setup

- **Environment:** the `mantis-compare-p6` conda environment from [tools/compare](../compare/README.md) (Python 3.12, spaCy 3.8, medspaCy 1.3.1 with its QuickUMLS component), with a release wheel of this repository installed:

  ```console
  uv run --no-sync maturin build --release --locked
  python -m pip install --no-deps --force-reinstall target/wheels/mantis_extractor-*.whl
  ```

- **MIMIC:** the `note/` folder of MIMIC-IV-Note 2.2, holding `discharge.csv` and `radiology.csv` (unzipped). Pass `--mimic-dir` or set `MANTIS_EXTRACTOR_MIMIC_DIR`.
- **Indexes:** the UMLS 2026AB indexes from M10a, built as in [tools/retrieval-eval](../retrieval-eval/README.md#real-umls-m10a): `target/m10a/mantis/umls-2026AB.mantis` for Mantis Extractor and `target/m10a/quickumls-index` for QuickUMLS.
- **UMLS folder** (only for `report`, to add preferred names and semantic-type names): `--umls-dir` or `MANTIS_EXTRACTOR_UMLS_DIR`, the `META` folder holding `MRCONSO.RRF` and `MRSTY.RRF`.

## The pipeline

```python
nlp = medspacy.load(
    medspacy_disable=["medspacy_pyrush", "medspacy_target_matcher", "medspacy_context"]
)
nlp.add_pipe("mantis_extractor", config={...})
```

This is medspaCy's tokenizer and the concept extractor, with nothing else. Neither component reads sentences, so PyRuSH, the target matcher and context aren't needed to extract concepts. Step 1 checks this on real notes.

Settings, the same for both engines: Jaccard **0.9**, window 5, minimum length 3, score overlap criteria, best match, syntax rules, lowercase index, every semantic type, QuickUMLS's 180 stopwords, `result_type = "ents"`. One mention is one span in `doc.ents`; its label is the CUI.

One process per worker, each with its own pipeline. The main process reads the CSV and sends batches of notes (at most 64 notes or 100,000 characters) to the workers. Workers send back only counts, timings and hashes.

## Reproduce

From the repository root, in bash, with `mantis-compare-p6` activated:

```console
export MANTIS_EXTRACTOR_MIMIC_DIR=/path/to/mimic-iv-note/2.2/note
export MANTIS_EXTRACTOR_UMLS_DIR=/path/to/2026AB/META
I="--mantis-index target/m10a/mantis/umls-2026AB.mantis"

python tools/mimic/run.py prepare                    # count rows, hash files, draw samples
python tools/mimic/run.py smoke $I                   # step 1
python tools/mimic/run.py probe $I                   # step 2
python tools/mimic/run.py scale $I --workers 1 2 4 8 16 24
python tools/mimic/run.py scale $I --base blank --workers 24            # for the nlp.pipe check
python tools/mimic/run.py pipe-check $I --base blank --n-process 24
python tools/mimic/run.py full $I --workers 24       # step 4; add --resume after a stop
python tools/mimic/run.py scale $I --sample probe --workers 4 8 24     # step 6, this engine

# Step 6, QuickUMLS: one copy of its install per worker (see below)
Q="--engine quickumls --quickumls-index target/m10a/quickumls-index"
mkdir -p target/mimic/quickumls-copies
for i in $(seq -w 0 23); do cp -r target/m10a/quickumls-index target/mimic/quickumls-copies/copy-$i; done
python tools/mimic/run.py probe $Q
python tools/mimic/run.py scale $Q --index-copies target/mimic/quickumls-copies --sample probe --workers 4 8 24
rm -rf target/mimic/quickumls-copies

python tools/mimic/run.py report $I --quickumls-index target/m10a/quickumls-index
python tools/mimic/check_results.py
```

- **`nlp.pipe(n_process > 1)` doesn't work with `medspacy.load()` on Windows:** medspaCy registers extension attributes with lambdas, which can't be pickled for spawned processes. The check therefore compares `nlp.pipe` and the worker pool on `spacy.blank("en")` plus the component.
- **QuickUMLS needs one copy of its install per worker process.** With several processes reading one install, pysimstring silently returns no candidates for most spans (no error). `--index-copies` gives each worker its own `copy-NN` folder; it needs at least as many copies as workers (4.5 GiB each).
- **The QuickUMLS full run wasn't done:** projected at about 14 hours, over the project's 8-hour limit. The comparison uses the probe sample instead.

- **Samples** are fixed by the seed (20261211): 200 notes of each type for the smoke test, 1,000 for the probe, and 10,000 discharge and 20,000 radiology notes for scaling.
- **The probe** pins its one worker to logical CPU 2, a performance core on the i9-12900K.
- **The full run** writes one file per shard of 25,000 rows. After an interruption, `--resume` skips the finished shards. Progress goes to stderr every 30 seconds; `--estimate <seconds>` adds a warning past 1.5× the estimate, and `--time-limit` stops the job.
- **Memory** is read from Windows: each worker's peak working set and peak private bytes, and the largest total over all workers, sampled once a second. Working sets include the pages of the memory-mapped index, which the workers share, so totals of working sets overcount. Private bytes don't.

## Threshold runs (X2)

[Task X2](../../docs/tasks/X2-threshold-speed.md) adds two commands, driven by [tools/threshold-speed/measure.py](../threshold-speed/measure.py):

```console
python tools/mimic/run.py threshold-sample --work target/x2/mimic --sizes 250 750   # discharge, radiology
python tools/mimic/run.py threshold $I --work target/x2/mimic --threshold 0.85 --file discharge
```

- `threshold-sample` draws a subset of the probe sample (seed 20261212) from the saved probe files, without reading the CSV files again.
- `threshold` runs one worker pinned to logical CPU 2 over that sample at any `--threshold`; `--file` limits it to one file, `--repeat 2` names a repeat run, and `--compat` turns off `stop_at_invalid_middle` and `rank_by_similarity` (Mantis Extractor only; run names `...-mantis-compat-...`).
- Run names carry the threshold when it isn't X1's 0.9 (`probe-mantis-j0.7`), and always on the threshold sample (`threshold-discharge-mantis-j0.85`, `...-r2`), so runs at different thresholds don't overwrite each other. X1's runs keep their names, and `report` still finds them.

## Matches at several thresholds (M10b)

[Task M10b](../../docs/tasks/M10b-default-threshold.md), Part A: every match on the probe sample, and the most frequent approximate matches as candidates for false positives. [matches.py](matches.py), in the same environment as `run.py`:

```console
for t in 0.7 0.8 0.85 0.9 1.0; do
  python tools/mimic/matches.py collect --threshold $t $I --work target/x2/mimic --out target/m10b
done
python tools/mimic/matches.py rank --work target/x2/mimic --out target/m10b --umls-dir "$MANTIS_EXTRACTOR_UMLS_DIR"
```

- `collect` runs Mantis Extractor with X2's settings over the probe sample at one threshold and saves every match: position in the sample, offsets, CUI, similarity, retrieved term, semantic types and the matched string. That's about 6 minutes at 0.7 and 1 minute at 1.0.
- `rank` takes the 30 most frequent (CUI, term) pairs below similarity 1.0 at the lowest threshold. It counts how many of the same spans each higher threshold keeps, and writes the following:
  - `candidates.md` and `candidates.json`: matched strings, no context;
  - `review.md`: up to three short contexts per candidate, for the maintainer only;
  - `shares.json`: aggregate counts and the share of matches below similarity 1.0, 0.9 and 0.8.
- Everything stays in `target/m10b/`. Both commands print counts and times only.

## Tests

```console
uv run pytest tools/mimic/tests
```

The tests run in the project's uv environment, on a made-up CSV in the MIMIC layout and an index built from the synthetic RRF fixture (`C9000001` range). They use `spacy.blank("en")` instead of `medspacy.load()`, which the uv environment doesn't have.

## Citations

When using these results, cite MIMIC-IV-Note and PhysioNet, as PhysioNet asks:

- Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. https://doi.org/10.13026/1n74-ne17
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. https://doi.org/10.1038/s44360-026-00096-z

The vocabulary is the UMLS Metathesaurus, release 2026AB, used under the UMLS license from the U.S. National Library of Medicine. Concept IDs, semantic types and preferred names in `results/` come from it.
