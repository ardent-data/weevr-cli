"""Shared pytest configuration."""

from __future__ import annotations

import pytest

# Tests that fail on weevr-core 2.x until weevr-cli is adapted to its API (#70):
# v1 documents are rejected, results gained a document envelope, and errors
# carry diagnostic codes. They are strict xfails, so a test that starts
# passing fails the run: remove it from this list in the change that fixes it.
WEEVR_CORE_2_PENDING: frozenset[str] = frozenset()


def _is_full_run(config: pytest.Config) -> bool:
    """Whether this run collects the whole suite, unfiltered."""
    option = config.option
    return (
        config.args == config.getini("testpaths")
        and not option.keyword
        and not option.markexpr
        and not option.deselect
        and not option.lf
        and not option.ignore
        and not option.ignore_glob
        and not option.stepwise
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Mark the tests in WEEVR_CORE_2_PENDING as strict expected failures.

    On a full run, an entry that matches no collected test (renamed or
    deleted) is an error, so the list can't silently go stale.
    """
    marker = pytest.mark.xfail(strict=True, reason="weevr-core 2.x API (#70)")
    collected = set()
    for item in items:
        collected.add(item.nodeid)
        if item.nodeid in WEEVR_CORE_2_PENDING:
            item.add_marker(marker)
    if _is_full_run(config):
        stale = sorted(WEEVR_CORE_2_PENDING - collected)
        if stale:
            raise pytest.UsageError(
                "WEEVR_CORE_2_PENDING names tests that don't exist: " + ", ".join(stale)
            )
