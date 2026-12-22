"""Mantis Extractor: fast concept extraction from text."""

from mantis_extractor._core import (
    INDEX_FORMAT_VERSION,
    ConceptMatch,
    Extractor,
    Matcher,
    Source,
    Vocabulary,
    build_index,
    build_index_from_mapping,
    validate_index,
    version,
)

__version__: str = version()

__all__ = [
    "INDEX_FORMAT_VERSION",
    "ConceptMatch",
    "Extractor",
    "Matcher",
    "Source",
    "Vocabulary",
    "__version__",
    "build_index",
    "build_index_from_mapping",
    "validate_index",
    "version",
]
