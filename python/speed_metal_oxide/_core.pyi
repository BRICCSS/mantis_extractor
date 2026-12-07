"""Type stubs for the compiled Rust extension (see docs/decisions.md, D10)."""

from collections.abc import Iterable
from os import PathLike
from typing import Literal, final

__all__ = ["ConceptMatch", "Matcher", "version"]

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
    """An immutable, in-memory vocabulary matcher that can be shared across threads."""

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

def version() -> str:
    """Return the version of the Rust core library."""
    ...
