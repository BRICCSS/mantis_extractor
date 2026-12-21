"""Prepare the M3.5 inputs: a seeded MedMentions sample, spaCy tokens, gold
mentions, a vocabulary with made-up concept IDs, and shared match options.

Run in the ``mantis-compare`` conda environment (tools/compare/environment.yml).
Everything is written to the output folder, which must not be tracked by git:
it holds MedMentions annotations and the mapping from real CUIs to made-up IDs.
"""

import argparse
import json
import random
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import spacy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "medmentions"))

from pubtator import Document, read

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SEED = 35
SIZE = 500
FIRST_ID = 9_000_001
LAST_ID = 9_999_999
VOCABULARY_SET = "st21pv"
# M3 stopwords: NLTK English plus QuickUMLS domain stopwords, as archived by M3.
M3_OPTIONS = REPO / "tools/compare/results/raw.zip"
# QuickUMLS defaults, with the product default for invalid middle tokens (D12).
RUN = {
    "threshold": 0.7,
    "similarity_name": "jaccard",
    "window": 5,
    "min_match_length": 3,
    "overlapping_criteria": "score",
    "accepted_categories": None,
    "keep_uppercase": False,
    "best_match": True,
    "stop_at_invalid_middle": True,
}
BUILD = {"language": "ENG", "lowercase": True, "normalize_unicode": True}


def write_json(path: Path, obj: object) -> None:
    path.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def load_corpora(data: Path) -> dict[str, dict[str, Document]]:
    corpora = {
        name: {d.pmid: d for d in read(data / name / "data/corpus_pubtator.txt")}
        for name in ("full", "st21pv")
    }
    full, st21pv = corpora["full"], corpora["st21pv"]
    if full.keys() != st21pv.keys() or any(full[k].text != st21pv[k].text for k in full):
        raise SystemExit("full and st21pv disagree on document text")
    return corpora


def made_up_ids(docs: dict[str, Document]) -> dict[str, str]:
    cuis = sorted({m.cui for d in docs.values() for m in d.mentions})
    if FIRST_ID + len(cuis) - 1 > LAST_ID:
        raise SystemExit("too many concepts for the made-up ID range")
    return {cui: f"C{FIRST_ID + i}" for i, cui in enumerate(cuis)}


def write_vocabulary(docs: dict[str, Document], ids: dict[str, str], folder: Path) -> int:
    """Every distinct mention string becomes a term of each made-up concept it
    annotates. The most frequent string of a concept (ties: smallest) is preferred."""
    counts: dict[str, Counter[str]] = {}
    for doc in docs.values():
        for m in doc.mentions:
            if "|" in m.text or "\n" in m.text:
                raise SystemExit("mention text cannot be stored in RRF")
            counts.setdefault(ids[m.cui], Counter())[m.text] += 1
    folder.mkdir(parents=True, exist_ok=True)
    rows = 0
    with (folder / "MRCONSO.RRF").open("w", encoding="utf-8", newline="\n") as conso:
        for cid in sorted(counts):
            terms = sorted(counts[cid].items(), key=lambda kv: (-kv[1], kv[0]))
            for rank, (term, _) in enumerate(terms):
                fields = [""] * 18
                fields[0], fields[1], fields[6], fields[14] = cid, "ENG", "YN"[rank > 0], term
                conso.write("|".join(fields) + "|\n")
                rows += 1
    with (folder / "MRSTY.RRF").open("w", encoding="utf-8", newline="\n") as sty:
        for cid in sorted(counts):
            sty.write(f"{cid}|SYN|||||\n")
    return rows


def token_record(t: Any, *, with_syntax: bool) -> dict[str, Any]:
    return {
        "text": t.text,
        "start": t.idx,
        "end": t.idx + len(t),
        "whitespace_after": t.whitespace_,
        "is_punct": t.is_punct,
        "is_space": t.is_space,
        "is_bracket": t.is_bracket,
        "like_num": t.like_num,
        # Without syntax: no tag matches ADP/DET/CONJ, and the lemma falls back to
        # lowercased text, exactly as for the built-in tokenizers (core spans.rs).
        "pos": t.pos_ if with_syntax else "",
        "lemma": t.lemma_ if with_syntax else t.text.lower(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--data", type=Path, default=REPO / "tools/medmentions/data")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--size", type=int, default=SIZE)
    args = parser.parse_args()
    out: Path = args.output
    out.mkdir(parents=True, exist_ok=True)

    corpora = load_corpora(args.data)
    pmids = sorted(corpora["full"], key=int)
    sample = sorted(random.Random(args.seed).sample(pmids, args.size), key=int)
    write_json(out / "sample.json", {"seed": args.seed, "size": args.size, "pmids": sample})
    texts = {p: corpora["full"][p].text for p in sample}
    write_json(out / "documents.json", texts)

    ids = made_up_ids(corpora[VOCABULARY_SET])
    with (out / "cui_map.tsv").open("w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{real}\t{fake}\n" for real, fake in ids.items())
    rows = write_vocabulary(corpora[VOCABULARY_SET], ids, out / "vocabulary")
    gold = {
        "full": {p: [[m.start, m.end] for m in corpora["full"][p].mentions] for p in sample},
        VOCABULARY_SET: {
            p: [[m.start, m.end, ids[m.cui]] for m in corpora[VOCABULARY_SET][p].mentions]
            for p in sample
        },
    }
    write_json(out / "gold.json", gold)

    with zipfile.ZipFile(M3_OPTIONS) as archive:
        stopwords = json.loads(archive.read("options.json"))["stopwords"]
    runs = {
        "syntax": RUN | {"ignore_syntax": False},
        "ignore-syntax": RUN | {"ignore_syntax": True},
    }
    write_json(out / "options.json", {"build": BUILD, "stopwords": stopwords, "runs": runs})

    nlp = spacy.load("en_core_web_sm")
    values = list(texts.values())
    for text in values:  # Untimed warm-up, as for the Rust candidates.
        nlp.tokenizer(text)
    started = time.perf_counter()
    count = sum(len(nlp.tokenizer(text)) for text in values)
    tokenizer_seconds = time.perf_counter() - started
    started = time.perf_counter()
    docs = list(nlp.pipe(values, n_process=1))
    pipeline_seconds = time.perf_counter() - started
    for name, with_syntax in (("spacy", True), ("spacy-nopos", False)):
        write_json(
            out / f"tokens.{name}.json",
            {
                p: {
                    "text": doc.text,
                    "tokens": [token_record(t, with_syntax=with_syntax) for t in doc],
                }
                for p, doc in zip(sample, docs, strict=True)
            },
        )
    characters = sum(len(t) for t in values)
    write_json(
        out / "timing.spacy.json",
        {
            "spacy-tokenizer": {
                "documents": len(values),
                "characters": characters,
                "tokens": count,
                "seconds": tokenizer_seconds,
                "documents_per_second": len(values) / tokenizer_seconds,
            },
            "spacy-pipeline": {
                "documents": len(values),
                "characters": characters,
                "tokens": sum(len(d) for d in docs),
                "seconds": pipeline_seconds,
                "documents_per_second": len(values) / pipeline_seconds,
            },
        },
    )
    write_json(
        out / "environment.json",
        {
            "python": sys.version.split()[0],
            "spacy": spacy.__version__,
            "model": f"{nlp.meta['lang']}_{nlp.meta['name']} {nlp.meta['version']}",
            "vocabulary_set": VOCABULARY_SET,
            "concepts": len(ids),
            "terms": rows,
        },
    )
    print(f"{len(sample)} documents, {len(ids)} concepts, {rows} terms -> {out}")


if __name__ == "__main__":
    main()
