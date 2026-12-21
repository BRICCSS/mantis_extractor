# MedMentions accuracy and speed against QuickUMLS (M7)

This folder scores Mantis Extractor and QuickUMLS against MedMentions' gold annotations on a current UMLS release (R5.3, D6), and times the same runs. Both engines use the same vocabulary, settings and tokens. The results are in [results/medmentions-umls-2026AB.md](results/medmentions-umls-2026AB.md). Published MedMentions results from other papers, as context for these numbers, are in [results/medmentions-published.md](results/medmentions-published.md).

Nothing from UMLS is committed (D5). Mapped gold, CUI and type lists go in `tools/accuracy/data/` and runs in `target/m7/`, both git-ignored. The scripts print and write aggregate numbers only.

## What you need

- A UMLS release folder holding `MRCONSO.RRF`, `MRCUI.RRF`, `MRSTY.RRF` and `MRSAB.RRF`, named by `--meta` or `MANTIS_EXTRACTOR_UMLS_DIR`.
- MedMentions, fetched with `python tools/medmentions/fetch.py`.
- The `mantis-compare` environment from [tools/compare](../compare/README.md), with NLTK's stopwords installed in it and the locally built Mantis Extractor wheel installed as that README describes.
- The two full-UMLS indexes from M10a, built as in [tools/retrieval-eval](../retrieval-eval/README.md#real-umls-m10a): `target/m10a/mantis/umls-2026AB.mantis` and `target/m10a/quickumls-index`.
- The release CLI: `cargo build --release -p mantis-extractor-cli`.

Every path is an argument or environment variable, so a CI job can call the scripts unchanged.

## Reproduce

From the repository root, in bash, in the activated `mantis-compare` environment:

```console
export MANTIS_EXTRACTOR_UMLS_DIR='D:\temp_umls\2026AB\META'
export PYTHONHASHSEED=0
PY=<path to the mantis-compare python>
W=target/m7
```

**1. Map the gold CUIs** from UMLS 2017AA to the release (about 25 s):

```console
$PY tools/accuracy/map_cuis.py
```

For each distinct gold CUI it keeps the CUI if it's in MRCONSO, follows MRCUI's synonym (`SY`) rows to exactly one current CUI, or sets it aside: deleted, split, related only (`RB`, `RN`, `RO`), a loop, or not found. For st21pv it then sets aside kept CUIs whose current types aren't among the 21 st21pv types or their descendants (by MRSTY tree number). The 21 types and the 18 source vocabularies are read from the st21pv `ReadMe.md` that `fetch.py` downloads. It prints the counts and exits with status 2 if more than 5% of st21pv mentions are set aside (`--limit`).

**2. Build indexes limited to st21pv's sources** (question 1 of the task). `sources.py` writes a filtered MRCONSO (English rows of the current sources) and a copy of MRSTY for QuickUMLS's installer, and a mapping with `keep_if` on `LAT` and `SAB` for Mantis Extractor:

```console
$PY tools/accuracy/sources.py
mkdir -p $W/mantis $W/quickumls-st21pv-sources
target/release/mantis-extractor build --mapping $W/sources/st21pv-sources.toml \
  --output $W/mantis/umls-2026AB-st21pv-sources.mantis --lowercase --source-name umls
$PY -m quickumls.install --lowercase $W/sources $W/quickumls-st21pv-sources
```

These took 56 s and 10 minutes. Both indexes hold 2,479,124 concepts. [measure_command.py](../retrieval-eval/measure_command.py) records time and peak memory if you wrap the commands in it, as M10a did.

**3. Parse the documents once** with `en_core_web_sm` (about 1 minute). Every spaCy-token run reads these Docs and checks their token digest:

```console
$PY tools/accuracy/run.py parse --work $W
```

**4. Run the engines.** Each `run` command runs Jaccard 0.7, 0.8, 0.9 and 1.0, each threshold in its own process, and skips runs already saved. `--affinity 4` pins the process to logical CPU 2 (a performance core on the i9-12900K); `--budget` stops a run after that many seconds and marks it incomplete.

```console
ALL_S=target/m10a/mantis/umls-2026AB.mantis
SRC_S=$W/mantis/umls-2026AB-st21pv-sources.mantis
ALL_Q=target/m10a/quickumls-index
SRC_Q=$W/quickumls-st21pv-sources
R="$PY tools/accuracy/run.py run --work $W --budget 3600 --affinity 4"
$R --engine mantis --index $ALL_S --label all --filter st21pv
$R --engine mantis --index $ALL_S --label all --filter none
$R --engine mantis --index $SRC_S --label sources --filter st21pv
$R --engine mantis --compat --index $ALL_S --label all --filter st21pv
$R --engine mantis --compat --index $ALL_S --label all --filter none
$R --engine mantis-builtin --index $ALL_S --label all --filter st21pv
$R --engine mantis-builtin --index $ALL_S --label all --filter none
$R --engine quickumls --index $ALL_Q --label all --filter st21pv
$R --engine quickumls --index $ALL_Q --label all --filter none
$R --engine quickumls --index $SRC_Q --label sources --filter st21pv
```

The engines:

- `quickumls`: `QuickUMLS._match` over the saved spaCy Docs, as [agreement_umls.py](../compare/agreement_umls.py) runs it.
- `mantis`: Mantis Extractor over the same Docs through the spaCy component's token-array path, with QuickUMLS's stopwords. `--compat` sets `stop_at_invalid_middle = false` and `rank_by_similarity = false`, QuickUMLS's behavior (D12 items 2 and 5), so those deviations can be measured. The M7 runs predate `rank_by_similarity` and used QuickUMLS's entry order throughout.
- `mantis-builtin`: `Matcher.match` with Mantis Extractor's own tokenizer and its defaults, as a user gets it out of the box.

Settings for all: window 5, minimum length 3, overlap criteria `score`, best match on, `keep_uppercase` off; both indexes are lowercased. `--filter st21pv` passes the st21pv types and their descendants as `accepted_semtypes`; `--filter none` passes no filter. Add `--count 100` to probe the first 100 documents; probes go to `$W/probe`. The whole list took 3 hours 38 minutes on the maintainer's machine. Mantis Extractor's runs took 1 hour 44 minutes of that and QuickUMLS's 1 hour 54 minutes.

**5. Score, and explain the differences** (standard library only):

```console
$PY tools/accuracy/score.py --runs $W/runs --out $W/out
$PY tools/accuracy/differences.py --runs $W/runs --out $W/out
```

`score.py` writes `scores.md` and `scores.json`: exact, overlapping-span and per-document precision, recall and F1 for the test split and all documents, the predictions dropped at set-aside gold spans, tied groups, and the speed of each run (match time, wall time, documents per second from match time, median and p99 per document). A prediction is each match group's top entry. `differences.py` writes `differences.md` and `differences.json`: which predictions differ between the engines and why.

**Precision by similarity band ([task M10b](../../docs/tasks/M10b-default-threshold.md), Part A):** `bands.py` reads saved runs (no new runs). It splits each run's predictions by the similarity of the group's top entry ([0.7, 0.8), [0.8, 0.9), [0.9, 1.0), 1.0) and prints exact precision per band as a Markdown table:

```console
$PY tools/accuracy/bands.py --runs $W/runs --names mantis-all-none-j0.7 mantis-all-st21pv-j0.7
```

**6. Check committed results for UMLS content:**

```console
$PY tools/compare/check_no_umls.py --meta "$MANTIS_EXTRACTOR_UMLS_DIR" tools/accuracy/results/*.md
```

## Tests

```console
uv run pytest tools/accuracy
```

On synthetic data only (made-up concept IDs and types): CUI mapping on hand-written MRCONSO, MRCUI and MRSTY tables, descendant types, the three scores, the saved-run parser and prediction rule, and predicted offsets against the gold offsets of [the PubTator sample](../medmentions/tests/sample_pubtator.txt). Engine runs on UMLS aren't tested here.

## MedMentions

[MedMentions](https://github.com/chanzuckerberg/MedMentions) is released by CZI Meta under the [CC0 license](https://creativecommons.org/publicdomain/zero/1.0/). Its titles and abstracts come from PubMed. Cite it as:

Sunil Mohan and Donghui Li. 2019. *MedMentions: A Large Biomedical Corpus Annotated with UMLS Concepts*. In Proceedings of the 2019 Conference on Automated Knowledge Base Construction (AKBC 2019). [Preprint](https://arxiv.org/abs/1902.09476).
