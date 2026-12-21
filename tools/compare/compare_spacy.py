"""Compare medspaCy's QuickUMLS component with the mantis_extractor component (M6, step 15).

Both components run the M3 fixtures (data/documents.json) over en_core_web_sm tokens, in ents
mode, with the same settings for every M3 configuration: QuickUMLS's stopwords (NLTK's English
list plus its domain words) as the component's stopwords, spaCy's is_stop off, and invalid
middle tokens allowed except in the comma-strict probe. Each component runs in its own process,
because this component's read-only span attributes replace medspaCy's (proposal Q21).

Every difference is then traced to M3. A component writes to doc.ents the first entry of each
match group, skipping spans that overlap one already written (proposal §3). Applying that rule
to M3's saved groups (results/raw.zip) must give each component's entities exactly; where the
two components differ, M3's report must have labeled the group differences for the same
configuration and document (results/report.json.gz).

    $env:PYTHONHASHSEED = '0'
    python tools/compare/compare_spacy.py target/compare-m6 tools/compare/results
"""

import argparse
import gzip
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parents[1] / "crates/core/tests/fixtures/synthetic"
COMPONENTS = ("medspacy", "mantis")

Ent = tuple[int, int, str]


def write_json(path: Path, obj: object) -> None:
    path.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def read_raw(name: str) -> Any:
    with zipfile.ZipFile(HERE / "results/raw.zip") as archive:
        return json.loads(archive.read(name).decode("utf-8"))


def saved_tokens(doc: Any) -> dict[str, object]:
    """Tokens in M3's tokens.json format, to check both runs saw M3's tokenization."""
    return {
        "text": doc.text,
        "tokens": [
            {
                "text": t.text,
                "start": t.idx,
                "end": t.idx + len(t),
                "whitespace_after": t.whitespace_,
                "is_punct": t.is_punct,
                "is_space": t.is_space,
                "is_bracket": t.is_bracket,
                "like_num": t.like_num,
                "pos": t.pos_,
                "lemma": t.lemma_,
            }
            for t in doc
        ],
    }


def component_config(kind: str, run: dict[str, Any], index: str, stopwords: list[str]) -> dict:
    shared = {
        "threshold": run["threshold"],
        "similarity_name": run["similarity_name"],
        "window": run["window"],
        "min_match_length": run["min_match_length"],
        "overlapping_criteria": run["overlapping_criteria"],
        "keep_uppercase": run["keep_uppercase"],
    }
    if kind == "medspacy":
        return shared | {
            "quickumls_fp": index,
            "accepted_semtypes": run["accepted_categories"],
            "best_match": run["best_match"],
            "ignore_syntax": run["ignore_syntax"],
            "result_type": "ents",
        }
    # QuickUMLS's entry order (D12 item 5), as M3's saved groups have it.
    source = shared | {"index": index, "rank_by_similarity": False}
    if run["accepted_categories"] is not None:
        source["accepted_categories"] = run["accepted_categories"]
    return {
        "sources": {"synthetic": source},
        "result_type": "ents",
        "best_match": run["best_match"],
        "ignore_syntax": run["ignore_syntax"],
        "use_spacy_stopwords": False,
        "stopwords": stopwords,
        "stop_at_invalid_middle": run["stop_at_invalid_middle"],
    }


def build_index(kind: str, build: dict[str, Any], folder: Path) -> str:
    if kind == "medspacy":
        flags = [
            f"--{key.replace('_', '-')}" for key in ("lowercase", "normalize_unicode") if build[key]
        ]
        command = [sys.executable, "-m", "quickumls.install", "--language", build["language"]]
        subprocess.run([*command, *flags, str(FIXTURE), str(folder)], check=True)
        return str(folder)
    import mantis_extractor  # noqa: PLC0415 - only the mantis process imports it

    pointer = folder / "synthetic.mantis"
    mantis_extractor.build_index(
        FIXTURE / "MRCONSO.RRF",
        FIXTURE / "MRSTY.RRF",
        pointer,
        language=build["language"],
        lowercase=build["lowercase"],
        normalize_unicode=build["normalize_unicode"],
    )
    return str(pointer)


def run_component(kind: str, output: Path) -> None:
    """One component over every configuration and document; writes <kind>.json."""
    import spacy  # noqa: PLC0415 - spaCy loads only in the worker processes

    if kind == "medspacy":
        # Registers the "medspacy_quickumls" factory; medspaCy has no entry point for it.
        import quickumls.spacy_component  # noqa: F401, PLC0415

    options = read_raw("options.json")
    texts = json.loads((HERE / "data/documents.json").read_text("utf-8"))
    nlp = spacy.load("en_core_web_sm", exclude=["ner"])
    docs = dict(zip(texts, nlp.pipe(texts.values()), strict=True))
    if {name: saved_tokens(doc) for name, doc in docs.items()} != read_raw("tokens.json"):
        raise SystemExit("en_core_web_sm tokens differ from M3's tokens.json")
    stopwords = list(options["stopwords"])
    results: dict[str, dict[str, list[list[object]]]] = {}
    with tempfile.TemporaryDirectory() as folder:
        index = build_index(kind, options["build"], Path(folder))
        for name, run in options["runs"].items():
            component = nlp.create_pipe(
                "medspacy_quickumls" if kind == "medspacy" else "mantis_extractor",
                config=component_config(kind, run, index, stopwords),
            )
            if kind == "medspacy" and component.quickumls._stopwords != set(stopwords):
                raise SystemExit("QuickUMLS stopwords differ from M3's options")
            results[name] = {}
            for document, doc in docs.items():
                found = component(doc.copy())
                results[name][document] = [
                    [e.start_char, e.end_char, e.label_, float(e._.similarity)] for e in found.ents
                ]
            del component  # Release QuickUMLS's database handles before the folder goes.
    write_json(output / f"{kind}.json", results)


def project(groups: list[list[dict[str, Any]]]) -> list[Ent]:
    """The entities a component writes for match groups (proposal §3, medspaCy's rule)."""
    kept: list[Ent] = []
    for group in groups:
        if not group:
            continue
        first = group[0]
        start, end = first["start"], first["end"]
        if any(start < k_end and k_start < end for k_start, k_end, _ in kept):
            continue
        kept.append((start, end, first["cui"]))
    return sorted(kept)


def compare(output: Path, results: Path) -> None:
    found = {kind: json.loads((output / f"{kind}.json").read_text("utf-8")) for kind in COMPONENTS}
    m3 = {"medspacy": read_raw("quickumls.json"), "mantis": read_raw("rust.json")}
    with gzip.open(HERE / "results/report.json.gz", "rt", encoding="utf-8") as file:
        report = json.load(file)
    totals: Counter[str] = Counter()
    labels: Counter[str] = Counter()
    examples: dict[str, str] = {}
    unexplained: list[str] = []
    max_score_difference = 0.0
    for run, documents in found["medspacy"].items():
        for document, quick_rows in documents.items():
            ents = {
                "medspacy": quick_rows,
                "mantis": found["mantis"][run][document],
            }
            keys: dict[str, list[Ent]] = {
                kind: sorted((s, e, label) for s, e, label, _ in rows)
                for kind, rows in ents.items()
            }
            for kind in COMPONENTS:
                totals[f"{kind}_ents"] += len(keys[kind])
                if keys[kind] != project(m3[kind][run][document]):
                    unexplained.append(f"{run}/{document}: {kind} differs from M3's groups")
            scores = {
                kind: {(s, e, label): score for s, e, label, score in rows}
                for kind, rows in ents.items()
            }
            shared = set(keys["medspacy"]) & set(keys["mantis"])
            totals["shared_ents"] += len(shared)
            for key in shared:
                difference = abs(scores["medspacy"][key] - scores["mantis"][key])
                max_score_difference = max(max_score_difference, difference)
            totals["documents"] += 1
            if keys["medspacy"] == keys["mantis"]:
                totals["equal_documents"] += 1
                continue
            m3_labels = sorted(
                {d["label"] for d in report["runs"][run]["documents"][document]["differences"]}
            )
            if not m3_labels or "unexplained" in m3_labels:
                unexplained.append(f"{run}/{document}: no M3 explanation")
                continue
            label = " + ".join(m3_labels)
            labels[label] += 1
            examples.setdefault(label, f"{run}, {document}")
    configurations = len(found["medspacy"])
    summary = {
        "totals": dict(totals),
        "differences_by_m3_label": dict(sorted(labels.items())),
        "max_shared_score_difference": max_score_difference,
        "unexplained": unexplained,
    }
    write_json(results / "spacy-component.json", summary)
    lines = [
        "# medspaCy component comparison (M6)",
        "",
        f"{configurations} configurations on {totals['documents'] // configurations}"
        f" documents, both components in ents mode. medspaCy wrote {totals['medspacy_ents']:,}"
        f" entities and mantis_extractor {totals['mantis_ents']:,}; {totals['shared_ents']:,} have"
        " the same offsets and label, with a maximum score difference of"
        f" {max_score_difference}. {totals['equal_documents']:,} of {totals['documents']:,}"
        " document runs give identical entities.",
        "",
        "Each component's entities equal the first-entry projection of M3's groups for the same"
        " configuration and document"
        + (" in every case." if not unexplained else "; exceptions are listed below."),
        "",
        "| M3 labels for the document | Document runs that differ | Example |",
        "|---|---:|---|",
        *[f"| {label} | {count} | {examples[label]} |" for label, count in sorted(labels.items())],
        "",
        f"Unexplained: {len(unexplained)}.",
        *[f"- {item}" for item in unexplained],
        "",
    ]
    (results / "spacy-component.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="folder for each component's raw entities")
    parser.add_argument("results", type=Path, nargs="?", help="folder for the report")
    parser.add_argument("--component", choices=COMPONENTS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if os.environ.get("PYTHONHASHSEED") != "0":
        parser.error("set PYTHONHASHSEED=0 before starting Python to reproduce upstream tie order")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.component:
        run_component(args.component, args.output)
        return
    if args.results is None:
        parser.error("give a results folder")
    for kind in COMPONENTS:
        command = [sys.executable, __file__, str(args.output), "--component", kind]
        subprocess.run(command, check=True)
    compare(args.output, args.results)


if __name__ == "__main__":
    main()
