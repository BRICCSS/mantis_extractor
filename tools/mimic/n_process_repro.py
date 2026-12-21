"""Reproduce the `nlp.pipe(n_process > 1)` failure with medspaCy (task X1a).

Synthetic text only: no MIMIC, no UMLS, no Mantis Extractor. Run it in an environment with
spaCy and medspaCy (for example `mantis-compare-p6`):

    python tools/mimic/n_process_repro.py --all            # every case, each in its own process
    python tools/mimic/n_process_repro.py --case lambda    # one case
    python tools/mimic/n_process_repro.py --case medspacy-full --patch

Each case prints one line starting with RESULT. `--all` runs each case in a child process with
a time limit, so a hang shows up as TIMEOUT instead of blocking the run.
"""

# Imports are inside functions on purpose: when medspaCy is imported is part of what is tested.
# ruff: noqa: PLC0415

from __future__ import annotations

import argparse
import multiprocessing as mp
import pickle
import subprocess
import sys
import time
from typing import Any

TEXT = (
    "History of Present Illness: Patient denies chest pain and shortness of breath. "
    "Past Medical History: diabetes. Family History: mother had breast cancer."
)
TRIMMED = ["medspacy_pyrush", "medspacy_target_matcher", "medspacy_context"]
FULL = [*TRIMMED, "medspacy_sectionizer"]
CASES = [
    "blank",
    "lambda",
    "named",
    "import-medspacy",
    "medspacy-trimmed",
    "medspacy-full",
    "hang",
]
DOCS = 40
HANG_DOCS = 2000
HANG_CHARS = 20_000
CASE_SECONDS = 90


def named_getter(token: Any) -> str:
    """A module-level getter: picklable by reference."""
    return str(token.text).lower()


# The replacement getters are plain module-level functions, so a spawned child finds them
# by name when it unpickles the extension state. Created at run time they would not exist
# in the child.


def span_section(span: Any) -> Any:
    """`Span._.section`: the first token's value, as medspaCy's lambda."""
    return span[0]._.section


def span_section_span(span: Any) -> Any:
    """`Span._.section_span`: the first token's value, as medspaCy's lambda."""
    return span[0]._.section_span


def span_section_category(span: Any) -> Any:
    """`Span._.section_category`: the first token's value, as medspaCy's lambda."""
    return span[0]._.section_category


def span_section_title(span: Any) -> Any:
    """`Span._.section_title`: the first token's value, as medspaCy's lambda."""
    return span[0]._.section_title


def span_section_body(span: Any) -> Any:
    """`Span._.section_body`: the first token's value, as medspaCy's lambda."""
    return span[0]._.section_body


def span_section_parent(span: Any) -> Any:
    """`Span._.section_parent`: the first token's value, as medspaCy's lambda."""
    return span[0]._.section_parent


def span_section_rule(span: Any) -> Any:
    """`Span._.section_rule`: the first token's value, as medspaCy's lambda."""
    return span[0]._.section_rule


def doc_ent_data(doc: Any) -> Any:
    """`Doc._.ent_data`, as medspaCy's lambda."""
    from medspacy._extensions import get_data  # type: ignore[import-not-found]

    return get_data(doc, "ents")


def doc_section_data(doc: Any) -> Any:
    """`Doc._.section_data`, as medspaCy's lambda."""
    from medspacy._extensions import get_data  # type: ignore[import-not-found]

    return get_data(doc, "section")


def doc_doc_data(doc: Any) -> Any:
    """`Doc._.doc_data`, as medspaCy's lambda."""
    from medspacy._extensions import get_data  # type: ignore[import-not-found]

    return get_data(doc, "doc")


def doc_context_data(doc: Any) -> Any:
    """`Doc._.context_data`, as medspaCy's lambda."""
    from medspacy._extensions import get_data  # type: ignore[import-not-found]

    return get_data(doc, "context")


def patch_medspacy() -> None:
    """Re-register medspaCy's 11 lambda getters as module-level functions (a workaround)."""
    import medspacy  # type: ignore[import-not-found]  # noqa: F401  (registers the originals)
    from spacy.tokens import Doc, Span

    for name in [
        "section",
        "section_span",
        "section_category",
        "section_title",
        "section_body",
        "section_parent",
        "section_rule",
    ]:
        Span.set_extension(name, getter=globals()[f"span_{name}"], force=True)
    for attr in ["ent_data", "section_data", "doc_data", "context_data"]:
        Doc.set_extension(attr, getter=globals()[f"doc_{attr}"], force=True)


def build(case: str) -> Any:
    """Build the pipeline for one case, registering extensions as the case says."""
    import spacy
    from spacy.tokens import Token

    if case in ("lambda", "hang"):
        Token.set_extension("x_lambda", getter=lambda t: t.text)
    if case == "named":
        Token.set_extension("x_named", getter=named_getter)
    if case in ("blank", "lambda", "named", "hang"):
        return spacy.blank("en")
    import medspacy

    try:
        from loguru import logger  # PyRuSH logs every token at DEBUG

        logger.remove()
    except ImportError:
        pass
    if case == "import-medspacy":
        return spacy.blank("en")
    enable = TRIMMED if case == "medspacy-trimmed" else FULL
    return medspacy.load(medspacy_enable=enable)


def summary(doc: Any) -> tuple[Any, ...]:
    """What we compare between serial and parallel runs: tokens, sentences, sections."""
    sents = [(s.start, s.end) for s in doc.sents] if doc.has_annotation("SENT_START") else []
    sections: list[Any] = []
    if doc.has_extension("section_spans") and doc._.sections:
        sections = [(s.start, s.end) for s in doc._.section_spans]
    return (len(doc), sents, sections)


def run_case(case: str, patch: bool) -> None:
    """Run one case in this process and print its RESULT line."""
    if patch:
        patch_medspacy()
    nlp = build(case)
    from spacy.tokens.underscore import Underscore

    try:
        pickle.dumps(Underscore.get_state())
        state = "extension state pickles"
    except Exception as exc:
        state = f"extension state does not pickle ({type(exc).__name__})"
    print(f"case={case} patch={patch} start={mp.get_start_method()} pipes={nlp.pipe_names}")
    print(state, flush=True)
    texts = (
        [("word " * (HANG_CHARS // 5))[:HANG_CHARS]] * HANG_DOCS
        if case == "hang"
        else [TEXT] * DOCS
    )
    serial = [summary(d) for d in nlp.pipe(texts[:DOCS])]
    start = time.perf_counter()
    try:
        parallel = [summary(d) for d in nlp.pipe(texts, n_process=2, batch_size=4)]
    except Exception as exc:
        print(f"RESULT raised in parent after {time.perf_counter() - start:.1f} s: ", end="")
        print(f"{type(exc).__name__}: {str(exc)[:150]}", flush=True)
        return
    same = parallel[:DOCS] == serial
    print(f"RESULT ok, same as serial: {same}, {time.perf_counter() - start:.1f} s", flush=True)


def run_all(patch: bool) -> None:
    """Run every case in a child process with a time limit."""
    for case in CASES:
        cmd = [sys.executable, __file__, "--case", case, *(["--patch"] if patch else [])]
        start = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=CASE_SECONDS, check=False
            )
            lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT")]
            result = lines[0] if lines else f"no RESULT line, exit {proc.returncode}"
            ending = f"exit {proc.returncode}"
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            lines = [ln for ln in out.splitlines() if ln.startswith("RESULT")]
            result = lines[0] if lines else "no RESULT line"
            ending = f"TIMEOUT: process still running after {CASE_SECONDS} s"
        elapsed = time.perf_counter() - start
        print(f"{case:18} patch={patch!s:5} {result} [{ending}, {elapsed:.0f} s]", flush=True)


def main() -> None:
    """Parse arguments and run."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--all", action="store_true", help="run every case")
    parser.add_argument("--patch", action="store_true", help="replace medspaCy's lambdas first")
    args = parser.parse_args()
    if args.all:
        run_all(args.patch)
    elif args.case:
        run_case(args.case, args.patch)
    else:
        parser.error("give --case or --all")


if __name__ == "__main__":
    main()
