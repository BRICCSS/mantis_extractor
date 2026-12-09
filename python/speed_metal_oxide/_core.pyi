"""Type stubs for the compiled Rust extension (see docs/decisions.md, D10)."""

from collections.abc import Iterable, Sequence
from os import PathLike
from typing import Literal, final

__all__ = [
    "ConceptMatch",
    "Extractor",
    "Matcher",
    "Source",
    "Vocabulary",
    "build_index",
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

    Built in memory with from_rrf, or opened from an index file with open. An opened matcher
    picks up a rebuilt index when reload is called.
    """

    @staticmethod
    def from_rrf(
        mrconso: str | PathLike[str],
        mrsty: str | PathLike[str],
        *,
        language: str = "ENG",
        lowercase: bool = False,
        normalize_unicode: bool = False,
    ) -> Matcher:
        """Load UTF-8 MRCONSO and MRSTY files and build the index with the GIL released."""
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
        threshold: float = 0.7,
        similarity_name: Literal["jaccard", "dice", "cosine", "overlap"] = "jaccard",
        window: int = 5,
        min_match_length: int = 3,
        overlapping_criteria: Literal["score", "length"] = "score",
        accepted_categories: Iterable[str] | None = None,
        accepted_semtypes: Iterable[str] | None = None,
        keep_uppercase: bool = False,
        best_match: bool = True,
        ignore_syntax: bool = False,
        stopwords: Iterable[str] | None = None,
    ) -> list[list[ConceptMatch]]:
        """Match plain text with the GIL released and return groups in core order.

        Offsets are Python string indices. Supply at most one of the two category filters.
        """
        ...

@final
class Vocabulary:
    """An immutable, loaded vocabulary that several sources and extractors can share.

    Built in memory with from_rrf, or opened from an index file with open. reload switches every
    source that uses the vocabulary to a rebuilt index.
    """

    @staticmethod
    def from_rrf(
        mrconso: str | PathLike[str],
        mrsty: str | PathLike[str],
        *,
        language: str = "ENG",
        lowercase: bool = False,
        normalize_unicode: bool = False,
    ) -> Vocabulary:
        """Load UTF-8 MRCONSO and MRSTY files and build the index with the GIL released."""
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

@final
class Source:
    """A named vocabulary with its own matching settings, for an Extractor.

    name defaults to the vocabulary's stored source name. Names use only A-Z, a-z, 0-9, '_',
    '-' and '.', and are checked when the Extractor is built, as are the options. Supply at
    most one of the two category filters.
    """

    def __new__(
        cls,
        vocabulary: Vocabulary,
        name: str | None = None,
        *,
        threshold: float = 0.7,
        similarity_name: Literal["jaccard", "dice", "cosine", "overlap"] = "jaccard",
        window: int = 5,
        min_match_length: int = 3,
        overlapping_criteria: Literal["score", "length"] = "score",
        accepted_categories: Iterable[str] | None = None,
        accepted_semtypes: Iterable[str] | None = None,
        keep_uppercase: bool = False,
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
    ) -> Extractor: ...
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

def build_index(
    mrconso: str | PathLike[str],
    mrsty: str | PathLike[str],
    output: str | PathLike[str],
    *,
    language: str = "ENG",
    lowercase: bool = False,
    normalize_unicode: bool = False,
    source_name: str | None = None,
) -> None:
    """Build an index from UTF-8 MRCONSO and MRSTY files and swap it in at output.

    The GIL is released. output is the pointer file; the data file is written beside it. The
    swap uses Rust's rename, never os.replace. Older data files of the same pointer are deleted,
    except the one that was replaced. source_name may use only A-Z, a-z, 0-9, '_', '-' and '.',
    and is checked before the files are read.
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

def version() -> str:
    """Return the version of the Rust core library."""
    ...
