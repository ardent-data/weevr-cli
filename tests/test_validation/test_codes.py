"""Tests for the CLI's own issue codes."""

from __future__ import annotations

import re
from pathlib import Path

from weevr.diagnostics import REGISTRY

from weevr_cli.validation.codes import CLI_CODES, cli_issue


def test_cli_codes_are_well_formed_and_unique() -> None:
    assert set(CLI_CODES) == {
        "CLI101", "CLI102", "CLI103", "CLI104",
        "CLI201", "CLI202", "CLI203", "CLI204", "CLI205", "CLI206", "CLI207",
    }  # fmt: skip
    for code, entry in CLI_CODES.items():
        assert re.fullmatch(r"CLI\d{3}", code)
        assert entry.code == code
        assert re.fullmatch(r"[a-z]+(-[a-z]+)*", entry.name)
        assert entry.docs_url.endswith(f"/cli/diagnostics/#{code.lower()}")
    assert not set(CLI_CODES) & set(REGISTRY)


def test_cli_issue_fills_code_fields() -> None:
    issue = cli_issue("CLI101", "Orphaned file: not referenced by any loom", "a.weave")
    assert (issue.severity, issue.code, issue.name, issue.file) == (
        "warning",
        "CLI101",
        "orphaned-file",
        "a.weave",
    )
    assert issue.docs_url == CLI_CODES["CLI101"].docs_url
    assert cli_issue("CLI103", "m", "f").severity == "error"


def test_every_cli_code_is_documented() -> None:
    page = (Path(__file__).parents[2] / "docs" / "cli" / "diagnostics.md").read_text()
    for code, entry in CLI_CODES.items():
        assert f"\n### {code}\n" in page
        assert f"`{entry.name}` · {entry.severity}" in page
