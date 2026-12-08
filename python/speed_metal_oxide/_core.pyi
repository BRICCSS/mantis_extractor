"""Type stubs for the compiled Rust extension (see docs/decisions.md, D10)."""

from collections.abc import Iterable
from os import PathLike
from typing import Literal, final

__all__ = ["ConceptMatch", "Matcher", "build_index", "validate_index", "version"]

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
    def to_dict(self) -> dict[str, object]:
        """Return a QuickUMLS dictionary with a fresh semtypes set and an integer preferred flag."""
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
    except the one that was replaced.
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
