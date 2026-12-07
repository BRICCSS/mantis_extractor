"""Speed Metal Oxide: fast concept extraction from text."""

from speed_metal_oxide._core import ConceptMatch, Matcher, version

__version__: str = version()

__all__ = ["ConceptMatch", "Matcher", "__version__", "version"]
