"""Split medspaCy's QuickUMLS component time into _match and the work around it (M10b).

Runs one of time_spacy.py's pipelines (P7: en_core_web_sm; P6: PyRuSH) with medspaCy's
component in ents mode, on MedMentions documents. Each document goes through the pipeline
up to the component, untimed; the component is then timed in two passes:

1. the component itself;
2. a copy of its __call__ (ents mode) with a timer around each part.

It checks that both passes give the same entities, then runs cProfile on the component
for the first --profile-count documents. Prints aggregates only: a JSON summary of mean
ms per document and counts, then the cProfile table.

Run in the comparison environment (mantis-compare for P7, mantis-compare-p6 for P6) from the
repository root:

    python tools/compare/profile_medspacy.py --quickumls-index <folder> --base sm
"""

import argparse
import cProfile
import io
import json
import pstats
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import time_spacy as ts

COUNTS = ("groups", "candidates", "skipped", "added", "ents before")


# instrumented() is a copy of QuickUMLS.__call__ from medspacy_quickumls 3.2
# (quickumls/spacy_component.py), ents mode only, with timers and counters added and
# small rewrites that don't change its result. That code is under the MIT License:
#
# Copyright (c) 2019 Georgetown Information Retrieval Lab
#
# Permission is hereby granted, free of charge, to any person obtaining a copy of this
# software and associated documentation files (the "Software"), to deal in the Software
# without restriction, including without limitation the rights to use, copy, modify,
# merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
# permit persons to whom the Software is furnished to do so, subject to the following
# conditions:
#
# The above copyright notice and this permission notice shall be included in all copies
# or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
# PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
# HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
# CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR
# THE USE OR OTHER DEALINGS IN THE SOFTWARE.
def instrumented(self: Any, doc: Any, t: Counter[str]) -> Any:
    """medspaCy's component on one document, adding time per part (ns) and counts to t."""
    from quickumls.umls_match import UmlsMatch  # noqa: PLC0415

    a = time.perf_counter_ns()
    matches = self.quickumls._match(
        doc, best_match=self.best_match, ignore_syntax=self.ignore_syntax
    )
    b = time.perf_counter_ns()
    t["_match"] += b - a
    tokens_in_ents_set: set[int] = set()
    for ent in doc.ents:
        for token_index in range(ent.start, ent.end):
            tokens_in_ents_set.add(token_index)
    t["setup"] += time.perf_counter_ns() - b
    for match in matches:
        t["groups"] += 1
        for d in match:
            t["candidates"] += 1
            s = time.perf_counter_ns()
            cui = d["cui"]
            self.nlp.vocab.strings.add(cui)
            label = self.nlp.vocab.strings[cui]
            s1 = time.perf_counter_ns()
            span = doc.char_span(int(d["start"]), int(d["end"]), label=label)
            s2 = time.perf_counter_ns()
            candidate = set(range(span.start, span.end))
            overlap = len(tokens_in_ents_set.intersection(candidate)) > 0
            s3 = time.perf_counter_ns()
            t["vocab"] += s1 - s
            t["char_span"] += s2 - s1
            t["overlap check"] += s3 - s2
            if overlap:
                t["skipped"] += 1
                continue
            tokens_in_ents_set.update(candidate)
            span._.similarity = d["similarity"]
            span._.semtypes = d["semtypes"]
            span._.umls_matches.add(UmlsMatch(cui, d["semtypes"], d["similarity"]))
            s4 = time.perf_counter_ns()
            t["extensions"] += s4 - s3
            t["ents before"] += len(doc.ents)
            doc.ents = [*list(doc.ents), span]
            t["doc.ents ="] += time.perf_counter_ns() - s4
            t["added"] += 1
    return doc


def quiet_pyrush() -> None:
    """PyRuSH logs every sentence at debug level through loguru; keep the output readable."""
    try:
        from loguru import logger  # noqa: PLC0415
    except ImportError:
        return
    logger.remove()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quickumls-index", required=True, help="QuickUMLS index folder")
    parser.add_argument("--base", choices=("sm", "rush-context"), default="sm")
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--profile-count", type=int, default=100)
    parser.add_argument("--threshold", type=float, default=0.9)
    parser.add_argument("--work", type=Path, default=ts.ROOT / "target/profile-medspacy")
    args = parser.parse_args()
    ts.OPTIONS["threshold"] = args.threshold
    ts.TEXT_SOURCE[0] = "medmentions"
    ts.PREBUILT["medspacy"] = args.quickumls_index
    quiet_pyrush()

    nlp = ts.base_pipeline(args.base)
    component = ts.add_component(nlp, "medspacy", 0, args.work)
    upstream = [proc for name, proc in nlp.pipeline if name != "medspacy_quickumls"]
    docs = ts.texts(0, args.count)

    def prepare(text: str) -> Any:
        doc = nlp.make_doc(text)
        for proc in upstream:
            doc = proc(doc)
        return doc

    def run(instrument: bool) -> tuple[Counter[str], list[Any]]:
        totals: Counter[str] = Counter()
        ents: list[Any] = []
        for i, text in enumerate([*docs[: ts.WARMUP], *docs]):
            timed = i >= ts.WARMUP
            doc = prepare(text)
            started = time.perf_counter_ns()
            if instrument:
                doc = instrumented(component, doc, totals if timed else Counter())
            else:
                doc = component(doc)
            elapsed = time.perf_counter_ns() - started
            if timed:
                totals["component"] += elapsed
                ents.append([(e.start, e.end, e.label_) for e in doc.ents])
        return totals, ents

    original, ents_original = run(instrument=False)
    parts, ents_instrumented = run(instrument=True)
    n = len(docs)
    summary = {
        "pipeline": [name for name, _ in nlp.pipeline],
        "docs": n,
        "threshold": args.threshold,
        "same_ents": ents_original == ents_instrumented,
        "component_ms_per_doc": original["component"] / n / 1e6,
        "instrumented_ms_per_doc": {
            k: v / n / 1e6 for k, v in sorted(parts.items()) if k not in COUNTS
        },
        "per_doc": {k: parts[k] / n for k in COUNTS},
    }
    print(json.dumps(summary, indent=1))

    prepared = [prepare(text) for text in docs[: args.profile_count]]
    profile = cProfile.Profile()
    profile.enable()
    for doc in prepared:
        component(doc)
    profile.disable()
    out = io.StringIO()
    pstats.Stats(profile, stream=out).sort_stats("tottime").print_stats(25)
    print(out.getvalue())


if __name__ == "__main__":
    main()
