"""M8b step 4: where group mode's extra time goes in nlp.pipe, against ents mode.

Run in the M3 environment (tools/compare/environment.yml), which has spaCy and the wheel, with
an index built beforehand (M10a). One mode per process, so neither inherits the other's
interned strings or heap:

    conda activate mantis-compare
    for mode in ents group; do
      python tools/retrieval-eval/spacy_modes.py \
          --mantis-index target/m10a/mantis/umls-2026AB.mantis \
          --stopwords target/m10a/stopwords.json --docs 200 --result-type $mode
    done

The pipeline is the one M10a's batch-size runs used: a blank English pipeline with only this
component, Jaccard 0.7 and QuickUMLS's stopwords, nlp.pipe at batch size 1,000 (32 Docs per
Rust call), after a warm-up on 20 other documents. The component's Rust call and its writing
step are timed separately, and the time between them is spaCy's own: tokenizing and moving
Docs through nlp.pipe. Only aggregate numbers are printed (R12).

To profile a run, put it under py-spy, for example
``py-spy record --native --format speedscope -o out.json -- python ...``.
"""

import argparse
import gc
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/retrieval-eval"))
from quickumls_timing import OPTIONS, documents  # noqa: E402

WARMUP = 20
SEGMENT = 100


def main() -> None:  # noqa: PLR0915 - one report, step by step
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--mantis-index", type=Path, required=True)
    parser.add_argument("--stopwords", type=Path, required=True)
    parser.add_argument("--docs", type=int, default=200)
    parser.add_argument("--result-type", choices=("ents", "group"), required=True)
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument(
        "--no-gc", action="store_true", help="turn off Python's cyclic garbage collector"
    )
    args = parser.parse_args()

    import spacy  # noqa: PLC0415

    import mantis_extractor  # noqa: PLC0415

    texts = documents(WARMUP + args.docs, 0)["abstract"]
    warmup, timed_texts = texts[:WARMUP], texts[WARMUP:]
    nlp = spacy.blank("en")
    config = {
        "sources": {"umls": OPTIONS | {"index": str(args.mantis_index)}},
        "result_type": args.result_type,
        "use_spacy_stopwords": False,
        "stopwords": json.loads(args.stopwords.read_text()),
    }
    component: Any = nlp.add_pipe("mantis_extractor", config=config)
    for _ in nlp.pipe(warmup):
        pass

    seconds = {"rust": 0.0, "write": 0.0}
    calls = {"rust": 0, "write": 0}

    def timed(name: str, function: Any) -> Any:
        def call(*a: Any, **k: Any) -> Any:
            started = time.perf_counter()
            try:
                return function(*a, **k)
            finally:
                seconds[name] += time.perf_counter() - started
                calls[name] += 1

        return call

    extractor = component._extractor
    original_match = extractor._match_token_arrays
    original_write = component._write

    class Timed:
        """The extractor with its batch call timed; everything else passes through."""

        def __getattr__(self, name: str) -> Any:
            return getattr(extractor, name)

    timed_extractor = Timed()
    timed_extractor._match_token_arrays = timed("rust", original_match)  # type: ignore[attr-defined]
    component._extractor = timed_extractor
    component._write = timed("write", original_write)

    collections_before = sum(s["collections"] for s in gc.get_stats())
    if args.no_gc:
        gc.disable()
    spans = 0
    marks: list[tuple[float, float]] = []  # (total, Rust) seconds at every SEGMENT documents
    started = time.perf_counter()
    for i, doc in enumerate(nlp.pipe(timed_texts, batch_size=args.batch_size), 1):
        if i % SEGMENT == 0:
            marks.append((time.perf_counter() - started, seconds["rust"]))
            print(f"{i} documents, {marks[-1][0]:.0f} s", file=sys.stderr, flush=True)
        if args.result_type == "ents":
            spans += len(doc.ents)
        else:
            spans += sum(len(group) for group in doc.spans.values())
    total = time.perf_counter() - started
    gc.enable()
    collections = sum(s["collections"] for s in gc.get_stats()) - collections_before

    n = len(timed_texts)
    rest = total - seconds["rust"] - seconds["write"]
    print(
        f"### {args.result_type} mode ({n} MedMentions abstracts after the first {WARMUP}, "
        f"batch size {args.batch_size}{', garbage collector off' if args.no_gc else ''})\n"
    )
    print(
        f"mantis_extractor {mantis_extractor.__version__}, spaCy {spacy.__version__}, "
        f"Python {sys.version.split()[0]}. {spans / n:.1f} spans per document; "
        f"{collections} garbage collections during the run.\n"
    )
    print("| part | ms per document | share |\n|---|---:|---:|")
    for label, value in [
        (f"Rust call (`_match_token_arrays`, {calls['rust']} calls)", seconds["rust"]),
        ("writing to the Doc (`_write`)", seconds["write"]),
        ("spaCy: tokenizer and nlp.pipe", rest),
        ("total", total),
    ]:
        print(f"| {label} | {value * 1e3 / n:.2f} | {100 * value / total:.1f}% |")
    if len(marks) > 1:
        print(f"\nms per document in each block of {SEGMENT} documents, total and Rust call:\n")
        print("| documents | total | Rust call |\n|---|---:|---:|")
        previous = (0.0, 0.0)
        for k, mark in enumerate(marks):
            per = [(mark[j] - previous[j]) * 1e3 / SEGMENT for j in (0, 1)]
            print(f"| {k * SEGMENT + 1} to {(k + 1) * SEGMENT} | {per[0]:.1f} | {per[1]:.1f} |")
            previous = mark
    print()


if __name__ == "__main__":
    main()
