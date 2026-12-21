"""Implementation of the weevr validate command."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pathspec
import yaml

from weevr_cli.documents import find_documents, kind_from_extension
from weevr_cli.ignore import (
    deploy_ignore_notice,
    has_deploy_ignore,
    load_combined_ignore,
)
from weevr_cli.output import print_error, print_issues, print_json
from weevr_cli.state import AppState
from weevr_cli.validation.codes import cli_issue
from weevr_cli.validation.engine import (
    UNDEFINED_COLUMN_SET,
    check_file,
    dedupe_issues,
    display_path,
    silence_weevr_logging,
    undefined_column_set,
)
from weevr_cli.validation.loom_scope import LoomScope
from weevr_cli.validation.orphans import find_orphans
from weevr_cli.validation.params import mask_values
from weevr_cli.validation.results import ValidationIssue, ValidationResult
from weevr_cli.validation.semantic import check_resolved, check_resolved_tree

# Registry warnings about the thread's own file alone: ``R206`` is a target or
# export path in ``/lakehouse/`` mount form, whatever weave the thread runs under.
_THREAD_OWN_REGISTRY_CODES = frozenset({"R206"})


def _is_thread_config_warning(issue: ValidationIssue) -> bool:
    """Whether a thread's own load warning holds wherever the thread runs.

    That is its ``C`` warnings and the registry warnings that depend on its
    own file alone. ``R202`` is left out: the connection may come from the
    weave the thread runs under.
    """
    code = issue.code or ""
    return issue.severity == "warning" and (
        code.startswith("C") or code in _THREAD_OWN_REGISTRY_CODES
    )


def _find_weevr_files(
    directory: Path,
    *,
    ignore_spec: pathspec.PathSpec | None = None,
    ignore_root: Path | None = None,
) -> list[tuple[Path, str | None]]:
    """Find the weevr documents under a directory, with their kinds.

    When ``ignore_spec`` is provided, files whose path (relative to
    ``ignore_root``) matches any ignore pattern are excluded. ``ignore_root``
    should be the project root — ignore patterns are always interpreted
    relative to it, not the scan ``directory``.
    """
    directory = directory.resolve()
    files = [(directory / doc.path, doc.kind) for doc in find_documents(directory)]

    if ignore_spec is not None and ignore_root is not None:
        filtered: list[tuple[Path, str | None]] = []
        for f, kind in files:
            try:
                rel = f.relative_to(ignore_root).as_posix()
            except ValueError:
                # File is outside the ignore root — cannot be matched by
                # project-relative patterns, so keep it.
                filtered.append((f, kind))
                continue
            if not ignore_spec.match_file(rel):
                filtered.append((f, kind))
        files = filtered

    return files


def _parse_file(path: Path) -> dict[str, Any] | None:
    """Parse a YAML file, returning None on failure."""
    try:
        text = path.read_text(encoding="utf-8")
        data = yaml.safe_load(text)
        return data if isinstance(data, dict) else None
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        return None


def _declared_kind(path: Path) -> str | None:
    """Read a single file's kind from its envelope, falling back to its extension."""
    data = _parse_file(path)
    kind = data.get("kind") if data is not None else None
    return kind if isinstance(kind, str) else kind_from_extension(path)


def _loom_supplied_column_sets(
    issues: list[ValidationIssue],
    weave: Path,
    project_root: Path,
    looms: LoomScope,
) -> list[ValidationIssue]:
    """Turn undefined-column-set errors into a warning when a loom supplies the set.

    A weave is validated on its own, so it can't see column sets defined on a
    loom that runs it. When a loom referencing the weave defines the set, the
    weave is valid in that loom: report a warning on the weave instead.
    """
    weave_file = display_path(weave, project_root)
    result: list[ValidationIssue] = []
    for issue in issues:
        name = undefined_column_set(issue.message) if issue.code == UNDEFINED_COLUMN_SET else None
        sources = looms.looms_defining(weave_file, name) if name is not None else []
        if sources:
            issue = cli_issue(
                "CLI102",
                f"column set '{name}' comes from {', '.join(sources)}; "
                f"this weave can't run on its own ({UNDEFINED_COLUMN_SET} when run alone)",
                weave_file,
            )
        result.append(issue)
    return result


def _render_rich(result: ValidationResult, state: AppState) -> None:
    """Render validation results as one line per issue, grouped by file."""
    if result.is_valid and not result.warnings and not result.infos:
        state.console.print(
            f"[green]Validation passed[/green] ({result.files_checked} files checked)"
        )
        return

    print_issues(result.issues, state.console)

    # Summary
    info = f", [cyan]{len(result.infos)} info[/cyan]" if result.infos else ""
    state.console.print(
        f"\n{result.files_checked} files checked, "
        f"[red]{len(result.errors)} errors[/red], "
        f"[yellow]{len(result.warnings)} warnings[/yellow]{info}"
    )


def _unused_params(
    names: set[str], target_path: Path | None, project_root: Path | None
) -> list[ValidationIssue]:
    """One ``CLI104`` per ``--param`` name no checked file declares or uses."""
    if target_path is None and project_root is not None:
        file = "weevr.yaml"
    else:
        file = display_path(target_path or Path.cwd(), project_root)
    return [
        cli_issue(
            "CLI104",
            f"Param '{name}' was given with --param, but no checked file declares or uses it",
            file,
        )
        for name in sorted(names)
    ]


def run_validate(
    path: str | None,
    *,
    strict: bool,
    project_root: Path | None,
    state: AppState,
    params: dict[str, str] | None = None,
) -> None:
    """Execute the validate command.

    Args:
        path: Optional file or directory to validate.
        strict: Whether to treat warnings as errors.
        params: Param values from ``--param``; they are masked in the output.
        project_root: The project root, or None when validating an explicit
            path outside any project.
        state: Application state.

    Raises:
        SystemExit: With code 1 on validation errors or no files found.
    """
    silence_weevr_logging()
    if project_root is not None:
        project_root = project_root.resolve()

    all_issues: list[ValidationIssue] = []
    target_path = Path(path).resolve() if path else None

    # Check that explicit target exists
    if target_path is not None and not target_path.exists():
        print_error(
            f"Path not found: {path}",
            "path_not_found",
            json_mode=state.json_mode,
            console=state.console,
        )
        raise SystemExit(1)

    # Load project-wide ignore patterns (validate does NOT honor deploy-ignore).
    # The ignore filter applies only to the full-project scan. An explicit
    # target_path — whether a file or a directory — bypasses the filter
    # entirely: if the user named it on the command line, they meant it.
    ignore_spec: pathspec.PathSpec | None = None
    if project_root is not None and target_path is None:
        ignore_spec = load_combined_ignore(project_root)
        if has_deploy_ignore(project_root) and not state.json_mode:
            state.console.print(f"[yellow]{deploy_ignore_notice()}[/yellow]")

    # Determine what to validate
    if target_path is not None and target_path.is_file():
        # Single file. A weave or loom also validates the children it references.
        files_to_check = [(target_path, _declared_kind(target_path))]
    elif target_path is not None and target_path.is_dir():
        # Directory: recursive scan. Explicit path — ignore filter bypassed
        # intentionally. If the user ran `weevr validate scratch/`, they
        # want scratch/ validated even if it is otherwise ignored.
        files_to_check = _find_weevr_files(target_path)
    elif project_root is not None:
        # Full project scan — apply ignore filter
        files_to_check = _find_weevr_files(
            project_root, ignore_spec=ignore_spec, ignore_root=project_root
        )
    else:
        # Scan cwd as fallback
        files_to_check = _find_weevr_files(Path.cwd())

    if not files_to_check:
        print_error(
            "No weevr files found in current directory",
            "no_files_found",
            json_mode=state.json_mode,
            console=state.console,
        )
        raise SystemExit(1)

    # Every loom in the project, not only the ones being validated, may supply
    # column sets to a weave; ignored looms aren't deployed, so they don't.
    looms = (
        LoomScope(project_root, ignore_spec=load_combined_ignore(project_root))
        if project_root is not None
        else None
    )

    used_params: set[str] = set()
    # A thread's load warnings come with the load of a weave or loom that holds
    # it; a thread no such load covered reports its own (worded differently by
    # weevr-core, so the two would not merge as duplicates). Loaded alone, a
    # thread also draws params and registry diagnostics that depend on the
    # weave or loom it runs under, so only the warnings about its own file are
    # kept (``_is_thread_config_warning``).
    covered: set[str] = set()
    lone_threads: list[tuple[Path, dict[str, Any]]] = []
    for file_path, kind in files_to_check:
        check = check_file(file_path, project_root=project_root, params=params)
        used_params |= check.used
        file_issues = check.issues
        if looms is not None and project_root is not None and kind == "weave":
            file_issues = _loom_supplied_column_sets(file_issues, file_path, project_root, looms)
        all_issues.extend(file_issues)
        # Plan-time checks need a load with no errors, so they run only for
        # weaves and looms that loaded, with the values they loaded with.
        loaded = check.values is not None and not any(i.severity == "error" for i in file_issues)
        if loaded and kind in ("weave", "loom"):
            resolved_issues, files = check_resolved_tree(
                file_path, project_root=project_root, params=check.values
            )
            all_issues.extend(resolved_issues)
            covered |= files
        elif loaded and kind == "thread" and check.values is not None:
            lone_threads.append((file_path, check.values))
    for file_path, values in lone_threads:
        if display_path(file_path, project_root) not in covered:
            all_issues.extend(
                issue
                for issue in check_resolved(file_path, project_root=project_root, params=values)
                if _is_thread_config_warning(issue)
            )

    # Orphan detection only in full-project mode (no target arg)
    if project_root is not None and target_path is None:
        parsed: dict[str, Any] = {}
        # Every document's refs count, but only threads and weaves can be orphans.
        candidates: list[str] = []
        for file_path, kind in files_to_check:
            try:
                # Use POSIX form so orphan detection compares consistently
                # against YAML refs regardless of host OS.
                rel = file_path.relative_to(project_root).as_posix()
            except ValueError:
                continue
            data = _parse_file(file_path)
            if data is not None:
                parsed[rel] = data
                if kind in ("thread", "weave"):
                    candidates.append(rel)
        all_issues.extend(find_orphans(parsed, candidates))

    if params:
        all_issues.extend(_unused_params(set(params) - used_params, target_path, project_root))

    result = ValidationResult(
        issues=dedupe_issues(mask_values(all_issues, params or {})),
        files_checked=len(files_to_check),
    )

    if strict:
        result.apply_strict()

    # Output
    if state.json_mode:
        print_json(result.to_dict())
    else:
        _render_rich(result, state)

    if not result.is_valid:
        raise SystemExit(1)
