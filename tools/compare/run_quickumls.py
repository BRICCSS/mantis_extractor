"""Build a synthetic index and run real QuickUMLS on persisted spaCy tokenizations."""

import argparse
import itertools
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import nltk
import spacy
from quickumls import QuickUMLS, constants

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parents[1] / "crates/core/tests/fixtures/synthetic"


def write_json(path: Path, obj: object) -> None:
    path.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--grid", type=Path, default=HERE / "grid.json")
    args = parser.parse_args()
    if os.environ.get("PYTHONHASHSEED") != "0":
        parser.error("set PYTHONHASHSEED=0 before starting Python to reproduce upstream tie order")
    # Fail here if setup is incomplete, before QuickUMLS can download its own corpus.
    stopwords = sorted(
        set(nltk.corpus.stopwords.words("english")) | constants.DOMAIN_SPECIFIC_STOPWORDS
    )
    grid = json.loads(args.grid.read_text("utf-8"))
    axes = grid["vary"]
    runs = {
        f"r{i:03d}": grid["match"] | dict(zip(axes, values, strict=True))
        for i, values in enumerate(itertools.product(*axes.values()))
    }
    for strict in [False, True]:
        runs["comma-strict" if strict else "comma-upstream"] = runs["r000"] | {
            "similarity_name": "jaccard",
            "threshold": 1.0,
            "window": 5,
            "best_match": False,
            "ignore_syntax": False,
            "accepted_categories": None,
            "stop_at_invalid_middle": strict,
        }
    args.output.mkdir(parents=True, exist_ok=True)
    options = {"build": grid["build"], "stopwords": stopwords, "runs": runs}
    write_json(args.output / "options.json", options)
    texts = json.loads((HERE / "data/documents.json").read_text("utf-8"))
    nlp = spacy.load("en_core_web_sm")
    docs = dict(zip(texts, nlp.pipe(texts.values()), strict=True))
    tokens = {
        name: {
            "text": doc.text,
            "tokens": [
                dict(
                    text=t.text,
                    start=t.idx,
                    end=t.idx + len(t),
                    whitespace_after=t.whitespace_,
                    is_punct=t.is_punct,
                    is_space=t.is_space,
                    is_bracket=t.is_bracket,
                    like_num=t.like_num,
                    pos=t.pos_,
                    lemma=t.lemma_,
                )
                for t in doc
            ],
        }
        for name, doc in docs.items()
    }
    write_json(args.output / "tokens.json", tokens)
    with tempfile.TemporaryDirectory() as index:
        build = options["build"]
        flags = [
            f"--{key.replace('_', '-')}" for key in ("lowercase", "normalize_unicode") if build[key]
        ]
        subprocess.run(
            [
                sys.executable,
                "-m",
                "quickumls.install",
                "--language",
                build["language"],
                *flags,
                str(FIXTURE),
                index,
            ],
            check=True,
        )
        results = {}
        for name, run in runs.items():
            matcher = QuickUMLS(
                index,
                spacy_component=True,
                accepted_semtypes=run["accepted_categories"],
                **{
                    key: run[key]
                    for key in (
                        "similarity_name",
                        "overlapping_criteria",
                        "threshold",
                        "window",
                        "min_match_length",
                        "keep_uppercase",
                    )
                },
            )
            if set(stopwords) != matcher._stopwords:
                raise ValueError("QuickUMLS and Rust stopword settings differ")
            results[name] = {}
            for document, doc in docs.items():
                groups = matcher._match(
                    doc, best_match=run["best_match"], ignore_syntax=run["ignore_syntax"]
                )
                for group in groups:
                    for entry in group:
                        entry["semtypes"] = sorted(entry["semtypes"])
                results[name][document] = groups
            del matcher  # Release native database handles before removing the temporary index.
        write_json(args.output / "quickumls.json", results)


if __name__ == "__main__":
    main()
