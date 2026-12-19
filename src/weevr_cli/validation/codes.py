"""Codes for the issues the CLI raises itself.

weevr-core codes every problem it finds (one letter and three digits, such as
``C103``). The checks only the CLI makes get codes of their own, ``CLI`` and
three digits, so every issue ``validate`` reports has one. Like weevr-core's,
a code never changes meaning and is never reused.
"""

from __future__ import annotations

from dataclasses import dataclass

from weevr_cli.validation.results import Severity, ValidationIssue

DOCS_BASE_URL = "https://ardent-data.github.io/weevr-cli/cli/diagnostics/"


@dataclass(frozen=True)
class CliCode:
    """One CLI issue code."""

    code: str
    name: str
    severity: Severity
    summary: str

    @property
    def docs_url(self) -> str:
        """The code's entry in the CLI's diagnostics page."""
        return f"{DOCS_BASE_URL}#{self.code.lower()}"


CLI_CODES: dict[str, CliCode] = {
    entry.code: entry
    for entry in (
        CliCode(
            "CLI101",
            "orphaned-file",
            "warning",
            "A thread or weave no weave or loom references.",
        ),
        CliCode(
            "CLI102",
            "column-set-from-loom",
            "warning",
            "A weave uses a column set only a loom that runs it defines.",
        ),
        CliCode(
            "CLI103",
            "file-not-loadable",
            "error",
            "weevr-core could not load the file and reported no diagnostic for it.",
        ),
        CliCode(
            "CLI104",
            "unused-param",
            "warning",
            "A value given with --param that no checked file declares or uses.",
        ),
        CliCode(
            "CLI201",
            "left-as-version-one",
            "error",
            "migrate could not convert a weevr 1.x document and left it as it was.",
        ),
        CliCode(
            "CLI202",
            "fallback-param",
            "warning",
            "A bare reference no params: block in its scope chain declares became a param.",
        ),
        CliCode(
            "CLI203",
            "weave-not-found",
            "warning",
            "A loom names a weave with no matching .weave file at the project root.",
        ),
        CliCode(
            "CLI204",
            "flow-style-entry",
            "warning",
            "A loom weave entry in flow style that migrate leaves as it is.",
        ),
        CliCode(
            "CLI205",
            "inline-weave-shadows-file",
            "warning",
            "An inline weave named like a weave file at the project root.",
        ),
        CliCode(
            "CLI206",
            "root-type-param",
            "warning",
            "A migrated document keeps a root type: that names no kind; weevr 2 rejects it.",
        ),
        CliCode(
            "CLI207",
            "undetected-yaml",
            "warning",
            "A weevr 1.x .yaml/.yml document whose kind migrate could not tell.",
        ),
    )
}


def cli_issue(
    code: str,
    message: str,
    file: str,
    *,
    line: int | None = None,
    hint: str | None = None,
) -> ValidationIssue:
    """Build an issue for one of the CLI's own codes.

    Args:
        code: A key of :data:`CLI_CODES`.
        message: What is wrong.
        file: The file the issue is about, as shown to the user.
        line: The 1-based line it is about, when known.
        hint: What to change, when known.

    Returns:
        The issue, with the code's severity, name and docs URL.
    """
    entry = CLI_CODES[code]
    return ValidationIssue(
        severity=entry.severity,
        message=message,
        file=file,
        code=entry.code,
        name=entry.name,
        line=line,
        hint=hint,
        docs_url=entry.docs_url,
    )
