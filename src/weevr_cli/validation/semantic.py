"""Load warnings and plan-time checks for a weave or loom that loads cleanly.

The load reports warnings such as ignored execution settings or risky
incremental settings. The engine plans a weave only when it runs it, so
dependency cycles and unordered writers of the same target would otherwise
show up in a failed Fabric run; checking them here reports the problem
before deploy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from weevr.diagnostics import diagnostic as make_diagnostic

from weevr_cli.validation.engine import LOAD_FAILURES, display_path, issue_from_diagnostic
from weevr_cli.validation.resolved import load_resolved, node_files, tree_files, weave_files
from weevr_cli.validation.results import ValidationIssue


def check_resolved(
    path: Path, *, project_root: Path | None = None, params: dict[str, Any] | None = None
) -> list[ValidationIssue]:
    """Report a file's load warnings and, for a weave or loom, the engine's plan-time checks.

    See :func:`check_resolved_tree`, which also returns the files the load covered.
    """
    return check_resolved_tree(path, project_root=project_root, params=params)[0]


def check_resolved_tree(
    path: Path, *, project_root: Path | None = None, params: dict[str, Any] | None = None
) -> tuple[list[ValidationIssue], frozenset[str]]:
    """Report a file's load warnings and the engine's plan-time checks.

    Call this only for files that already passed :func:`validate_file`; a file
    that fails to load here returns no issues, since that failure is already
    reported.

    Args:
        path: The ``.thread``, ``.weave`` or ``.loom`` file.
        project_root: The project root.
        params: The param values the file passed validation with.

    Returns:
        Issues on the file the thread or weave they concern is written in,
        or on ``path`` when that can't be told; and every file the loaded
        tree is written in (empty when the load fails).
    """
    try:
        loaded = load_resolved(path, project_root=project_root, params=params)
    except LOAD_FAILURES:
        return [], frozenset()

    loaded_file = display_path(path, project_root)
    weave_paths = weave_files(loaded, project_root=project_root)
    by_node = node_files(loaded, project_root=project_root)

    # weevr-core names the thread or weave a load warning is about, but not
    # always its file; report it on the file that config is written in.
    issues: list[ValidationIssue] = [
        issue_from_diagnostic(
            d, fallback=by_node.get(d.node or "", loaded_file), project_root=project_root
        )
        for d in loaded.diagnostics
    ]

    for plan_issue in loaded.validate_plans():
        weave_file = weave_paths.get(plan_issue.weave_name, loaded_file)
        # weevr-core attaches a diagnostic to every plan issue it builds; the
        # generic "plan failed" code covers one that arrives without.
        plan_diagnostic = plan_issue.diagnostic or make_diagnostic("D100", plan_issue.message)
        issue = issue_from_diagnostic(
            plan_diagnostic, fallback=weave_file, project_root=project_root
        )
        # A plan failure belongs to the weave, whatever file the planner names.
        # A position in another file would point at the wrong place in this one.
        if issue.file != weave_file:
            issue.file = weave_file
            issue.line = issue.column = None
            issue.pointer = issue.location = None
        issue.message = plan_issue.message
        issues.append(issue)

    return issues, tree_files(loaded, project_root=project_root)
