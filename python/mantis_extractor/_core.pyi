"""Type stubs for the compiled Rust extension (see docs/decisions.md, D10)."""

from collections.abc import Iterable, Sequence
from os import PathLike
from typing import Final, Literal, final

__all__ = [
    "INDEX_FORMAT_VERSION",
    "_DEFAULT_PREFIX_FILTER",
    "_DEFAULT_THRESHOLD",
    "_TOKEN_COLUMNS",
    "ConceptMatch",
    "Extractor",
    "Matcher",
    "Source",
    "Vocabulary",
    "_negation_words",
    "build_index",
    "build_index_from_mapping",
    "validate_index",
    "version",
]

@final
class ConceptMatch:
    """One immutable concept match in an original document."""

    @property
    def start(self) -> int:
        """Inclusive character offset in the original text."""
        ...
    @property
    def end(self) -> int:
        """Exclusive character offset in the original text."""
        ...
    @property
    def text(self) -> str:
        """Span text before normalization."""
        ...
    @property
    def term(self) -> str:
        """Matched vocabulary term after index normalization."""
        ...
    @property
    def concept_id(self) -> str:
        """External identifier of the matched concept."""
        ...
    @property
    def similarity(self) -> float:
        """Reported score. Overlap is a raw intersection count and may exceed one."""
        ...
    @property
    def preferred(self) -> bool:
        """Whether the vocabulary marks this term as preferred for the concept."""
        ...
    @property
    def categories(self) -> tuple[str, ...]:
        """Sorted, distinct categories of the concept."""
        ...
    @property
    def semtypes(self) -> tuple[str, ...]:
        """Alias for categories. For RRF vocabularies these are semantic type identifiers."""
        ...
    @property
    def source(self) -> str | None:
        """Name of the source that matched, for Extractor results. None for Matcher results."""
        ...
    @property
    def qualified_id(self) -> str:
        """ "source:concept_id" for Extractor results; equal to concept_id for Matcher results."""
        ...
    def to_dict(self) -> dict[str, object]:
        """Return a QuickUMLS dictionary with a fresh semtypes set and an integer preferred flag.

        Extractor results add a source key; Matcher results have exactly QuickUMLS's keys.
        """
        ...

@final
class Matcher:
    """A vocabulary matcher that can be shared across threads.

    Built in memory with from_rrf or from_mapping, or opened from an index file with open. An
    opened matcher picks up a rebuilt index when reload is called.
    """

    @staticmethod
    def from_rrf(
        mrconso: str | PathLike[str],
        mrsty: str | PathLike[str],
        *,
        language: str = "ENG",
        lowercase: bool = False,
        normalize_unicode: bool = False,
        prefix_filter: bool = True,
    ) -> Matcher:
        """Load UTF-8 MRCONSO and MRSTY files and build the index with the GIL released.

        prefix_filter=False leaves out the data that speeds up matching at high thresholds. Results
        don't change.
        """
        ...
    @staticmethod
    def from_mapping(
        mapping: str | PathLike[str],
        *,
        lowercase: bool = False,
        normalize_unicode: bool = False,
        prefix_filter: bool = True,
    ) -> Matcher:
        """Load the files a mapping file describes and build the index with the GIL released.

        mapping is a TOML file that names UTF-8 delimited text files and their columns. Paths in
        it resolve against its folder. A file that can't be read raises OSError; a bad mapping
        or row raises ValueError.

        prefix_filter=False leaves out the data that speeds up matching at high thresholds. Results
        don't change.
        """
        ...
    @staticmethod
    def open(path: str | PathLike[str], *, validate: bool = False) -> Matcher:
        """Open an index built by build_index, with the GIL released.

        path is normally the pointer file. A pointer that records a check of its data file opens
        without reading the whole file; validate=True checks the checksum and structure anyway.
        Never modify an index data file in place while it is open.
        """
        ...
    def reload(self) -> bool:
        """Re-read the pointer file and switch to a rebuilt index. Returns whether it changed.

        Matches already running finish on the old index. Matchers built with from_rrf, or opened
        from a data file, return False.
        """
        ...
    def match(
        self,
        text: str,
        *,
        threshold: float = 0.9,
        similarity_name: Literal["jaccard", "dice", "cosine", "overlap"] = "jaccard",
        window: int = 5,
        min_match_length: int = 3,
        overlapping_criteria: Literal["score", "length"] = "score",
        accepted_categories: Iterable[str] | None = None,
        accepted_semtypes: Iterable[str] | None = None,
        keep_uppercase: bool = False,
        rank_by_similarity: bool = True,
        best_match: bool = True,
        ignore_syntax: bool = False,
        stopwords: Iterable[str] | None = None,
    ) -> list[list[ConceptMatch]]:
        """Match plain text with the GIL released and return groups in core order.

        Offsets are Python string indices. Supply at most one of the two category filters.
        rank_by_similarity=False orders a group's entries by similarity plus one for a preferred
        term, as QuickUMLS does; best match ranks groups by their first entry's similarity.
        """
        ...

@final
class Vocabulary:
    """An immutable, loaded vocabulary that several sources and extractors can share.

    Built in memory with from_rrf or from_mapping, or opened from an index file with open.
    reload switches every source that uses the vocabulary to a rebuilt index.
    """

    @staticmethod
    def from_rrf(
        mrconso: str | PathLike[str],
        mrsty: str | PathLike[str],
        *,
        language: str = "ENG",
        lowercase: bool = False,
        normalize_unicode: bool = False,
        prefix_filter: bool = True,
    ) -> Vocabulary:
        """Load UTF-8 MRCONSO and MRSTY files and build the index with the GIL released.

        prefix_filter=False leaves out the data that speeds up matching at high thresholds. Results
        don't change.
        """
        ...
    @staticmethod
    def from_mapping(
        mapping: str | PathLike[str],
        *,
        lowercase: bool = False,
        normalize_unicode: bool = False,
        prefix_filter: bool = True,
    ) -> Vocabulary:
        """Load the files a mapping file describes and build the index with the GIL released.

        mapping is a TOML file that names UTF-8 delimited text files and their columns. Paths in
        it resolve against its folder. A file that can't be read raises OSError; a bad mapping
        or row raises ValueError.

        prefix_filter=False leaves out the data that speeds up matching at high thresholds. Results
        don't change.
        """
        ...
    @staticmethod
    def open(path: str | PathLike[str], *, validate: bool = False) -> Vocabulary:
        """Open an index built by build_index, with the GIL released.

        path is normally the pointer file. A pointer that records a check of its data file opens
        without reading the whole file; validate=True checks the checksum and structure anyway.
        Never modify an index data file in place while it is open.
        """
        ...
    def reload(self) -> bool:
        """Re-read the pointer file and switch to a rebuilt index, with the GIL released.

        Returns whether it changed. Every source using this vocabulary sees the new index.
        Matches already running finish on the old one. Vocabularies built with from_rrf, or
        opened from a data file, return False.
        """
        ...
    @property
    def source_name(self) -> str | None:
        """The source name stored in the index, or None. from_rrf vocabularies have none."""
        ...
    def _prefix_filter(self) -> bool:
        """Private, for tests: whether the current index holds the prefix filter's data."""
        ...
    def _identity(self) -> tuple[int, int] | None:
        """For the spaCy component: the current index's data file size and body checksum.

        None for a vocabulary built in memory. Two different builds give different values.
        """
        ...

@final
class Source:
    """A named vocabulary with its own matching settings, for an Extractor.

    name defaults to the vocabulary's stored source name. Names use only A-Z, a-z, 0-9, '_',
    '-' and '.', and are checked when the Extractor is built, as are the options. Supply at
    most one of the two category filters. rank_by_similarity=False orders a group's entries by
    similarity plus one for a preferred term, as QuickUMLS does; best match ranks groups by
    their first entry's similarity.
    """

    def __new__(
        cls,
        vocabulary: Vocabulary,
        name: str | None = None,
        *,
        threshold: float = 0.9,
        similarity_name: Literal["jaccard", "dice", "cosine", "overlap"] = "jaccard",
        window: int = 5,
        min_match_length: int = 3,
        overlapping_criteria: Literal["score", "length"] = "score",
        accepted_categories: Iterable[str] | None = None,
        accepted_semtypes: Iterable[str] | None = None,
        keep_uppercase: bool = False,
        rank_by_similarity: bool = True,
    ) -> Source: ...
    @property
    def name(self) -> str | None:
        """The name given, else the vocabulary's stored source name, else None."""
        ...
    @property
    def vocabulary(self) -> Vocabulary:
        """The vocabulary this source matches against: the same object that was passed in."""
        ...

@final
class Extractor:
    """Several sources over one tokenization. Immutable and safe to share across threads.

    Results are each source's groups, in source order. With best_match, overlaps are resolved
    within each source, or across sources with cross_source: "score" (every source must use the
    same similarity), "length" or "source_order". Ties go to the earlier source.

    An Extractor with no sources is allowed and matches nothing; creating one emits a
    UserWarning, which the standard warnings filters can silence.
    """

    def __new__(
        cls,
        sources: Sequence[Source],
        *,
        stopwords: Iterable[str] | None = None,
        cross_source: Literal["score", "length", "source_order"] | None = None,
        stop_at_invalid_middle: bool = True,
    ) -> Extractor:
        """stop_at_invalid_middle=False lets spans run through punctuation, as QuickUMLS does."""
        ...
    @property
    def source_names(self) -> tuple[str, ...]:
        """Source names in declaration order."""
        ...
    def match(
        self, text: str, *, best_match: bool = True, ignore_syntax: bool = False
    ) -> list[list[ConceptMatch]]:
        """Match plain text with every source, with the GIL released once for all of them.

        Each group holds one source's concepts for one span; entries carry source and
        qualified_id. Offsets are Python string indices.
        """
        ...
    def _match_token_array(
        self,
        text: str,
        tokens: object,
        pos: tuple[int, int, int],
        negations: Sequence[tuple[int, str]],
        *,
        use_is_stop: bool,
        best_match: bool = True,
        ignore_syntax: bool = False,
    ) -> list[tuple[int, int, list[ConceptMatch]]]:
        """Private, for the spaCy component: match one document given as a token array.

        tokens is a 2-D, C-contiguous uint64 buffer with one row per token and _TOKEN_COLUMNS
        columns: IDX, LENGTH, IS_PUNCT, IS_SPACE, IS_BRACKET, LIKE_NUM, IS_STOP, POS, LEMMA.
        pos gives the POS values of ADP, DET and CONJ; negations pairs each negation word's
        lemma value with the word. Returns (first token, end token, group) triples, with end
        exclusive.
        """
        ...
    def _match_token_arrays(
        self,
        docs: Sequence[tuple[str, object]],
        pos: tuple[int, int, int],
        negations: Sequence[tuple[int, str]],
        *,
        use_is_stop: bool,
        best_match: bool = True,
        ignore_syntax: bool = False,
    ) -> list[list[tuple[int, int, list[ConceptMatch]]]]:
        """Private, for the spaCy component: _match_token_array for several documents.

        docs are (text, tokens) pairs. The GIL is released once for all of them.
        """
        ...

def build_index(
    mrconso: str | PathLike[str],
    mrsty: str | PathLike[str],
    output: str | PathLike[str],
    *,
    language: str = "ENG",
    lowercase: bool = False,
    normalize_unicode: bool = False,
    source_name: str | None = None,
    prefix_filter: bool = True,
) -> None:
    """Build an index from UTF-8 MRCONSO and MRSTY files and swap it in at output.

    The GIL is released. output is the pointer file; the data file is written beside it. The
    swap uses Rust's rename, never os.replace. Older data files of the same pointer are deleted,
    except the one that was replaced. source_name may use only A-Z, a-z, 0-9, '_', '-' and '.',
    and is checked before the files are read.

    prefix_filter=False leaves out the data that speeds up matching at high thresholds, for a
    smaller file. Results don't change.
    """
    ...

def build_index_from_mapping(
    mapping: str | PathLike[str],
    output: str | PathLike[str],
    *,
    lowercase: bool = False,
    normalize_unicode: bool = False,
    source_name: str | None = None,
    prefix_filter: bool = True,
) -> None:
    """Build an index file from the files a mapping file describes, with the GIL released.

    output is the pointer file; the data file is written beside it, as with build_index.
    source_name is checked, and the mapping read and checked, before any data file is read. A
    file that can't be read raises OSError; a bad mapping, row or name raises ValueError.
    prefix_filter is as for build_index.
    """
    ...

def validate_index(
    path: str | PathLike[str], *, pointer: str | PathLike[str] | None = None
) -> None:
    """Fully check an index (checksum and structure) with the GIL released, and record the check.

    path may be a pointer file or a data file. With pointer, also write a pointer file there
    that names the checked data file, so later opens of a copied or downloaded data file are
    fast.
    """
    ...

_DEFAULT_THRESHOLD: Final[float]
"""Private, for tests: the core's default threshold."""

_DEFAULT_PREFIX_FILTER: Final[bool]
"""Private, for the spaCy component and tests: the core's default for prefix_filter."""

_TOKEN_COLUMNS: Final[int]
"""Private, for the spaCy component: the number of columns of a token array."""

def _negation_words() -> list[str]:
    """Private, for the spaCy component: the lemmas the span rules treat as negations."""
    ...

def version() -> str:
    """Return the version of the Rust core library."""
    ...

INDEX_FORMAT_VERSION: Final[int]
"""The index format this library writes.

It is separate from version(): a new library version opens existing indexes unless the index
format changed.
"""
