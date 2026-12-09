"""Speed Metal Oxide: fast concept extraction from text."""

from speed_metal_oxide._core import (
    ConceptMatch,
    Extractor,
    Matcher,
    Source,
    Vocabulary,
    build_index,
    validate_index,
    version,
)

__version__: str = version()

__all__ = [
    "ConceptMatch",
    "Extractor",
    "Matcher",
    "Source",
    "Vocabulary",
    "__version__",
    "build_index",
    "validate_index",
    "version",
]
