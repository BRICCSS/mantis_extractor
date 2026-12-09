"""Shared pytest settings: the ``slow`` marker, skipped unless ``--run-slow`` is given."""

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="run long-running tests marked slow (see tools/retrieval-eval/README.md)",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "slow: long-running; skipped unless --run-slow is given")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-slow"):
        return
    skip = pytest.mark.skip(reason="long-running; pass --run-slow to run")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip)
