"""Output helpers for Rich and JSON modes."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING, Any

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

if TYPE_CHECKING:
    from weevr_cli.validation.results import ValidationIssue


def create_console(json_mode: bool = False) -> Console:
    """Create a Rich Console configured for the current output mode.

    Args:
        json_mode: If True, suppress Rich output (quiet mode).

    Returns:
        Configured Console instance.
    """
    return Console(stderr=True, quiet=json_mode)


def print_json(data: dict[str, Any]) -> None:
    """Write a JSON object to stdout.

    Args:
        data: Dictionary to serialize as JSON.
    """
    sys.stdout.write(json.dumps(data) + "\n")
    sys.stdout.flush()


def print_error(
    message: str,
    code: str,
    *,
    json_mode: bool,
    console: Console | None = None,
) -> None:
    """Display an error in the appropriate format.

    In JSON mode, writes a JSON error object to stderr.
    In interactive mode, renders a Rich error panel to stderr.

    Args:
        message: Human-readable error description.
        code: Machine-readable error code.
        json_mode: Whether to output JSON instead of Rich.
        console: Rich Console for interactive mode (ignored in JSON mode).
    """
    if json_mode:
        sys.stderr.write(json.dumps({"error": message, "code": code}) + "\n")
        sys.stderr.flush()
    else:
        err_console = console or Console(stderr=True)
        err_console.print(Panel(message, title="Error", border_style="red"), highlight=False)


_SEVERITY_STYLES = {"error": "red", "warning": "yellow", "info": "cyan"}


def _position(issue: ValidationIssue) -> str:
    line = str(issue.line) if issue.line is not None else "-"
    column = str(issue.column) if issue.column is not None else "-"
    return f"{line}:{column}"


def print_issues(issues: list[ValidationIssue], console: Console) -> None:
    """Print issues grouped by file, one line each, with any hint below it."""
    by_file: dict[str, list[ValidationIssue]] = {}
    for issue in issues:
        by_file.setdefault(issue.file, []).append(issue)

    for file_path, file_issues in sorted(by_file.items()):
        console.print(f"\n[bold]{escape(file_path)}[/bold]", soft_wrap=True)
        width = max(len(_position(i)) for i in file_issues)
        for issue in file_issues:
            style = _SEVERITY_STYLES.get(issue.severity, "yellow")
            label = escape(" ".join(part for part in (issue.code, issue.name) if part))
            console.print(
                f"  {_position(issue):>{width}}  [{style}]{issue.severity:<7}[/{style}]  "
                f"[bold]{label}[/bold]  {escape(issue.message)}",
                soft_wrap=True,
                highlight=False,
            )
            if issue.hint:
                console.print(
                    f"  {'':>{width}}  [dim]hint: {escape(issue.hint)}[/dim]",
                    soft_wrap=True,
                    highlight=False,
                )
