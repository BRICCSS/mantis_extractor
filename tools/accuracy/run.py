"""Run QuickUMLS and Mantis Extractor over MedMentions for accuracy and speed (M7 step 3, 5).

Every document is the title and abstract joined by one space, as tools/medmentions/pubtator.py
builds it. Three engines:

- quickumls: QuickUMLS._match over en_core_web_sm tokens, as tools/compare/agreement_umls.py
  runs it;
- mantis: Mantis Extractor over the same tokens, through the spaCy component's token-array path,
  with QuickUMLS's stopwords. --compat sets stop_at_invalid_middle = false and
  rank_by_similarity = false, as QuickUMLS behaves (D12 items 2 and 5); without it the defaults
  (both true) are used;
- mantis-builtin: Mantis Extractor's own tokenizer and its defaults (Matcher.match), the line a
  user gets out of the box.

Settings: Jaccard at each --thresholds value, window 5, minimum length 3, overlap criteria
score, best match on, keep_uppercase off; the index decides lowercasing. --filter st21pv passes
tools/accuracy/data/st21pv-semtypes.json (written by map_cuis.py) as accepted_semtypes to both
engines; --filter none passes no filter.

Each threshold runs in its own process (QuickUMLS's SimString reader can't share a file with a
second reader in one process). Each process opens the matcher, matches the first 50 documents
once untimed, then times every document, and saves the match groups (concept, similarity and
preferred flag per entry) and each document's time under --work/runs. These files hold real
concept IDs: keep them under target/ (git-ignored).

    conda activate mantis-compare
    $env:PYTHONHASHSEED = '0'
    python tools/accuracy/run.py parse --work target/m7
    python tools/accuracy/run.py run --engine quickumls --index <folder> --label all \
        --filter st21pv --work target/m7 [--thresholds 0.7,0.8,0.9,1.0] [--count N] \
        [--budget SECONDS] [--step-limit SECONDS] [--affinity MASK]

`parse` saves the spaCy Docs once (target/m7/docs.spacy) so every run reads the same tokens.
--budget stops a run after the document that passes that many seconds, marking it incomplete;
--step-limit stops launching thresholds once the step has run that long. --count limits the run
to the first N documents (a probe); probes are written under --work/probe.

The functions above main() that read and interpret saved runs use the standard library only,
so score.py and the tests can import this module without spaCy or either engine.
"""

import argparse
import gzip
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MEDMENTIONS = ROOT / "tools/medmentions/data/full/data/corpus_pubtator.txt"
ENGINES = ("quickumls", "mantis", "mantis-builtin")
WARMUP = 50
OPTIONS: dict[str, Any] = {
    "similarity_name": "jaccard",
    "window": 5,
    "min_match_length": 3,
    "overlapping_criteria": "score",
    "keep_uppercase": False,
}
PROGRESS_SECONDS = 30.0

# One match group as saved: start, end, and entries [concept ID, similarity, preferred 0/1].
Entry = list[Any]
Group = list[Any]


# ---- Saved runs: standard library only ---------------------------------------------------------


def run_name(engine: str, compat: bool, label: str, filter_name: str, threshold: float) -> str:
    return f"{engine}{'-compat' if compat else ''}-{label}-{filter_name}-j{threshold:g}"


def load_run(path: Path) -> dict[str, Any]:
    """A saved run: {"meta": {...}, "documents": [{"pmid", "seconds", "groups"}]}."""
    with gzip.open(path, "rt", encoding="utf-8") as f:
        run = json.load(f)
    for doc in run["documents"]:
        for start, end, entries in doc["groups"]:
            if not (isinstance(start, int) and isinstance(end, int) and start < end and entries):
                raise ValueError(f"{path}: malformed group in document {doc['pmid']}")
    return run


def rank(entry: Entry) -> float:
    """QuickUMLS's entry order key: similarity plus the preferred flag, descending.

    Mantis Extractor uses it with rank_by_similarity off (--compat, and every M7 run). With it
    on, entries sort by similarity, then the preferred flag; two entries then have the same rank
    exactly when both keys are equal, so tied() still counts true ties.
    """
    return float(entry[1]) + int(entry[2])


def predictions(groups: list[Group]) -> list[tuple[int, int, str]]:
    """The prediction rule (M7 question 2): each group's top entry only."""
    return [(start, end, entries[0][0]) for start, end, entries in groups]


def tied(groups: list[Group]) -> int:
    """Groups whose second entry ranks the same as the top one, so the top is a tie-break."""
    return sum(1 for _, _, e in groups if len(e) > 1 and rank(e[1]) == rank(e[0]))


def speed(run: dict[str, Any]) -> dict[str, float]:
    """Match time and wall time of the timed pass, documents per second, median and p99.

    Match time sums the timed match calls only. Wall time also covers this script's own work
    between calls (converting groups, checking offsets), so documents per second uses match time.
    """
    times = sorted(d["seconds"] for d in run["documents"])
    n = len(times)
    wall = run["meta"]["wall_seconds"]
    total = math.fsum(times)
    p99 = times[min(n - 1, max(0, -(-99 * n // 100) - 1))] if n else 0.0
    return {
        "documents": n,
        "match_seconds": total,
        "wall_seconds": wall,
        "documents_per_second": n / total if total else 0.0,
        "median_ms": statistics.median(times) * 1000 if n else 0.0,
        "p99_ms": p99 * 1000,
    }


# ---- Running the engines (mantis-compare environment) -------------------------------------------


def texts() -> tuple[list[str], list[str]]:
    sys.path.insert(0, str(ROOT / "tools/medmentions"))
    from pubtator import read  # noqa: PLC0415

    docs = read(MEDMENTIONS)
    return [d.pmid for d in docs], [d.text for d in docs]


def token_digest(doc: Any) -> str:
    """The token fields either engine reads, to check every run saw the same tokens."""
    fields = [
        (
            t.idx,
            len(t),
            t.pos_,
            t.lemma_,
            t.is_punct,
            t.like_num,
            t.is_space,
            t.is_stop,
            t.is_bracket,
        )
        for t in doc
    ]
    return hashlib.sha256(json.dumps(fields).encode("utf-8")).hexdigest()


def load_nlp() -> Any:
    import spacy  # noqa: PLC0415

    return spacy.load("en_core_web_sm", exclude=["ner"])


def parse(work: Path) -> None:
    """Parse every document once with en_core_web_sm and save the Docs and their digests."""
    from spacy.tokens import DocBin  # noqa: PLC0415

    nlp = load_nlp()
    pmids, docs_text = texts()
    started = time.perf_counter()
    docs = list(nlp.pipe(docs_text, batch_size=64))
    print(f"parsed {len(docs)} documents in {time.perf_counter() - started:.0f} s", file=sys.stderr)
    DocBin(docs=docs, store_user_data=False).to_disk(work / "docs.spacy")
    digests = [token_digest(d) for d in docs]
    reloaded = list(DocBin().from_disk(work / "docs.spacy").get_docs(nlp.vocab))
    if [token_digest(d) for d in reloaded] != digests:
        raise SystemExit("saved Docs differ from the parsed ones")
    meta = {"pmids": pmids, "digests": digests, "spacy": versions()["spacy"]}
    (work / "docs.json").write_text(json.dumps(meta), encoding="utf-8")


def load_docs(work: Path, count: int) -> list[Any]:
    from spacy.tokens import DocBin  # noqa: PLC0415

    nlp = load_nlp()
    docs = list(DocBin().from_disk(work / "docs.spacy").get_docs(nlp.vocab))[:count]
    saved = json.loads((work / "docs.json").read_text(encoding="utf-8"))["digests"]
    if [token_digest(d) for d in docs] != saved[:count]:
        raise SystemExit("the saved Docs no longer give the same tokens; run parse again")
    return docs


def quickumls_stopwords() -> list[str]:
    import nltk  # noqa: PLC0415
    from quickumls import constants  # noqa: PLC0415

    words = set(nltk.corpus.stopwords.words("english")) | set(constants.DOMAIN_SPECIFIC_STOPWORDS)
    return sorted(words)


Matcher = Callable[[Any], tuple[Any, Callable[[], list[Group]]]]


def quickumls_engine(index: str, threshold: float, semtypes: list[str] | None) -> Matcher:
    from quickumls import QuickUMLS  # noqa: PLC0415

    matcher = QuickUMLS(
        index,
        threshold=threshold,
        accepted_semtypes=set(semtypes) if semtypes is not None else None,
        spacy_component=True,
        **OPTIONS,
    )
    if sorted(matcher._stopwords) != quickumls_stopwords():
        raise SystemExit("QuickUMLS's stopwords differ from the list given to Mantis Extractor")

    def match(doc: Any) -> tuple[Any, Callable[[], list[Group]]]:
        found = matcher._match(doc, best_match=True, ignore_syntax=False)

        def groups() -> list[Group]:
            return [
                [
                    g[0]["start"],
                    g[0]["end"],
                    [[e["cui"], e["similarity"], int(e["preferred"])] for e in g],
                ]
                for g in found
            ]

        return found, groups

    return match


def mantis_engine(
    index: str, threshold: float, semtypes: list[str] | None, compat: bool
) -> Matcher:
    from mantis_extractor import Extractor, Source, Vocabulary  # noqa: PLC0415
    from mantis_extractor import spacy_component as sc  # noqa: PLC0415

    extractor = Extractor(
        [
            Source(
                Vocabulary.open(index),
                "umls",
                threshold=threshold,
                accepted_semtypes=semtypes,
                rank_by_similarity=not compat,
                **OPTIONS,
            )
        ],
        stopwords=quickumls_stopwords(),
        stop_at_invalid_middle=not compat,
    )
    columns, pos, negations = sc._COLUMNS, sc._POS_IDS, sc._NEGATIONS

    def match(doc: Any) -> tuple[Any, Callable[[], list[Group]]]:
        found = extractor._match_token_array(
            doc.text,
            doc.to_array(columns),
            pos,
            negations,
            use_is_stop=False,
            best_match=True,
            ignore_syntax=False,
        )

        def groups() -> list[Group]:
            out = []
            for first, end, entries in found:
                span = doc[first:end]
                out.append(
                    [
                        span.start_char,
                        span.end_char,
                        [[m.concept_id, m.similarity, int(m.preferred)] for m in entries],
                    ]
                )
            return out

        return found, groups

    return match


def builtin_groups(text: str, found: Any, check: dict[str, int]) -> list[Group]:
    """Matcher.match groups as saved, checking that each entry's offsets give its text."""
    out = []
    for entries in found:
        first = entries[0]
        for m in entries:
            check["checked"] += 1
            check["mismatched"] += int(text[m.start : m.end] != m.text)
            check["after_non_ascii"] += int(not text[: m.start].isascii())
        out.append(
            [
                first.start,
                first.end,
                [[m.concept_id, m.similarity, int(m.preferred)] for m in entries],
            ]
        )
    return out


def builtin_engine(index: str, threshold: float, semtypes: list[str] | None) -> Matcher:
    from mantis_extractor import Matcher as MantisMatcher  # noqa: PLC0415

    matcher = MantisMatcher.open(index)

    def match(text: Any) -> tuple[Any, Callable[[], list[Group]]]:
        found = matcher.match(text, threshold=threshold, accepted_semtypes=semtypes)
        return found, lambda: builtin_groups(text, found, OFFSETS)

    return match


OFFSETS = {"checked": 0, "mismatched": 0, "after_non_ascii": 0}


def check_token_offsets(doc: Any, groups: list[Group]) -> None:
    """spaCy offsets: every group must start and end on token boundaries of the Doc's text."""
    starts = {t.idx for t in doc}
    ends = {t.idx + len(t) for t in doc}
    for start, end, entries in groups:
        OFFSETS["checked"] += len(entries)
        OFFSETS["mismatched"] += len(entries) * int(start not in starts or end not in ends)
        OFFSETS["after_non_ascii"] += len(entries) * int(not doc.text[:start].isascii())


def versions() -> dict[str, str]:
    from importlib import metadata  # noqa: PLC0415

    found = {"python": platform.python_version()}
    for name in (
        "spacy",
        "en_core_web_sm",
        "medspacy_quickumls",
        "pysimstring",
        "mantis_extractor",
    ):
        try:
            found[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            found[name] = "not installed"
    return found


def pin(mask: int) -> None:
    """Run this process on the CPUs in mask only (timing on hybrid cores, as M8b did)."""
    if sys.platform == "win32":
        import ctypes  # noqa: PLC0415
        from ctypes import wintypes  # noqa: PLC0415

        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
        kernel.SetProcessAffinityMask.restype = wintypes.BOOL
        if not kernel.SetProcessAffinityMask(kernel.GetCurrentProcess(), mask):
            raise SystemExit("could not set the CPU affinity")
    else:
        os.sched_setaffinity(0, {i for i in range(mask.bit_length()) if mask >> i & 1})


def one(args: argparse.Namespace) -> None:
    if args.affinity:
        pin(args.affinity)
    semtypes = None
    if args.filter == "st21pv":
        semtypes = json.loads((HERE / "data/st21pv-semtypes.json").read_text(encoding="utf-8"))
    pmids, all_text = texts()
    count = min(args.count or len(pmids), len(pmids))
    if args.engine == "mantis-builtin":
        inputs: list[Any] = all_text[:count]
        match = builtin_engine(args.index, args.threshold, semtypes)
        digest = None
    else:
        inputs = load_docs(args.work, count)
        if args.engine == "quickumls":
            match = quickumls_engine(args.index, args.threshold, semtypes)
        else:
            match = mantis_engine(args.index, args.threshold, semtypes, args.compat)
        digest = hashlib.sha256("".join(token_digest(d) for d in inputs).encode()).hexdigest()
    for item in inputs[:WARMUP]:
        match(item)
    documents = []
    started = last = time.perf_counter()
    complete = True
    for i, item in enumerate(inputs):
        t0 = time.perf_counter()
        _, groups_of = match(item)
        seconds = time.perf_counter() - t0
        groups = groups_of()
        if args.engine != "mantis-builtin":
            check_token_offsets(item, groups)
        documents.append({"pmid": pmids[i], "seconds": seconds, "groups": groups})
        now = time.perf_counter()
        if now - last >= PROGRESS_SECONDS:
            last = now
            rate = (i + 1) / (now - started)
            print(
                f"  {args.name}: {i + 1}/{count} documents, {now - started:.0f} s, "
                f"about {(count - i - 1) / rate:.0f} s left",
                file=sys.stderr,
                flush=True,
            )
        if args.budget and now - started >= args.budget and i + 1 < count:
            complete = False
            break
    wall = time.perf_counter() - started
    meta = {
        "name": args.name,
        "engine": args.engine,
        "compat": args.compat,
        "label": args.label,
        "index": str(args.index),
        "filter": args.filter,
        "semtypes": len(semtypes) if semtypes is not None else None,
        "threshold": args.threshold,
        "options": OPTIONS,
        "stopwords": "quickumls" if args.engine != "mantis-builtin" else "default",
        "stop_at_invalid_middle": None if args.engine == "quickumls" else not args.compat,
        "rank_by_similarity": None if args.engine == "quickumls" else not args.compat,
        "count": count,
        "complete": complete,
        "warmup": WARMUP,
        "wall_seconds": wall,
        "token_digest": digest,
        "offsets": dict(OFFSETS),
        "affinity": args.affinity,
        "versions": versions(),
        "machine": platform.processor(),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    partial = args.out.with_suffix(".partial")
    with gzip.open(partial, "wt", encoding="utf-8") as out:
        json.dump({"meta": meta, "documents": documents}, out)
    partial.replace(args.out)
    state = "complete" if complete else "INCOMPLETE (budget)"
    print(f"{args.name}: {len(documents)} documents in {wall:.0f} s, {state}", file=sys.stderr)


def queue(args: argparse.Namespace) -> None:
    """Run each threshold in its own process, skipping complete runs already saved."""
    folder = args.work / ("probe" if args.count else "runs")
    log = args.work / "logs/queue.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    step_started = time.perf_counter()
    for threshold in [float(t) for t in args.thresholds.split(",")]:
        name = run_name(args.engine, args.compat, args.label, args.filter, threshold)
        out = folder / f"{name}.json.gz"
        if out.exists() and load_run(out)["meta"]["complete"]:
            print(f"{name}: already saved", file=sys.stderr)
            continue
        if args.step_limit and time.perf_counter() - step_started >= args.step_limit:
            print(f"{name}: not started, step limit reached", file=sys.stderr)
            continue
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} start {name}"
        print(line, file=sys.stderr, flush=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        command = [
            sys.executable, str(Path(__file__).resolve()), "one",
            "--engine", args.engine, "--index", str(args.index), "--label", args.label,
            "--filter", args.filter, "--work", str(args.work), "--threshold", str(threshold),
            "--name", name, "--out", str(out), "--count", str(args.count or 0),
            "--budget", str(args.budget), "--affinity", str(args.affinity or 0),
            *(["--compat"] if args.compat else []),
        ]  # fmt: skip
        result = subprocess.run(command, check=False)
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} end {name} exit {result.returncode}"
        with log.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        if result.returncode:
            raise SystemExit(f"{name} failed with exit code {result.returncode}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("parse", "run", "one"))
    parser.add_argument("--work", type=Path, default=ROOT / "target/m7")
    parser.add_argument("--engine", choices=ENGINES)
    parser.add_argument(
        "--compat", action="store_true", help="mantis: QuickUMLS's span and entry order rules"
    )
    parser.add_argument("--index")
    parser.add_argument("--label", default="all", help="names the index in run names")
    parser.add_argument("--filter", choices=("st21pv", "none"), default="st21pv")
    parser.add_argument("--thresholds", default="0.7,0.8,0.9,1.0")
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--count", type=int, default=0)
    parser.add_argument("--budget", type=float, default=0)
    parser.add_argument("--step-limit", type=float, default=4 * 3600)
    parser.add_argument("--affinity", type=lambda s: int(s, 0), default=0)
    parser.add_argument("--name")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if os.environ.get("PYTHONHASHSEED") != "0":
        raise SystemExit("set PYTHONHASHSEED=0 before starting Python, as M3 does")
    os.environ.setdefault("NLTK_DATA", str(Path(sys.prefix) / "nltk_data"))
    args.work.mkdir(parents=True, exist_ok=True)
    if args.command == "parse":
        parse(args.work)
        return
    if not args.engine or not args.index:
        parser.error("run needs --engine and --index")
    if args.compat and args.engine != "mantis":
        parser.error("--compat applies to --engine mantis only")
    if args.command == "run":
        queue(args)
    else:
        one(args)


if __name__ == "__main__":
    main()
