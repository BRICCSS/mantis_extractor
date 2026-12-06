"""Smoke tests: the package imports and reports a consistent version."""

from importlib.metadata import version as dist_version

import speed_metal_oxide


def test_version_matches_rust_core() -> None:
    assert speed_metal_oxide.__version__ == speed_metal_oxide.version()


def test_version_matches_installed_distribution() -> None:
    assert speed_metal_oxide.__version__ == dist_version("speed-metal-oxide")
