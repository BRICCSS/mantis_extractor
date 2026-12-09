"""The ``"speed_metal_oxide"`` spaCy component: an Extractor over a spaCy ``Doc``'s tokens.

spaCy imports this module whenever it creates a pipeline, through the ``spacy_factories``
entry point, so importing it does no work beyond registering the factory. Extension
attributes are registered when a component is created, never at import.

Results go to ``doc.spans[span_group_name]`` (``result_type="group"``, the default) or to
``doc.ents`` (``result_type="ents"``). Every span's label is the bare concept ID, its
``span.id_`` is the source name, and the read-only attributes ``span._.similarity``,
``concept_id``, ``source``, ``qualified_id``, ``categories``, ``semtypes``, ``term`` and
``preferred`` read that span's own match. See docs/notes/M6-design-proposal.md.
"""

import json
import warnings
import weakref
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from functools import partial
from itertools import islice
from pathlib import Path
from typing import Any, Literal, cast

from spacy.language import Language
from spacy.strings import StringStore
from spacy.symbols import ADP, CONJ, DET  # pyright: ignore[reportAttributeAccessIssue, reportUnknownVariableType]
from spacy.tokens import Doc, Span, SpanGroup
from spacy.util import registry

from speed_metal_oxide._core import (
    _TOKEN_COLUMNS,  # pyright: ignore[reportPrivateUsage]
    ConceptMatch,
    Extractor,
    Source,
    Vocabulary,
    _negation_words,  # pyright: ignore[reportPrivateUsage]
)

__all__ = ["SpeedMetalOxideComponent", "make_component"]

FACTORY = "speed_metal_oxide"

# The token array's columns, in the order the bindings read them (_core.pyi).
_COLUMNS: list[int | str] = [
    "IDX",
    "LENGTH",
    "IS_PUNCT",
    "IS_SPACE",
    "IS_BRACKET",
    "LIKE_NUM",
    "IS_STOP",
    "POS",
    "LEMMA",
]
if len(_COLUMNS) != _TOKEN_COLUMNS:  # pragma: no cover - a build mismatch
    raise ImportError("speed_metal_oxide._core expects a different token array layout")

_POS_IDS: tuple[int, int, int] = (int(ADP), int(DET), int(CONJ))  # pyright: ignore[reportUnknownArgumentType]
_NEGATIONS: list[tuple[int, str]] = [(StringStore()[word], word) for word in _negation_words()]

ResultType = Literal["group", "ents"]
CrossSource = Literal["score", "length", "source_order"]

_SOURCE_KEYS = frozenset(
    {
        "threshold",
        "similarity_name",
        "window",
        "min_match_length",
        "overlapping_criteria",
        "accepted_categories",
        "accepted_semtypes",
        "keep_uppercase",
    }
)
_INDEX_KEYS = frozenset({"index", "validate"})
_RRF_KEYS = frozenset({"mrconso", "mrsty", "language", "lowercase", "normalize_unicode"})
_STATE_FILE = "component.json"
# Docs per Rust call in pipe(). A call returns every match of its Docs as Python objects before
# any is written, so this bounds memory; spaCy's own batches default to 1,000 Docs.
_DOCS_PER_CALL = 32

# ---------------------------------------------------------------------------------------------
# Match data on the Doc.
#
# spaCy stores a plain extension value under the attribute name and the span's character
# offsets only, so spans with the same offsets would share values (proposal Q21). Each match is
# stored instead under its own key, in the 4-tuple form spaCy uses for extension values
# ("._.", name, start_char, end_char). DocBin and Doc.to_bytes save it, and Doc.from_docs and
# Span.as_doc(copy_user_data=True) move it with the text. The name holds the source and label;
# source names never contain "|".

_KEY_PREFIX = "speed_metal_oxide|"
# similarity, term, preferred, categories
_Stored = tuple[float, str, bool, tuple[str, ...]]


def _key(source: str, label: str, start_char: int, end_char: int) -> tuple[str, str, int, int]:
    return ("._.", f"{_KEY_PREFIX}{source}|{label}", start_char, end_char)


def _user_data(doc: Doc) -> dict[object, object]:
    # Typed as str keys in spaCy's stubs; spaCy itself keys extension values by tuples.
    return cast(dict[object, object], doc.user_data)


def _stored(span: Span) -> _Stored | None:
    key = _key(span.id_, span.label_, span.start_char, span.end_char)
    value = _user_data(span.doc).get(key)
    return cast(_Stored, value) if value is not None else None


def _similarity(span: Span) -> float:
    stored = _stored(span)
    # -1.0 for spans this component didn't make, as medspaCy's default.
    return float(stored[0]) if stored is not None else -1.0


def _concept_id(span: Span) -> str | None:
    return span.label_ if _stored(span) is not None else None


def _source(span: Span) -> str | None:
    return span.id_ if _stored(span) is not None else None


def _qualified_id(span: Span) -> str | None:
    return f"{span.id_}:{span.label_}" if _stored(span) is not None else None


def _categories(span: Span) -> tuple[str, ...] | None:
    stored = _stored(span)
    return tuple(stored[3]) if stored is not None else None


def _term(span: Span) -> str | None:
    stored = _stored(span)
    return stored[1] if stored is not None else None


def _preferred(span: Span) -> bool | None:
    stored = _stored(span)
    return bool(stored[2]) if stored is not None else None


def _read_only(name: str, _span: Span, _value: object) -> None:
    raise AttributeError(
        f"span._.{name} is read-only: the speed_metal_oxide component sets it from its matches"
    )


# Module-level functions, so the registrations pickle into n_process workers.
_GETTERS: dict[str, Callable[[Span], object]] = {
    "similarity": _similarity,
    "concept_id": _concept_id,
    "source": _source,
    "qualified_id": _qualified_id,
    "categories": _categories,
    "semtypes": _categories,
    "term": _term,
    "preferred": _preferred,
}


def _register_extensions() -> None:
    """Register the span attributes, replacing any earlier definition of the same names.

    force=True replaces medspaCy's similarity and semtypes, so medspaCy's QuickUMLS component
    can't run in the same process (proposal Q21).
    """
    for name, getter in _GETTERS.items():
        current = cast(tuple[object, object, object, object] | None, Span.get_extension(name))
        if current is not None and current[2] is getter:
            continue
        Span.set_extension(name, getter=getter, setter=partial(_read_only, name), force=True)


# ---------------------------------------------------------------------------------------------
# Building the Extractor from the config.


class _Settings:
    """The component's settings, checked, plus what's needed to rebuild it in a worker."""

    def __init__(  # noqa: PLR0913 - one keyword per component setting
        self,
        *,
        sources: Mapping[str, Mapping[str, Any]] | None,
        source_order: Sequence[str] | None,
        has_extractor: bool,
        result_type: str,
        span_group_name: str,
        cross_source: str | None,
        best_match: bool,
        ignore_syntax: bool,
        use_spacy_stopwords: bool,
        stopwords: Sequence[str],
        stop_at_invalid_middle: bool,
        overwrite_ents: bool,
    ) -> None:
        if (sources is None) == (not has_extractor):
            raise ValueError(
                f"{FACTORY}: give exactly one of the settings 'sources' and 'extractor'"
            )
        if result_type not in ("group", "ents"):
            raise ValueError(f'{FACTORY}: \'result_type\' must be "group" or "ents"')
        if cross_source not in (None, "score", "length", "source_order"):
            raise ValueError(
                f'{FACTORY}: \'cross_source\' must be null, "score", "length" or "source_order"'
            )
        if not span_group_name:
            raise ValueError(f"{FACTORY}: 'span_group_name' must be a nonempty string")
        if has_extractor:
            # The extractor brings its own versions of these.
            preset: tuple[tuple[str, object, object], ...] = (
                ("cross_source", cross_source, None),
                ("stopwords", list(stopwords), []),
                ("stop_at_invalid_middle", stop_at_invalid_middle, True),
                ("source_order", source_order, None),
            )
            for key, value, default in preset:
                if value != default:
                    raise ValueError(
                        f"{FACTORY}: '{key}' can't be set with 'extractor'; give it to the "
                        "Extractor instead"
                    )
        self.sources = (
            _order_sources(_check_sources(sources), source_order) if sources is not None else None
        )
        self.result_type: ResultType = result_type
        self.span_group_name = span_group_name
        self.cross_source: CrossSource | None = cross_source
        self.best_match = bool(best_match)
        self.ignore_syntax = bool(ignore_syntax)
        self.use_spacy_stopwords = bool(use_spacy_stopwords)
        self.stopwords = list(stopwords)
        self.stop_at_invalid_middle = bool(stop_at_invalid_middle)
        self.overwrite_ents = bool(overwrite_ents)

    def effective_cross_source(self) -> CrossSource | None:
        # null means the mode's default: source order in ents mode, none in group mode (Q8).
        if self.cross_source is None and self.result_type == "ents":
            return "source_order"
        return self.cross_source


def _check_sources(sources: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    checked: dict[str, dict[str, Any]] = {}
    for name, table in sources.items():
        where = f"{FACTORY}: source '{name}'"
        keys = set(table)
        unknown = sorted(keys - _SOURCE_KEYS - _INDEX_KEYS - _RRF_KEYS)
        if unknown:
            raise ValueError(f"{where}: unknown setting '{unknown[0]}'")
        if "index" in keys:
            mixed = sorted(keys & _RRF_KEYS)
            if mixed:
                raise ValueError(f"{where}: '{mixed[0]}' can't be combined with 'index'")
        elif "mrconso" in keys or "mrsty" in keys:
            for required in ("mrconso", "mrsty"):
                if required not in keys:
                    raise ValueError(f"{where}: 'mrconso' and 'mrsty' go together")
            if "validate" in keys:
                raise ValueError(f"{where}: 'validate' applies only to 'index'")
        else:
            raise ValueError(f"{where}: give 'index', or 'mrconso' and 'mrsty'")
        checked[name] = dict(table)
    return checked


def _order_sources(
    sources: dict[str, dict[str, Any]], order: Sequence[str] | None
) -> dict[str, dict[str, Any]]:
    # spaCy 3.7's config files (thinc 8.2) sort sections by name when written and read, so a
    # declared order doesn't survive a file; source_order states it explicitly.
    if order is None:
        return sources
    if sorted(order) != sorted(sources):
        raise ValueError(f"{FACTORY}: 'source_order' must list each source name exactly once")
    return {name: sources[name] for name in order}


class _Loaded:
    """Vocabularies opened for the config's sources; the same file opens once."""

    def __init__(self, sources: Mapping[str, Mapping[str, Any]]) -> None:
        self.by_source: dict[str, Vocabulary] = {}
        self.index_path: dict[str, str] = {}
        shared: dict[tuple[object, ...], Vocabulary] = {}
        # Open with validation if any source sharing the file asks for it.
        validate: dict[str, bool] = {}
        for table in sources.values():
            if "index" in table:
                path = _resolved(table["index"])
                validate[path] = validate.get(path, False) or bool(table.get("validate", False))
        for name, table in sources.items():
            if "index" in table:
                path = _resolved(table["index"])
                key: tuple[object, ...] = ("index", path)
                if key not in shared:
                    shared[key] = Vocabulary.open(table["index"], validate=validate[path])
                self.index_path[name] = str(table["index"])
            else:
                options = (
                    str(table.get("language", "ENG")),
                    bool(table.get("lowercase", False)),
                    bool(table.get("normalize_unicode", False)),
                )
                key = ("rrf", _resolved(table["mrconso"]), _resolved(table["mrsty"]), *options)
                if key not in shared:
                    shared[key] = Vocabulary.from_rrf(
                        table["mrconso"],
                        table["mrsty"],
                        language=options[0],
                        lowercase=options[1],
                        normalize_unicode=options[2],
                    )
            self.by_source[name] = shared[key]

    def distinct(self) -> list[tuple[Vocabulary, list[str]]]:
        """Each vocabulary once, with the sources using it, in declaration order."""
        groups: list[tuple[Vocabulary, list[str]]] = []
        for name, vocabulary in self.by_source.items():
            for known, names in groups:
                if known is vocabulary:
                    names.append(name)
                    break
            else:
                groups.append((vocabulary, [name]))
        return groups


def _resolved(path: object) -> str:
    # Relative paths resolve against the current working directory.
    return str(Path(str(path)).resolve())


def _build_extractor(settings: _Settings, loaded: _Loaded) -> Extractor:
    assert settings.sources is not None
    sources = [
        Source(
            loaded.by_source[name],
            name,
            **{key: value for key, value in table.items() if key in _SOURCE_KEYS},
        )
        for name, table in settings.sources.items()
    ]
    return Extractor(
        sources,
        stopwords=settings.stopwords,
        cross_source=settings.effective_cross_source(),
        stop_at_invalid_middle=settings.stop_at_invalid_middle,
    )


# ---------------------------------------------------------------------------------------------
# The component.

_Group = tuple[int, int, list[ConceptMatch]]


class SpeedMetalOxideComponent:
    """Runs one Extractor over each Doc's tokens and writes the matches to the Doc.

    Create it with ``nlp.add_pipe("speed_metal_oxide", config=...)``.
    """

    def __init__(
        self,
        nlp: Language | None,
        name: str,
        settings: _Settings,
        extractor: Extractor | None = None,
    ) -> None:
        self.name = name
        self._settings = settings
        self._nlp = weakref.ref(nlp) if nlp is not None else None
        self._loaded: _Loaded | None = None
        if extractor is None:
            assert settings.sources is not None
            self._loaded = _Loaded(settings.sources)
            extractor = _build_extractor(settings, self._loaded)
        self._extractor = extractor
        _register_extensions()

    @property
    def extractor(self) -> Extractor:
        """The Extractor this component runs."""
        return self._extractor

    @property
    def source_names(self) -> tuple[str, ...]:
        """Source names in declaration order."""
        return self._extractor.source_names

    def __call__(self, doc: Doc) -> Doc:
        """Match one Doc and write its results, with the GIL released once."""
        groups = self._extractor._match_token_array(  # pyright: ignore[reportPrivateUsage]
            doc.text,
            doc.to_array(_COLUMNS),
            _POS_IDS,
            _NEGATIONS,
            use_is_stop=self._settings.use_spacy_stopwords,
            best_match=self._settings.best_match,
            ignore_syntax=self._settings.ignore_syntax,
        )
        self._write(doc, groups)
        return doc

    def pipe(self, stream: Iterable[Doc], batch_size: int = 128) -> Iterator[Doc]:
        """Match Docs in batches of at most 32, with the GIL released once per batch."""
        docs_in = iter(stream)
        while docs := list(islice(docs_in, max(1, min(batch_size, _DOCS_PER_CALL)))):
            results = self._extractor._match_token_arrays(  # pyright: ignore[reportPrivateUsage]
                [(doc.text, doc.to_array(_COLUMNS)) for doc in docs],
                _POS_IDS,
                _NEGATIONS,
                use_is_stop=self._settings.use_spacy_stopwords,
                best_match=self._settings.best_match,
                ignore_syntax=self._settings.ignore_syntax,
            )
            for doc, groups in zip(docs, results, strict=True):
                self._write(doc, groups)
            # Free this call's matches before the next call makes new ones.
            del results
            yield from docs

    def _write(self, doc: Doc, groups: list[_Group]) -> None:
        if self._settings.result_type == "group":
            self._write_groups(doc, groups)
        else:
            self._write_ents(doc, groups)

    def _span(self, doc: Doc, start: int, end: int, entry: ConceptMatch) -> Span:
        source = entry.source
        assert source is not None
        span = Span(doc, start, end, label=entry.concept_id, span_id=source)
        _user_data(doc)[_key(source, entry.concept_id, span.start_char, span.end_char)] = (
            entry.similarity,
            entry.term,
            entry.preferred,
            entry.categories,
        )
        return span

    def _write_groups(self, doc: Doc, groups: list[_Group]) -> None:
        # One span per concept, in result order; concepts sharing text share offsets.
        by_name: dict[str, list[Span]] = {}
        template = self._settings.span_group_name
        for start, end, entries in groups:
            for entry in entries:
                source = entry.source or ""
                name = template.replace("{source}", source)
                by_name.setdefault(name, []).append(self._span(doc, start, end, entry))
        if "{source}" not in template:
            by_name.setdefault(template, [])
        for name, spans in by_name.items():
            span_groups = cast(dict[str, SpanGroup], doc.spans)
            if name in span_groups:
                span_groups[name].extend(spans)
            else:
                span_groups[name] = SpanGroup(doc, name=name, spans=spans)

    def _write_ents(self, doc: Doc, groups: list[_Group]) -> None:
        # The first entry of each group (reference §6). Spans overlapping one already added
        # are skipped, in output order. Existing entities are kept, unless overwrite_ents
        # removes the ones a new span overlaps.
        existing = list(doc.ents)
        overwrite = self._settings.overwrite_ents
        taken = [False] * len(doc)
        if not overwrite:
            for ent in existing:
                taken[ent.start : ent.end] = [True] * (ent.end - ent.start)
        added: list[Span] = []
        for start, end, entries in groups:
            if not entries or any(taken[start:end]):
                continue
            taken[start:end] = [True] * (end - start)
            added.append(self._span(doc, start, end, entries[0]))
        if not added:
            return
        # With overwrite_ents, taken now marks only new spans.
        kept = (
            [ent for ent in existing if not any(taken[ent.start : ent.end])]
            if overwrite
            else existing
        )
        doc.ents = sorted([*kept, *added], key=lambda span: span.start)

    def reload(self) -> list[str]:
        """Reload each distinct vocabulary once; return the sources whose index changed.

        Only the process that calls it sees new indexes: nlp.pipe(..., n_process=...) workers
        keep the ones they opened.
        """
        if self._loaded is None:
            raise ValueError(
                f"{FACTORY}: reload() needs sources from the config; reload the Vocabulary "
                "objects behind the 'extractor' directly"
            )
        changed: list[str] = []
        for vocabulary, names in self._loaded.distinct():
            if vocabulary.reload():
                changed.extend(names)
        return [name for name in self.source_names if name in changed]

    # -- Serialization: settings live in spaCy's config. The component saves each index's
    # -- identity and the source order, and checks both on load.

    def _identities(self) -> dict[str, dict[str, object]]:
        found: dict[str, dict[str, object]] = {}
        if self._loaded is None:
            return found
        for name, path in self._loaded.index_path.items():
            identity = self._loaded.by_source[name]._identity()  # pyright: ignore[reportPrivateUsage]
            if identity is not None:
                found[name] = {"index": path, "size": identity[0], "checksum": identity[1]}
        return found

    def _check_state(self, saved: Mapping[str, Any]) -> None:
        now = self._identities()
        indexes = cast(Mapping[str, Mapping[str, object]], saved.get("indexes", {}))
        for name, then in indexes.items():
            current = now.get(name)
            if current is None:
                continue
            if (current["size"], current["checksum"]) != (then.get("size"), then.get("checksum")):
                warnings.warn(
                    f"{FACTORY}: source '{name}': the index at {current['index']} is not the "
                    "one this pipeline was saved with",
                    UserWarning,
                    stacklevel=3,
                )
        order = list(cast(Sequence[str], saved.get("source_order", [])))
        current_order = list(self.source_names)
        if sorted(order) == sorted(current_order) and order != current_order:
            warnings.warn(
                f"{FACTORY}: the sources load in the order {current_order}, not the saved "
                f"order {order}. spaCy 3.7 sorts config sections by name; set 'source_order' "
                "to keep an order",
                UserWarning,
                stacklevel=3,
            )

    def to_bytes(self, *, exclude: Iterable[str] = ()) -> bytes:
        """Each index's identity (size and checksum) and the source order. Never index files."""
        state = {"indexes": self._identities(), "source_order": list(self.source_names)}
        return json.dumps(state, sort_keys=True).encode("utf-8")

    def from_bytes(
        self, bytes_data: bytes, *, exclude: Iterable[str] = ()
    ) -> "SpeedMetalOxideComponent":
        """Warn if an index path now holds a different index, or if the source order changed."""
        self._check_state(json.loads(bytes_data.decode("utf-8")))
        return self

    def to_disk(self, path: str | Path, *, exclude: Iterable[str] = ()) -> None:
        """Write to_bytes's data to the component's folder. Never copies index files."""
        folder = Path(path)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / _STATE_FILE).write_bytes(self.to_bytes())

    def from_disk(
        self, path: str | Path, *, exclude: Iterable[str] = ()
    ) -> "SpeedMetalOxideComponent":
        """Warn if an index path now holds a different index, or if the source order changed."""
        file = Path(path) / _STATE_FILE
        if file.exists():
            self.from_bytes(file.read_bytes())
        return self

    # -- Pickling, for nlp.pipe(..., n_process=...): workers reopen indexes from their paths.

    def __reduce__(self) -> tuple[object, ...]:
        extractor_config: dict[str, Any] | None = None
        if self._loaded is None:
            extractor_config = self._extractor_config()
        return (_rebuild, (self.name, self._settings, extractor_config))

    def _extractor_config(self) -> dict[str, Any]:
        nlp = self._nlp() if self._nlp is not None else None
        if nlp is not None:
            for pipe_name, pipe in nlp.pipeline:
                if pipe is self:
                    config = cast(dict[str, Any], nlp.get_pipe_config(pipe_name))
                    extractor = config.get("extractor")
                    if isinstance(extractor, dict):
                        return cast(dict[str, Any], extractor)
        raise TypeError(
            f"{FACTORY}: a component given a ready-made Extractor pickles only inside its "
            "pipeline, through the registry function named in the config"
        )


def _rebuild(
    name: str, settings: _Settings, extractor_config: dict[str, Any] | None
) -> SpeedMetalOxideComponent:
    extractor: Extractor | None = None
    if extractor_config is not None:
        resolve = cast(Callable[[dict[str, Any]], dict[str, Any]], cast(Any, registry).resolve)
        resolved = resolve({"extractor": extractor_config})
        extractor = cast(Extractor, resolved["extractor"])
    return SpeedMetalOxideComponent(None, name, settings, extractor)


# spaCy passes each config key as an argument, so the factory takes one per setting.
def make_component(  # noqa: PLR0913, PLR0917
    nlp: Language,
    name: str,
    sources: dict[str, dict[str, Any]] | None,
    source_order: list[str] | None,
    extractor: Any,
    result_type: str,
    span_group_name: str,
    cross_source: str | None,
    best_match: bool,
    ignore_syntax: bool,
    use_spacy_stopwords: bool,
    stopwords: list[str],
    stop_at_invalid_middle: bool,
    overwrite_ents: bool,
) -> SpeedMetalOxideComponent:
    """The ``"speed_metal_oxide"`` factory. Give ``sources`` or ``extractor``, not both.

    ``sources`` is a table keyed by source name, in source order; ``source_order`` (a list of
    the names) states the order explicitly, which spaCy 3.7's config files need because they
    sort sections by name. Each source gives ``index``
    (and ``validate``), or ``mrconso`` and ``mrsty`` (and ``language``, ``lowercase``,
    ``normalize_unicode``), plus any of Source's keyword arguments. Sources with the same index
    path share one Vocabulary. ``extractor`` is an Extractor from a registered function, such as
    ``{"@misc": "my_project.make_extractor.v1"}``. Relative paths resolve against the current
    working directory.
    """
    if extractor is not None and not isinstance(extractor, Extractor):
        raise ValueError(f"{FACTORY}: 'extractor' must resolve to a speed_metal_oxide.Extractor")
    settings = _Settings(
        sources=sources,
        source_order=source_order,
        has_extractor=extractor is not None,
        result_type=result_type,
        span_group_name=span_group_name,
        cross_source=cross_source,
        best_match=best_match,
        ignore_syntax=ignore_syntax,
        use_spacy_stopwords=use_spacy_stopwords,
        stopwords=stopwords,
        stop_at_invalid_middle=stop_at_invalid_middle,
        overwrite_ents=overwrite_ents,
    )
    return SpeedMetalOxideComponent(nlp, name, settings, extractor)


_DEFAULT_CONFIG: dict[str, object] = {
    "sources": None,
    "source_order": None,
    "extractor": None,
    "result_type": "group",
    "span_group_name": "medspacy_spans",
    "cross_source": None,
    "best_match": True,
    "ignore_syntax": False,
    "use_spacy_stopwords": True,
    "stopwords": [],
    "stop_at_invalid_middle": True,
    "overwrite_ents": False,
}

# Registered with a call: spaCy's decorator is untyped.
cast(Any, Language).factory(FACTORY, default_config=_DEFAULT_CONFIG, func=make_component)
