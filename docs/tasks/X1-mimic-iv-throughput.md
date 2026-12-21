# X1: Throughput on MIMIC-IV notes in a medspaCy pipeline (stretch goal)

**Status:** Ready to assign. Not part of the release plan. Nothing in M10 waits on it. Decisions (all questions answered) and citations at the end.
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

Measure how long Mantis Extractor takes to extract every UMLS concept from all of MIMIC-IV-Note 2.2 (discharge summaries and radiology reports) inside a medspaCy pipeline, and describe the concepts it finds. The results should hold up when shared outside the project: a total wall-clock time with how it was measured, a per-core number people can compare with other tools, how speed scales with workers, and a distribution of concepts.

This is measurement only. It changes no library code. After the Mantis Extractor runs are finished, the same measurements run with medspaCy's QuickUMLS component in its place, for a speed comparison on the same notes and settings (step 6).

## Constraints

- **MIMIC stays on the maintainer's machine.** It's covered by the PhysioNet credentialed data use agreement. The folder comes from `MANTIS_EXTRACTOR_MIMIC_DIR` or `--mimic-dir` (the `note/` folder holding `discharge.csv` and `radiology.csv`). No path from the maintainer's machine goes in code, results or notes.
- **The UMLS files and indexes stay on the maintainer's machine** (D5: UMLS isn't redistributed as a knowledge base). Use the M10a index, `target/m10a/mantis/umls-2026AB.mantis`, through `--mantis-index`.
- **Never in committed files, logs or error messages** (R12): note text, matched strings, `note_id`, `subject_id`, `hadm_id`, or any other MIMIC identifier. Per-note output goes to `target/mimic/`, which git ignores.
- **Concept codes may be committed** (decision 5): CUIs and semantic-type codes and names, with their counts. CUI preferred names may be committed in the concept table (decision 6). Not committed: other UMLS term strings, and anything that would rebuild part of the knowledge base, such as CUI-to-all-terms or CUI-to-source tables.
- **Aggregate numbers only** in committed results: times, rates, memory, sizes, counts, distribution statistics, hashes, and the concept tables above.
- **Same machine for every number**, reported with CPU, RAM, OS and versions.
- **Long runs** (more than a few minutes): every loop gets a time limit and progress output on stderr; give an estimate for each step before starting it, from measured probes; alert as soon as a step passes about 1.5× its estimate. Nothing over 8 hours: stop and propose something different instead.

## Pipeline (decision 1)

```python
nlp = medspacy.load(
    medspacy_disable=["medspacy_pyrush", "medspacy_target_matcher", "medspacy_context"]
)
nlp.add_pipe("mantis_extractor", config={...})
```

This keeps medspaCy's tokenizer and removes sentence splitting, the target matcher and context. The component doesn't read sentences. A smoke test on 2026-12-11 (UMLS 2026AB, one made-up note, Jaccard 0.7 to 1.0, group and ents modes) gave the same spans, CUIs and categories with and without the three components. Step 1 repeats that check on real notes.

Component settings as in M10a, apart from the threshold (decision 2): Jaccard, window 5, minimum length 3, score overlap criteria, best match, syntax rules, lowercase index, every category, QuickUMLS's stopwords (`use_spacy_stopwords = False`), `result_type = "ents"`. In ents mode each span is one concept: `span.label_` is the CUI and `span._.categories` holds its semantic types.

Environment: `mantis-compare-p6` (Python 3.12, medspaCy 1.3.1), with a release wheel of the current commit installed. Record the commit.

Note: PyRuSH logs every token at DEBUG through loguru, so if it is ever turned on, turn that logging off or the timing measures the logging.

## Parallelism

One process per worker, not threads. The bindings release the GIL while matching, but medspaCy's tokenizer and the Python around it hold it. Each worker builds the pipeline and opens the index (trusted, memory-mapped) once. The main process reads the CSV (Python `csv` with a raised `field_size_limit`; the text field holds quoted newlines) and sends batches of `(row number, text)` to the workers. Workers send back only counts, timings and digests. The row number is the CSV data row's position, kept in memory for ordering and never written out.

A short check also runs `nlp.pipe(texts, n_process=N)` on the scaling sample, because that's what a medspaCy user would call. It should give the same output digest at about the same speed.

## Steps

1. **Smoke test on real notes.** 200 notes of each type: the full default `medspacy.load()` pipeline plus the component, against the pipeline above. The same spans and concepts for every note (compare digests, not text). Stop and report if they differ.
2. **Probe.** 1,000 random notes of each type (fixed seed), one worker pinned to a P-core, at Jaccard 0.9 (decision 2). Measure time per spaCy token and per character for the tokenizer and the component separately. Count tokens on the same sample. From these, and from the file sizes, estimate the whole run at 1 and at 16–24 workers. If the estimate for the full run is under 4 hours, continue; otherwise **stop for review** with the estimate.
3. **Scaling and determinism.** A fixed random sample: 10,000 discharge and 20,000 radiology notes, at Jaccard 0.9. Run at 1, 2, 4, 8, 16 and 24 workers. Report notes/s, tokens/s, MB/s, speedup, efficiency and peak memory. The output digest must be identical at every worker count and in the `nlp.pipe(n_process=N)` check.
4. **Full run.** Every note in both files at Jaccard 0.9, with the best worker count from step 3. Process the files in shards of a fixed number of rows, and write each finished shard's aggregates under `target/mimic/` so an interrupted run resumes from the last finished shard. Progress to stderr at least once a minute: shards done, notes/s, projected end.
5. **Write up** the Mantis Extractor results and the notes file (below).
6. **QuickUMLS comparison**, only after steps 1–5 are finished. medspaCy's QuickUMLS component (`medspacy_quickumls`, in the same environment) replaces this component in the same pipeline, with the M10a QuickUMLS install (`target/m10a/quickumls-index`) and the same settings: Jaccard 0.9, window 5, minimum length 3, score overlap criteria, best match, every semantic type, `result_type = "ents"`. Each worker builds its own pipeline, so the component never has to be pickled.
   - Probe (as step 2) and scaling (as step 3, same sample and worker counts). Watch memory: QuickUMLS opens with +714 MiB private per process in M10a, against 4 MiB for this component, so check peak memory at 1 and 4 workers before going higher, and keep the total under about 100 GB.
   - Full run (as step 4) only if the probe estimate is under 8 hours. M10a's matcher was 2.6–3.3× slower than this component at 0.9, so expect roughly 3–6 hours.
   - Report the same throughput, latency, scaling and memory metrics side by side with this component's, and the speedup for each. For the concepts, compare totals: mentions, distinct CUIs, mentions per note, and the share of notes whose `(start, end, CUI)` digests are identical. No QuickUMLS concept tables are committed.
   - Results go in `results/quickumls-manifest.json` and a section of `summary.md`.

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
- shape of the CUI distribution: the share of mentions covered by the top 10, 100 and 1,000 CUIs, and the number of CUIs seen exactly once.

Exact medians come from per-note count histograms (count → number of notes), kept per note type and per semantic type, so nothing per note needs to be stored. Sort everything written by key (R8.6).

**Digests:** for each note, a hash of its sorted `(start, end, CUI)` list; the run's digest hashes those in row order. Commit the run digest; per-note hashes stay in `target/mimic/`.

## Results

`tools/mimic/`:

| File | What it is |
|---|---|
| `run.py` | Steps 1–4. Paths from `MANTIS_EXTRACTOR_MIMIC_DIR` / `--mimic-dir` and `--mantis-index`; work folder `--work`, default `target/mimic`. |
| `README.md` | How to reproduce, given the two folders. What's committed and what isn't, the minimum count rule, and the citations below. |
| `check_results.py` | Fails if any committed results file holds a column or key named like a MIMIC identifier (`note_id`, `subject_id`, `hadm_id`, ...) or a text column, if `concepts.tsv.gz` or `semtypes.tsv` has any column other than the ones listed below, or if either has a row under the minimum count. CUIs, preferred names and semantic types are allowed. Run before committing. |
| `tests/` | Offline tests on a small synthetic CSV in the MIMIC layout (made-up text, quoted newlines, `C9000001`-range concepts from a synthetic index): sharding, resume, aggregation, histogram medians, digest stability across worker counts, and the results check. |
| `results/manifest.json` | Every committed number, plus the setup: machine, OS, Python, spaCy, medspaCy and Mantis Extractor versions, the commit, UMLS release, index file size and SHA-256, MIMIC-IV-Note version, each input file's size, row count and SHA-256, every component setting, worker count, seed, sample sizes, start and end times (UTC). |
| `results/summary.md` | The same as tables, for reading. |

Also committed, sorted by count (descending) and then code:
- `results/semtypes.tsv`: semantic-type code, name, mentions, notes with at least one, and the per-note medians, for each note type and both together;
- `results/concepts.tsv.gz`: CUI, preferred name (from the index), semantic-type codes, mentions and notes with at least one, for each note type and both together.

**Minimum count (decision 7):** both tables keep only rows with at least 10 mentions over both files together. This is intentional, a small-cell rule for counts from MIMIC. `summary.md`, the README and the notes file each say so, and report how many CUIs (and semantic types, if any) and how many mentions were left out. Every other statistic, including the totals and medians, is computed over all mentions before the rule is applied.

Local only, under `target/mimic/`: the full tables without the minimum, shard aggregates, per-note hashes and logs.

## Tests

`tools/mimic/tests/` as above, run with `uv run pytest` if they import only the standard library and the project, or from the `mantis-compare-p6` environment otherwise; say which in the README. No library code changes, so the nine AGENTS.md commands should still pass unchanged.

## Allowed dependencies

None new. The `mantis-compare-p6` environment as it is, the project's uv environment, and the Python standard library (`csv`, `multiprocessing`, `hashlib`, `json`). Peak memory as `time_spacy.py` reads it on Windows. If something else seems needed (for example `psutil`), stop and write the question.

## Out of scope

- Any change to the core, bindings, CLI or spaCy component, including the M8b speed-ups. Findings go in the notes file.
- Engines other than this component and medspaCy's QuickUMLS component, and accuracy (MIMIC has no gold concept annotations).
- Other MIMIC-IV-Note tables (`*_detail.csv.gz`), MIMIC-III, and any other corpus.
- A new UMLS index or vocabulary subset, unless decision 2 picks one.
- Changes to `docs/requirements.md`, `docs/decisions.md`, `docs/reference/`, `docs/plan.md` or `AGENTS.md`; CI or `pyproject.toml`.
- Any git commit, push or branch.

## Done when

- Steps 1–6 are done, or the notes file says which step stopped and why.
- `check_results.py` passes on `tools/mimic/results/`.
- The tool tests pass, and the nine AGENTS.md commands still pass.

## Notes file

Write `docs/notes/X1-mimic-iv-throughput.md` with these sections: **Summary**, **Setup**, **Smoke test**, **Probe and estimates**, **Scaling and determinism**, **Full run**, **Concepts**, **QuickUMLS comparison**, **Deviations** (check `git diff` against this file), **Questions**, **Suggested next steps**. Then stop.

## Decisions (2026-12-11, maintainer)

1. **Pipeline:** `medspacy.load()` with PyRuSH, the target matcher and context turned off, as above. They aren't needed to extract concepts with this component.
2. **Threshold: Jaccard 0.9** for every step, chosen for speed. The other settings stay at M10a's (above). For context, matching time on UMLS 2026AB abstracts (M10a, one thread) was 149 ms at Jaccard 0.7, 55 ms at 0.8, 16 ms at 0.9 and 6 ms at 1.0. The rough estimates before the probe, assuming 1–1.5 billion tokens and about 15× from 24 workers, are 10–15 hours at 0.7, 4–6 at 0.8, 1–2 at 0.9 and under 1 at 1.0. This task doesn't measure 0.7. Every results file states the threshold, since it changes which concepts are found and how many.
3. **Not critical to release.** A stretch goal for showing what the system does; it doesn't block M10.
4. **Scope:** Mantis Extractor first; then medspaCy's QuickUMLS component at the same threshold, after the Mantis Extractor runs (step 6).
5. **Concept codes in results (Q1, answered):** CUIs and semantic types, with counts, may be committed in results and output. Reporting them is common practice; what D5 rules out is redistributing UMLS as a knowledge base. The maintainer is still asking NLM about distributing Level 0 sources; this task doesn't depend on the answer.

6. **Preferred names (Q2, answered):** the committed concept table may include each CUI's preferred name.
7. **Minimum count (Q3, answered):** committed concept and semantic-type tables keep only rows with at least 10 mentions, and the documentation says this is intentional.
8. **D5 and AGENTS.md (Q4, answered):** updated on 2026-12-11 to say that CUIs, semantic types and preferred names may appear in results.

## Citations

The results README cites MIMIC-IV-Note and PhysioNet, as PhysioNet asks:

- Johnson, A., Pollard, T., Horng, S., Celi, L. A., & Mark, R. (2023). MIMIC-IV-Note: Deidentified free-text clinical notes (version 2.2). PhysioNet. RRID:SCR_007345. https://doi.org/10.13026/1n74-ne17
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health. https://doi.org/10.1038/s44360-026-00096-z

Both are from the dataset's PhysioNet page, checked on 2026-12-11. Also name the UMLS release (2026AB) and the UMLS license, as the other results files do.
