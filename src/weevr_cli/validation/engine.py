"""Validate weevr files with weevr-core's config loader."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from weevr.config import load_config
from weevr.diagnostics import Diagnostic
from weevr.errors import WeevError

from weevr_cli.validation.codes import cli_issue
from weevr_cli.validation.failures import LOAD_FAILURES as LOAD_FAILURES
from weevr_cli.validation.params import (
    MISSING_VALUE_CODES,
    MissingValues,
    manifest_for,
    param_names,
    parsed_yaml,
)
from weevr_cli.validation.results import Severity, ValidationIssue

# There is no Fabric runtime on a workstation or CI runner, so ${fabric.x}
# references get placeholder strings. weevr-core takes them as the load's
# Fabric context; passed as runtime params instead, the references stay
# unresolved and the unused "fabric" param draws a warning of its own.
FABRIC_PLACEHOLDERS: dict[str, str] = {
    "workspace_id": "<fabric.workspace_id>",
    "lakehouse_id": "<fabric.lakehouse_id>",
    "workspace_name": "<fabric.workspace_name>",
}

# Validation runs without a run context, so a declared param with no value
# (P101) or a variable nothing defines yet (P110) is expected, not a mistake
# in the file. weevr-core reports both as errors; the CLI reports warnings,
# which --strict turns back into errors.
SEVERITY_OVERRIDES: dict[str, Severity] = {"P101": "warning", "P110": "warning"}

_UNKNOWN_KEY = "C110"
_REFERENCE_CODES = frozenset({"C301", "C303", "C304"})
_NO_PROJECT_HINT = (
    "Run from inside a weevr project (a folder with weevr.yaml) so references resolve."
)


def silence_weevr_logging() -> None:
    """Keep weevr-core's log output off the terminal.

    weevr-core logs load warnings as well as returning them. With no handler
    configured, Python prints those records raw to stderr. Commands that
    report the warnings as issues call this first.
    """
    logger = logging.getLogger("weevr")
    if not any(isinstance(handler, logging.NullHandler) for handler in logger.handlers):
        logger.addHandler(logging.NullHandler())


def _upgrade_hint() -> str:
    try:
        installed = version("weevr-core")
    except PackageNotFoundError:
        installed = "unknown"
    return (
        f"weevr-core {installed} is installed. If this is a newer weevr feature, "
        "upgrade: pip install --upgrade weevr-core"
    )


def display_path(path: Path, project_root: Path | None) -> str:
    """Return ``path`` relative to the project root in POSIX form, if inside it."""
    if project_root is not None:
        try:
            return path.resolve().relative_to(project_root.resolve()).as_posix()
        except ValueError:
            pass
    return str(path)


def _named_file(file: str | None, project_root: Path | None) -> str | None:
    """The file a diagnostic names, if it is a real one, as shown to the user."""
    if file:
        candidate = Path(file)
        if candidate.is_absolute() and candidate.is_file():
            return display_path(candidate, project_root)
    return None


def issue_file(file: str | None, fallback: str, project_root: Path | None) -> str:
    """Pick the file to report a diagnostic on.

    weevr-core names the file a problem is in. For a bad ``ref:`` it names the
    ref string itself, which is not a real file, and some diagnostics name no
    file; those go on ``fallback``, the file being checked.
    """
    return _named_file(file, project_root) or fallback


def issue_from_diagnostic(
    diagnostic: Diagnostic, *, fallback: str, project_root: Path | None
) -> ValidationIssue:
    """Turn one weevr-core diagnostic into an issue, applying the CLI's severity overrides.

    Args:
        diagnostic: The diagnostic.
        fallback: The file to report it on when it names no real file.
        project_root: The project root, for project-relative paths.

    Returns:
        The issue.
    """
    named = _named_file(diagnostic.file, project_root)
    issue = ValidationIssue.from_diagnostic(
        diagnostic,
        file=named or fallback,
        severity=SEVERITY_OVERRIDES.get(diagnostic.code),
        pointer_in_file=named is not None,
    )
    if issue.hint is None and issue.code == _UNKNOWN_KEY:
        issue.hint = _upgrade_hint()
    if issue.hint is None and issue.code in _REFERENCE_CODES and project_root is None:
        issue.hint = _NO_PROJECT_HINT
    return issue


def _issues_from_exception(
    exc: WeevError, validated: Path, project_root: Path | None
) -> list[ValidationIssue]:
    fallback = display_path(validated, project_root)
    issues = [
        issue_from_diagnostic(d, fallback=fallback, project_root=project_root)
        for d in exc.diagnostics
    ]
    if issues:
        return issues
    # Every load failure weevr-core raises should carry diagnostics; if one
    # doesn't, still report the file as broken rather than valid.
    return [cli_issue("CLI103", exc.message, fallback)]


@dataclass
class FileCheck:
    """The outcome of checking one file.

    Attributes:
        issues: The problems found.
        values: The runtime params the file loaded with: ``--param`` values it
            uses plus placeholders for params with no value. ``None`` when the
            file didn't load.
        used: The names in ``params`` the file declares or uses.
    """

    issues: list[ValidationIssue]
    values: dict[str, Any] | None
    used: set[str] = field(default_factory=set)


def _load(path: Path, project_root: Path | None, values: dict[str, Any]) -> None:
    load_config(
        path,
        runtime_params=values or None,
        project_root=project_root,
        fabric_context=FABRIC_PLACEHOLDERS,
    )


def check_file(
    path: Path, *, project_root: Path | None = None, params: dict[str, Any] | None = None
) -> FileCheck:
    """Check one weevr file by loading it through weevr-core.

    A weave or loom load also validates every child it references, so errors
    in a child come back attributed to the child's file. When the load fails
    only because params have no value, each such param is reported once and
    the file is loaded again with placeholders, so the rest of it is checked.

    Args:
        path: The ``.thread``, ``.weave``, ``.loom``, or ``.warp`` file.
        project_root: The project root. References resolve against it;
            without one they resolve against the file's directory.
        params: Param values given for the run; each goes to the load only
            if the file names it.

    Returns:
        The issues found, the values the file loaded with, and which given
        params it used.
    """
    with parsed_yaml():
        return _check_file(path, project_root, params)


def _check_file(path: Path, project_root: Path | None, params: dict[str, Any] | None) -> FileCheck:
    manifest = None
    used: set[str] = set()
    routed: dict[str, Any] = {}
    if params:
        # A value goes only to files that name it: weevr-core warns about a
        # runtime param a load doesn't use.
        manifest = manifest_for(path, project_root)
        named = set(params) & param_names(path, manifest)
        routed = {name: params[name] for name in named}
        # Without a manifest there's no telling which names the file uses,
        # and its load error is reported anyway: count them all as used, so
        # none is called unused because of it.
        used = named if manifest is not None else set(params)
    missing = MissingValues(values=routed)
    fallback = display_path(path, project_root)
    while True:
        try:
            _load(path, project_root, missing.values)
        except WeevError as exc:
            failure = list(exc.diagnostics)
            retryable = bool(failure) and all(d.code in MISSING_VALUE_CODES for d in failure)
            if retryable and manifest is None:
                manifest = manifest_for(path, project_root)
            if not retryable or manifest is None or not missing.fill(failure, manifest):
                return FileCheck(
                    _missing_issues(missing, fallback, project_root)
                    + _issues_from_exception(exc, path, project_root),
                    None,
                    used,
                )
        except LOAD_FAILURES as exc:
            message = f"Cannot load file: {type(exc).__name__}: {exc}"
            return FileCheck([cli_issue("CLI103", message, fallback)], None, used)
        else:
            return FileCheck(_missing_issues(missing, fallback, project_root), missing.values, used)


def _missing_issues(
    missing: MissingValues, fallback: str, project_root: Path | None
) -> list[ValidationIssue]:
    return [
        issue_from_diagnostic(d, fallback=fallback, project_root=project_root)
        for d in missing.diagnostics
    ]


def validate_file(
    path: Path, *, project_root: Path | None = None, params: dict[str, Any] | None = None
) -> list[ValidationIssue]:
    """Validate one weevr file and return its issues (see :func:`check_file`)."""
    return check_file(path, project_root=project_root, params=params).issues


# weevr-core reports a rename step whose column set no visible scope defines
# as R124, but names the set only in the message. The loom-supplied column set
# check reads it from there; if the wording changes, the error is reported as is.
UNDEFINED_COLUMN_SET = "R124"
_UNDEFINED_COLUMN_SET = re.compile(r"references undefined column set '([^']+)'")


def undefined_column_set(message: str) -> str | None:
    """Return the column set an undefined-column-set error names, if it is one.

    Args:
        message: A validation issue's message.

    Returns:
        The column set's name, or None for any other message.
    """
    match = _UNDEFINED_COLUMN_SET.search(message)
    return match.group(1) if match else None


def dedupe_issues(issues: list[ValidationIssue]) -> list[ValidationIssue]:
    """Drop repeated issues, keeping the first of each.

    A broken thread is reported when it is validated and again for every
    weave that references it; all of those name the thread's file. An issue
    whose pointer is into its own file is the same issue wherever it was
    found, so its message is left out of the comparison: weevr-core words one
    finding differently from a loom's load and from a weave's (the lookup
    chain it names). An issue placed on the file being checked keeps its
    message in the key, since its pointer is into some other file.
    """
    seen: set[tuple[object, ...]] = set()
    unique: list[ValidationIssue] = []
    for issue in issues:
        if issue.pointer and issue.pointer_in_file:
            key: tuple[object, ...] = (
                issue.severity,
                issue.code,
                issue.file,
                issue.pointer,
                issue.line,
            )
        else:
            key = (
                issue.severity,
                issue.code,
                issue.file,
                issue.location,
                issue.line,
                issue.message,
            )
        if key not in seen:
            seen.add(key)
            unique.append(issue)
    return unique
