"""Smoke tests: the package imports and reports a consistent version."""

from importlib.metadata import version as dist_version

import mantis_extractor


def test_version_matches_rust_core() -> None:
    assert mantis_extractor.__version__ == mantis_extractor.version()


def test_version_matches_installed_distribution() -> None:
    assert mantis_extractor.__version__ == dist_version("mantis-extractor")
