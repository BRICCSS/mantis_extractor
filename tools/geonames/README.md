# GeoNames speed benchmark (M9)

Measures building and matching GeoNames place names at several sizes (R5.4, R7.2, R7.3). Nothing here is shipped, and there is no GeoNames-specific code: every index is built with `build --mapping`, from a mapping file, exactly as a user following the [GeoNames worked example](../../docs/examples/geonames/README.md) would. So the benchmark also checks that the example's mapping scales to the full GeoNames table.

Results from the maintainer's machine are in [results/](results/) and summarized in [docs/notes/M9-geonames.md](../../docs/notes/M9-geonames.md). They hold aggregate numbers only, except [results/examples/](results/examples/): the recorded output of the worked examples ([examples.py](#examplespy), task X8).

## A raw extraction pass

This benchmark measures speed and shows what matching GeoNames produces as it is. It is not geotagging. Nothing decides whether a matched name refers to a place in the text, or which of the places with that name is meant. A match only means that a span of text equals a GeoNames name or, at threshold 0.8, resembles one. Telling places from other uses of their names was left out on purpose.

So many matches aren't place names, above all in MedMentions, clinical text that mentions few places. GeoNames holds millions of names, and many of them are also:
- common words, such as "The", "Most" or "Data";
- personal names, and the parts of eponyms. In the MedMentions abstracts, "Lund" is always the Lund and Browder chart for burn size, named after two physicians. "Kawasaki" is mostly Kawasaki disease, named after the physician who described it. Both still match the towns with those names.

At threshold 0.8, ordinary words also match place names that look like them: "spinal" matches "Espinal". And a common name matches every place that has it, so one mention can return thousands of entries.

`exclude.txt` shows how much a simple word list would remove, as a second set of counts next to the raw ones. It isn't part of the raw results, and it isn't an attempt at disambiguation.

| File | What it is |
|---|---|
| `fetch.py` | Downloads GeoNames and GeoVirus into `data/`. The only script here that uses the network. |
| `synthtext.py` | Generates place-dense synthetic text from a GeoNames file, offline. |
| `bench.py` | Builds the indexes, checks their concept counts, and times matching. |
| `examples.py` | Records what the GeoNames and several-sources worked examples print on the pinned `cities500.txt`, and checks it. |
| `mappings/` | One mapping per benchmark vocabulary. |
| `exclude.txt` | Common words that are also place names, filtered out of the match counts. |
| `tests/` | Offline tests on synthetic data. |

Everything the scripts download or generate goes into `data/`, which git ignores. All scripts need Python 3.11 or later and only the standard library. `bench.py` runs in the project's uv environment because it imports `mantis_extractor`; `examples.py` runs there too, because the examples it runs do.

## Reproduce

From the repository root:

```console
python tools/geonames/fetch.py --all
python tools/geonames/synthtext.py tools/geonames/data/cities500.txt
python tools/medmentions/fetch.py
uv sync
uv run python tools/geonames/bench.py
```

### fetch.py

```console
python tools/geonames/fetch.py               # cities15000, cities500, readme.txt, featureCodes_en.txt, GeoVirus
python tools/geonames/fetch.py --all         # also allCountries (420 MB zipped, 1.8 GB unzipped)
python tools/geonames/fetch.py --verify-only # check the files without the network
```

- **GeoNames** files come from <https://download.geonames.org/export/dump/>. The zips are unpacked with `zipfile`; only the table named after the zip is extracted.
- GeoNames changes every day, so there are no pinned hashes. Instead `data/manifest.json` records each file's size, SHA-256 and download date (UTC). A file already in the manifest and unchanged isn't downloaded again; `--refresh` downloads it anyway.
- **GeoVirus** is pinned: commit `6947d464da1904e5ce68e90ea906997eb02ea73f` of its repository, 1,066,418 bytes, SHA-256 `2f8a928b9af4a44232493b37c5324bcb14a06873a4d97315cf3b2c7653ea06b1`. The download is checked before it gets its final name. A download that differs is deleted and the script stops, so no unchecked file is ever parsed.
- `--verify-only` checks every file in the manifest, and GeoVirus against its pinned values.

### mappings/

Each file is a copy of the worked example's [geonames.toml](../../docs/examples/geonames/geonames.toml), which explains every key. The copies differ only in:

- `path`, which points into `../data/` (paths in a mapping are relative to the mapping file);
- `keep_if`: `cities15000.toml`, `cities500.toml` and `allCountries.toml` have none, so every row is kept; `allCountries-PA.toml` keeps the example's filter (feature classes `P` and `A`).

A test checks that the copies equal the example apart from those two keys, so the two can't drift apart.

### synthtext.py

```console
python tools/geonames/synthtext.py tools/geonames/data/cities500.txt [--seed 1] [--docs 1000] [--words 200]
```

Writes one `.txt` file per document and a `manifest.json` into `data/synthetic/<file stem>-<seed>/`. The text is sentences of 8 to 20 words over a fixed list of 210 common English words, written in the script. About one word in five starts a place name instead: 70% exactly as in the file, 30% with one character changed, inserted or deleted, so that threshold 0.8 has something to find. Place names are the file's distinct `name` and `asciiname` values. This mirrors the synthetic text of `tools/retrieval-eval`.

The same file, seed and sizes give byte-identical output on every Python version: every choice comes from `random.Random.random()`, the only method whose output Python keeps the same across versions. The manifest records the inputs, the GeoNames file's SHA-256, how many words were place names, and each document's SHA-256.

### bench.py

```console
uv run python tools/geonames/bench.py [--vocabularies cities15000,cities500] [--texts geovirus,medmentions] [--budget 600]
    [--thresholds 1.0,0.8] [--repeats 1] [--seed 0] [--previous OLD.json]
```

1. Builds the release CLI (`cargo build --release -p mantis-extractor-cli`; `--no-cargo` skips it). The Python extension is the one `uv sync` installed, which maturin builds with the release profile.
2. **Builds** each vocabulary with `build --mapping mappings/<vocabulary>.toml --source-name geonames` into `data/indexes/`. [measure_command.py](../retrieval-eval/measure_command.py) records the wall time and peak memory (Windows; elsewhere only the time). The CLI's output goes to `data/logs/`. `info` gives the term and concept counts and the file size. `--skip-build` reuses built indexes.
3. **Count check:** counts, in Python and independently of the core, the rows each mapping keeps: 19 fields, every `keep_if` test passed, at least one term that isn't blank. The result is reported next to the index's concept count. `--skip-count` skips it; on allCountries it takes about a minute.
4. **Matching:** opens each index trusted (`Vocabulary.open`) and matches with a one-source `Extractor`, one document per call on one thread. Jaccard at thresholds 1.0 and 0.8, other options default. One untimed pass warms the cache, then a timed pass records each document's time. Every loop stops after `--budget` seconds (default 600) and prints progress every 10 s. `--thresholds` changes the thresholds (for example `1.0,0.9,0.8`).
   - **`--repeats N`** (default 1) times each cell N times. With 1, each cell gets its untimed pass and then its timed pass, one cell after another, as before. With more, every index is opened first, every cell's untimed pass comes next, and then N rounds each time every cell once, in an order shuffled with `random.Random(seed + round)` (`--seed`, default 0). The shuffle keeps drift over the run from lining up with vocabulary size. Every pass is tallied, and a pass whose matches differ from the first pass's is reported (matching is deterministic, so that would be a bug).
   - The script never pins itself. To run on one core, start it pinned, and it records the affinity it was given. On Windows, for logical CPU 2 (a performance core on the maintainer's i9-12900K):

     ```console
     cmd /c start "" /b /wait /affinity 4 .venv\Scripts\python.exe tools/geonames/bench.py --no-cargo --thresholds 1.0,0.9,0.8 --repeats 5 --seed 20261222 --previous target/x4b/run8.json
     ```

     The builds inherit the affinity. `build` is single-threaded, so pinning doesn't starve it.
   - **GeoVirus:** each `<article>`'s `<text>`, read with `xml.etree.ElementTree` after the hash check. The annotations are ignored.
   - **Synthetic:** the text `synthtext.py` generated from `cities500.txt` with the default settings, for every index, so all indexes see the same text. Each document is checked against the manifest.
   - **MedMentions:** the first 1,000 documents (title and abstract) of the `full` corpus, read with `tools/medmentions/pubtator.py`.
5. **Reports** open time, documents/s, MB/s, p50 and p99 per document, groups, entries, the largest group, and groups and entries again after the exclude list. Writes `results/benchmark.md` and `results/benchmark.json` (`--out` changes the name), with the machine, the process's CPU affinity, the commit, `bench.py`'s SHA-256 and whether the benchmark's tools had uncommitted changes, how the CLI and the extension were built, the GeoNames download dates and hashes, and the SHA-256 of the synthetic text's manifest.
   - **With `--repeats N`:** docs/s, s and MB/s are medians of the N passes, with the lowest and highest docs/s as a `Range` column. p50 and p99 are over every timed document of every pass. If the time limit stops a cell's passes at different documents, the cell's figures and the comparison of matches cover only the documents every pass finished (its `Documents`), and each pass in the JSON keeps what it timed. The JSON keeps every key it had, with those meanings, and adds `repeats`, `docs_per_second_min`, `docs_per_second_max` and `passes` (one entry per pass) to each cell, and `repeats`, `seed`, `rounds` and `tally_mismatches` at the top.
   - **`--previous OLD.json`** adds a section comparing this run with an earlier `benchmark.json`. Each text gets a table of docs/s before and now, the ratio, and whether the match counts are equal. Under each table, one line per threshold says whether docs/s falls as the term count grows.

Nothing from GeoNames, GeoVirus, MedMentions or the generated text is written to the results or to the logs, with one exception: `results/examples/` holds the worked examples' output, with GeoNames IDs, names and categories under CC BY 4.0 and the attribution line ([examples.py](#examplespy)). `--top-terms N` prints the N most frequent matched terms on MedMentions to the terminal, to help review `exclude.txt`. Don't save that output in the repository.

### examples.py

```console
uv run python tools/geonames/examples.py --write   # run the examples and write results/examples/
uv run python tools/geonames/examples.py           # run them again and compare with the saved files
```

Runs both worked examples, [GeoNames](../../docs/examples/geonames/README.md) and [several sources](../../docs/examples/several-sources/README.md), eight times in all: through `match --config extractor.toml` and through `example.py`, at two settings each (GeoNames at thresholds 1.0 and 0.9; several sources with the default and with `cross_source = "source_order"`). The example files are never changed: a run at the second setting uses a copy with one line changed, in `target/x8/`, and the result files show the change as a diff.

- **It needs the 2026-12-22 `cities500.txt`** (SHA-256 `36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16`), pinned in the script. Both modes stop if the file is missing or differs: GeoNames changes every day, so a newer download gives other places and IDs. `--data` points to another copy of the same file. It also needs the release CLI (`cargo build --release -p mantis-extractor-cli`; `--cli` points elsewhere) and `uv sync`'s extension (`--python` picks another interpreter).
- **`--write`** writes `results/examples/geonames.md` and `.jsonl`, and `several-sources.md` and `.jsonl`: the commit, the builds and their SHA-256, the download, the machine, the example files (quoted, or by SHA-256 of their text with LF line endings), the text, and for each run its command, change and every printed line. The script checks first that each `example.py` run prints its CLI run's matches, and stops if not.
- **The check** (no option) reruns everything and compares each run's command, change and output, the text and the example files' hashes with the saved files. It ignores the date, commit, builds and machine. On a difference it prints a unified diff per part and exits with status 1. If an example file changed since the files were written, it says so: run `--write` and review the diff.
- **Time:** about 15 seconds on the maintainer's machine, mostly building the GeoNames vocabulary twice per run.
- `tests/python/test_example_results.py` keeps the READMEs, the Markdown and JSON lines files and the committed example files equal, offline, in CI.

### exclude.txt

One name per line, compared exactly with a match's `term`: case and spaces count. Blank lines and lines starting with `#` are skipped. An entry whose term is in the list is dropped from the counts, and a group with no entries left is dropped too. This is a filter in the benchmark only: the core has no exclude option. The list has fewer than 200 names, in these groups:

1. **Function words** that are also GeoNames names, found in the M9 proposal (10): "The", "This", "Our", "Here", "All", "For", "Among", "Thus", "Both" and "During". Capitalized at the start of a sentence, they match places exactly.
2. **Other function words and common English words** (67), from the 200 most frequent terms on MedMentions with `allCountries` and `allCountries-PA` at thresholds 1.0 and 0.8 (`--top-terms 200`): words that are nearly always ordinary English when capitalized at the start of a sentence or in a title. Examples: "May", "Most", "Central", "First", "English", "Green", "Valley". Also "Equality" and "Independence", which threshold 0.8 matches in "quality" and "independent".
3. **Biomedical and research words** (61), from the same counts: words such as "Hospital", "Health", "Data", "Bone" and "Patient", which are places somewhere but in clinical text are nearly always the ordinary word; prefixes and abbreviations such as "Non", "Meta", "Ser" and "Pol"; and "Wiley", from copyright lines.

Left off the list, although they top the counts:
- **Real places,** such as countries, cities and US states, even where the text names an institution there ("Oxford", "Bethesda").
- **Personal names and eponyms,** such as "Cox", "Lee", "Hamilton", "Cochrane", "Lund" (the Lund and Browder chart) and "Kawasaki" (Kawasaki disease).
- **Fuzzy matches whose term isn't an English word,** such as "Espinal" (matched in "spinal") or "Americana". An exact-term list can only remove these place by place.

## Tests

```console
uv run pytest tools/geonames
```

Offline, on synthetic data only: the GeoNames fixture `crates/core/tests/fixtures/synthetic/geonames.txt` (made-up names, IDs `9000001`–`9000014`) and small files written by the tests. They cover the mappings against the example, the manifest and the pinned-hash check of `fetch.py`, the determinism and place-name share of `synthtext.py`, and the exclude filter, count check, repeats and round orders, summaries (also of passes the time limit stopped at different documents), affinity, JSON keys and `--previous` comparison of `bench.py`, and the copies with one line changed, the writers, the comparison, the cross-interface check and the hash check of `examples.py` (with all eight runs on the fixture when the CLI is built). On Windows one test starts a process with `start /affinity 4` and reads the affinity back.

## Attribution and licences

- **GeoNames:** Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0. The synthetic text contains GeoNames names, so it carries the same attribution. It is generated locally and never committed.
- **GeoVirus:** a corpus of news articles about disease outbreaks with annotated place names, from the repository [milangritta/Pragmatic-Guide-to-Geoparsing-Evaluation](https://github.com/milangritta/Pragmatic-Guide-to-Geoparsing-Evaluation) at commit `6947d464da1904e5ce68e90ea906997eb02ea73f`, which accompanies the paper Milan Gritta, Mohammad Taher Pilehvar and Nigel Collier, "A Pragmatic Guide to Geoparsing Evaluation" (preprint [arXiv:1810.12368](https://arxiv.org/abs/1810.12368); accepted by Springer's *Language Resources and Evaluation*). The repository is licensed under GPL-3.0, and GeoVirus's article texts come from Wikinews. It is downloaded by `fetch.py`, never committed, and used only as text to match.
- **MedMentions** (CC0) is fetched by [tools/medmentions](../medmentions/README.md).
