# X1: Throughput on MIMIC-IV notes in a medspaCy pipeline (stretch goal)

**Status:** Ready to assign. Not part of the release plan. Nothing in M10 waits on it. Decisions at the end; open questions are marked **Q**.
**Assigned to:** whichever agent the maintainer chooses (local mode, on the maintainer's machine, which holds MIMIC-IV-Note and the UMLS index).
**Read first:**
- [AGENTS.md](../../AGENTS.md)
- [requirements.md](../requirements.md): R8.6, R12
- [decisions.md](../decisions.md): D5
- [notes/M10a-umls-benchmarks.md](../notes/M10a-umls-benchmarks.md): the UMLS index, per-threshold matcher times, thread scaling
- [notes/M8b-umls-profiling.md](../notes/M8b-umls-profiling.md): where matching time goes on full UMLS
- `tools/compare/time_spacy.py`: how the earlier spaCy timings measured each step and peak memory
- [tools/geonames/README.md](../../tools/geonames/README.md): the layout a benchmark folder follows

## Goal

Measure how long Speed Metal Oxide takes to extract every UMLS concept from all of MIMIC-IV-Note 2.2 (discharge summaries and radiology reports) inside a medspaCy pipeline, and describe the concepts it finds. The results should hold up when shared outside the project: a total wall-clock time with how it was measured, a per-core number people can compare with other tools, how speed scales with workers, and a distribution of concepts.

This is measurement only. It changes no library code. Speed Metal Oxide only; a medspaCy QuickUMLS comparison could come later as a separate task.

## Constraints

- **MIMIC stays on the maintainer's machine.** It's covered by the PhysioNet credentialed data use agreement. The folder comes from `SMO_MIMIC_DIR` or `--mimic-dir` (the `note/` folder holding `discharge.csv` and `radiology.csv`). No path from the maintainer's machine goes in code, results or notes.
- **UMLS stays on the maintainer's machine** (D5). Use the M10a index, `target/m10a/smo/umls-2026AB.smo`, through `--smo-index`.
- **Never in committed files, logs or error messages** (R12): note text, matched strings, `note_id`, `subject_id`, `hadm_id`, or any other MIMIC identifier, and no CUI, semantic-type code or term from UMLS (see decision 5). Per-note and per-concept output goes to `target/mimic/`, which git ignores.
- **Aggregate numbers only** in committed results: times, rates, memory, sizes, counts, distribution statistics and hashes.
- **Same machine for every number**, reported with CPU, RAM, OS and versions.
- **Long runs** (more than a few minutes): every loop gets a time limit and progress output on stderr; give an estimate for each step before starting it, from measured probes; alert as soon as a step passes about 1.5× its estimate. Nothing over 8 hours: stop and propose something different instead.

## Pipeline (decision 1)

```python
nlp = medspacy.load(
    medspacy_disable=["medspacy_pyrush", "medspacy_target_matcher", "medspacy_context"]
)
nlp.add_pipe("speed_metal_oxide", config={...})
```

This keeps medspaCy's tokenizer and removes sentence splitting, the target matcher and context. The component doesn't read sentences. A smoke test on 2026-12-11 (UMLS 2026AB, one made-up note, Jaccard 0.7 to 1.0, group and ents modes) gave the same spans, CUIs and categories with and without the three components. Step 1 repeats that check on real notes.

Component settings as in M10a, apart from the threshold (decision 2): Jaccard, window 5, minimum length 3, score overlap criteria, best match, syntax rules, lowercase index, every category, QuickUMLS's stopwords (`use_spacy_stopwords = False`), `result_type = "ents"`. In ents mode each span is one concept: `span.label_` is the CUI and `span._.categories` holds its semantic types.

Environment: `smo-compare-p6` (Python 3.12, medspaCy 1.3.1), with a release wheel of the current commit installed. Record the commit.

Note: PyRuSH logs every token at DEBUG through loguru, so if it is ever turned on, turn that logging off or the timing measures the logging.

## Parallelism

One process per worker, not threads. The bindings release the GIL while matching, but medspaCy's tokenizer and the Python around it hold it. Each worker builds the pipeline and opens the index (trusted, memory-mapped) once. The main process reads the CSV (Python `csv` with a raised `field_size_limit`; the text field holds quoted newlines) and sends batches of `(row number, text)` to the workers. Workers send back only counts, timings and digests. The row number is the CSV data row's position, kept in memory for ordering and never written out.

A short check also runs `nlp.pipe(texts, n_process=N)` on the scaling sample, because that's what a medspaCy user would call. It should give the same output digest at about the same speed.

## Steps

1. **Smoke test on real notes.** 200 notes of each type: the full default `medspacy.load()` pipeline plus the component, against the pipeline above. The same spans and concepts for every note (compare digests, not text). Stop and report if they differ.
2. **Probe.** 1,000 random notes of each type (fixed seed), one worker pinned to a P-core, at Jaccard 0.7, 0.8, 0.9 and 1.0. Measure time per spaCy token and per character for the tokenizer and the component separately. Count tokens on the same sample. From these, and from the file sizes, estimate the whole run for each threshold at 1 and at 16–24 workers. **Then stop for review** with the estimate table; the maintainer picks the full-run threshold (decision 2).
3. **Scaling and determinism.** A fixed random sample: 10,000 discharge and 20,000 radiology notes, at the chosen threshold and at 0.7. Run at 1, 2, 4, 8, 16 and 24 workers. Report notes/s, tokens/s, MB/s, speedup, efficiency and peak memory. The output digest must be identical at every worker count and in the `nlp.pipe(n_process=N)` check.
4. **Full run.** Every note in both files at the chosen threshold, with the best worker count from step 3. Process the files in shards of a fixed number of rows, and write each finished shard's aggregates under `target/mimic/` so an interrupted run resumes from the last finished shard. Progress to stderr at least once a minute: shards done, notes/s, projected end.
5. **Write up.** Results files and the notes file (below).

## Metrics

**Throughput** (each split by discharge and radiology, and both together):
- wall-clock time for the whole run, from launch to the final results, and its parts: start-up (time to the first note), steady state, and finishing;
- notes/s, spaCy tokens/s, MB/s of note text, and core-hours (workers × wall time);
- time by step: CSV reading (main process), tokenizer, component, collecting results;
- one-time costs, reported separately: index open (from M10a: 3.7 ms trusted in Python) and index build (100 s in M10a).

**Per-note latency:** p50, p90, p99 and max time per note in the component, and in the whole pipeline. Time against note length in buckets of spaCy tokens (for example under 250, 250–1k, 1k–2.5k, 2.5k–5k, over 5k), to show whether cost stays linear for long discharge summaries.

**Scaling** (step 3): the table above, and a note on where the 8 P-cores end and the E-cores and hyperthreads begin.

**Resources:** peak working set and peak private memory per worker and for the whole run (all processes together); CPU utilization over the run.

**Correctness and robustness:** notes read, notes processed, notes that raised an error (expected 0, reported as a count with the exception type only), the longest note handled (tokens and characters), and the determinism digests.

**Concepts** (each split by note type and over both). A "mention" is one span in `doc.ents`. A mention with several semantic types counts once under each of them.
- mentions per note: median, mean, p10, p90, max, and the share of notes with none;
- distinct CUIs per note: the same statistics;
- per semantic type: total mentions, and mentions per note, given two ways: the median over every note (mostly 0 for rare types) and the median over notes that have at least one; plus the share of notes with at least one;
- total mentions of each CUI, and the number of notes each CUI appears in;
- totals: mentions, distinct CUIs, distinct semantic types;
- shape of the CUI distribution, with no labels: the share of mentions covered by the top 10, 100 and 1,000 CUIs, and the number of CUIs seen exactly once.

Exact medians come from per-note count histograms (count → number of notes), kept per note type and per semantic type, so nothing per note needs to be stored. Sort everything written by key (R8.6).

**Digests:** for each note, a hash of its sorted `(start, end, CUI)` list; the run's digest hashes those in row order. Commit the run digest; per-note hashes stay in `target/mimic/`.

## Results

`tools/mimic/`:

| File | What it is |
|---|---|
| `run.py` | Steps 1–4. Paths from `SMO_MIMIC_DIR` / `--mimic-dir` and `--smo-index`; work folder `--work`, default `target/mimic`. |
| `README.md` | How to reproduce, given the two folders. What's committed and what isn't. |
| `check_results.py` | Fails if any committed results file holds a CUI pattern (`C` plus seven digits) outside the synthetic range, a semantic-type code (`T` plus three digits), or a 5+ digit integer field named like a MIMIC identifier. Run before committing. |
| `tests/` | Offline tests on a small synthetic CSV in the MIMIC layout (made-up text, quoted newlines, `C9000001`-range concepts from a synthetic index): sharding, resume, aggregation, histogram medians, digest stability across worker counts, and the results check. |
| `results/manifest.json` | Every committed number, plus the setup: machine, OS, Python, spaCy, medspaCy and Speed Metal Oxide versions, the commit, UMLS release, index file size and SHA-256, MIMIC-IV-Note version, each input file's size, row count and SHA-256, every component setting, worker count, seed, sample sizes, start and end times (UTC). |
| `results/summary.md` | The same as tables, for reading. |

Local only, under `target/mimic/`: the per-CUI and per-semantic-type tables (`concepts.tsv`, `semtypes.tsv`, with names added from the index for reading), shard aggregates, per-note hashes and logs.

## Tests

`tools/mimic/tests/` as above, run with `uv run pytest` if they import only the standard library and the project, or from the `smo-compare-p6` environment otherwise; say which in the README. No library code changes, so the nine AGENTS.md commands should still pass unchanged.

## Allowed dependencies

None new. The `smo-compare-p6` environment as it is, the project's uv environment, and the Python standard library (`csv`, `multiprocessing`, `hashlib`, `json`). Peak memory as `time_spacy.py` reads it on Windows. If something else seems needed (for example `psutil`), stop and write the question.

## Out of scope

- Any change to the core, bindings, CLI or spaCy component, including the M8b speed-ups. Findings go in the notes file.
- medspaCy's QuickUMLS component, other engines, and accuracy (MIMIC has no gold concept annotations).
- Other MIMIC-IV-Note tables (`*_detail.csv.gz`), MIMIC-III, and any other corpus.
- A new UMLS index or vocabulary subset, unless decision 2 picks one.
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `docs/plan.md` or `AGENTS.md`; CI or `pyproject.toml`.
- Any git commit, push or branch.

## Done when

- Steps 1–5 are done, or the notes file says which step stopped and why.
- `check_results.py` passes on `tools/mimic/results/`.
- The tool tests pass, and the nine AGENTS.md commands still pass.

## Notes file

Write `docs/notes/X1-mimic-iv-throughput.md` with these sections: **Summary**, **Setup**, **Smoke test**, **Probe and estimates**, **Scaling and determinism**, **Full run**, **Concepts**, **Deviations** (check `git diff` against this file), **Questions**, **Suggested next steps**. Then stop.

## Decisions (2026-12-11, maintainer)

1. **Pipeline:** `medspacy.load()` with PyRuSH, the target matcher and context turned off, as above. They aren't needed to extract concepts with this component.
2. **Threshold for the full run:** chosen after the step 2 probe. Matching time on UMLS 2026AB abstracts (M10a, one thread) was 149 ms at Jaccard 0.7, 55 ms at 0.8, 16 ms at 0.9 and 6 ms at 1.0. The rough estimates before the probe, assuming 1–1.5 billion tokens and about 15× from 24 workers, are 10–15 hours at 0.7, 4–6 at 0.8, 1–2 at 0.9 and under 1 at 1.0. So 0.7 is expected to need a sample (step 3) with a projection, not a full run. Other ways to shorten the run, if needed: an index from fewer sources (fewer terms per trigram, so shorter posting lists to merge); a sample with a projection. `accepted_categories` filters after retrieval and probably doesn't speed matching; the probe can check this.
3. **Not critical to release.** A stretch goal for showing what the system does; it doesn't block M10.
4. **Scope:** Speed Metal Oxide only for now.
5. **Concept tables (Q1):** the per-CUI and per-semantic-type tables, and per-semantic-type medians labelled with type codes, are UMLS-derived lists, which D5 keeps out of the repository for now. Until the maintainer decides otherwise, they stay in `target/mimic/`, and committed results hold only the label-free statistics above. **Q1 for the maintainer:** may the per-semantic-type table (semantic-type codes and names with counts) be committed? Separately, if any per-CUI table is ever shared, should counts under 10 be suppressed (a common small-cell rule for MIMIC-derived aggregates)?
