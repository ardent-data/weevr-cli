"""The migration report, as text and as JSON."""

from __future__ import annotations

import difflib
from typing import Any

from rich.console import Console
from rich.markup import escape

from weevr_cli.migrate.project import Migration
from weevr_cli.output import print_issues

_STATUS_STYLE = {"migrated": "green", "created": "green", "left_v1": "red"}


def exit_code(migration: Migration) -> int:
    """1 when any weevr document had to stay a v1 document, else 0."""
    return 1 if migration.left_v1 else 0


def report_json(migration: Migration, *, written: bool) -> dict[str, Any]:
    """The report as a JSON-ready dict."""
    return {
        "project": migration.root.name,
        "written": written,
        "files": [
            {"file": f.file, "status": f.status, "rules": list(f.rules)} for f in migration.files
        ],
        "created": list(migration.created),
        "rewrites": [rewrite.to_dict() for rewrite in migration.rewrites],
        "issues": [issue.to_dict() for issue in migration.issues],
        "exit_code": exit_code(migration),
    }


def unified_diff(migration: Migration) -> str:
    """A unified diff of every file the migration changes or creates."""
    chunks: list[str] = []
    for rel in sorted(migration.outputs):
        before = migration.originals.get(rel, b"").decode("utf-8")
        after = migration.outputs[rel].decode("utf-8")
        source = f"a/{rel}" if rel in migration.originals else "/dev/null"
        for line in difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=source,
            tofile=f"b/{rel}",
        ):
            chunks.append(line if line.endswith(("\n", "\r")) else line + "\n")
    return "".join(chunks)


def summary(migration: Migration) -> str:
    """One line of counts: migrated, unchanged, left as v1, warnings."""
    count = {status: 0 for status in ("migrated", "unchanged", "left_v1")}
    for file in migration.files:
        if file.status in count:
            count[file.status] += 1
    warnings = sum(1 for issue in migration.issues if issue.severity == "warning")
    return (
        f"{count['migrated']} files migrated, {count['unchanged']} unchanged, "
        f"{count['left_v1']} left as v1, {warnings} warnings"
    )


def render_report(migration: Migration, console: Console, *, written: bool) -> None:
    """Print what the migration changes (or changed), its issues, and the counts."""
    name = escape(migration.root.name)
    if not migration.outputs and not migration.issues:
        console.print(f"Nothing to migrate in {name}.")
        return
    verb = "Migrated" if written else "Would migrate"
    console.print(f"[bold]{verb} {name}[/bold]")
    for file in migration.files:
        if file.status not in _STATUS_STYLE:
            continue
        style = _STATUS_STYLE[file.status]
        label = "left as v1" if file.status == "left_v1" else file.status
        rules = f"  (rules {', '.join(map(str, file.rules))})" if file.rules else ""
        console.print(
            f"  [{style}]{label:<10}[/{style}] {escape(file.file)}{rules}",
            soft_wrap=True,
            highlight=False,
        )
    if migration.issues:
        print_issues(migration.issues, console)
    console.print(f"\n{summary(migration)}")
    if written:
        console.print("Next: review the changes (git diff), then run weevr validate.")
