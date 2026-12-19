"""Implementation of the weevr migrate command."""

from __future__ import annotations

from pathlib import Path

from weevr_cli.migrate.git_guard import guard
from weevr_cli.migrate.project import WriteFailed, plan_migration, write_migration
from weevr_cli.migrate.report import exit_code, render_report, report_json, unified_diff
from weevr_cli.output import print_error, print_json
from weevr_cli.project import NotFound, ProjectLocation, Root, V1Layout, locate_project
from weevr_cli.state import AppState

NO_PROJECT_MESSAGE = (
    "No weevr project here to migrate. Run 'weevr migrate' inside a weevr 1.x project "
    "folder, or pass the folder: weevr migrate path/to/project.weevr"
)


def resolve_target(path: Path | None, location: ProjectLocation) -> Path | tuple[str, str]:
    """The folder to migrate, or ``(message, code)`` when there is none.

    A folder given inside a weevr 1.x layout stands for the whole layout, as
    the current folder does when none is given; any other folder is taken as
    the project root.

    Args:
        path: The folder given on the command line, if any.
        location: The project the current folder belongs to.
    """
    if path is not None:
        if not path.is_dir():
            return f"Not a folder: {path}", "not_a_folder"
        folder = path.resolve()
        found = locate_project(folder)
        return found.path if isinstance(found, V1Layout) else folder
    if isinstance(location, V1Layout | Root):
        return location.path
    assert isinstance(location, NotFound)
    return NO_PROJECT_MESSAGE, "no_v1_project"


def run_migrate(
    target: Path, *, state: AppState, diff: bool = False, check: bool = False, force: bool = False
) -> int:
    """Migrate ``target`` in place (or preview it) and report; returns the exit code.

    Args:
        target: The project folder.
        state: Application state.
        diff: Print a unified diff and write nothing.
        check: Write nothing; exit 1 when anything would change.
        force: Write even when git couldn't undo it.
    """
    migration = plan_migration(target)
    preview = diff or check
    if not preview and migration.outputs and not force:
        refusal = guard(target)
        if refusal is not None:
            return fail(*refusal, state=state)
    if not preview:
        try:
            write_migration(migration)
        except WriteFailed as failed:
            return fail(_write_failed_message(failed), "write_failed", state=state)
    code = exit_code(migration)
    if check and migration.outputs:
        code = 1
    if state.json_mode:
        data = report_json(migration, written=not preview)
        if diff:
            data["diff"] = unified_diff(migration)
        data["exit_code"] = code
        print_json(data)
        return code
    if diff:
        state.console.out(unified_diff(migration), end="", highlight=False)
    render_report(migration, state.console, written=not preview)
    return code


def fail(message: str, code: str, *, state: AppState) -> int:
    """Report a refusal or usage problem; returns the exit code."""
    print_error(message, code, json_mode=state.json_mode, console=state.console)
    return 1


def _write_failed_message(failed: WriteFailed) -> str:
    reason = failed.error.strerror or str(failed.error)
    message = f"Couldn't write {failed.file}: {reason}. It is unchanged."
    if not failed.written:
        return f"{message} Nothing was written."
    files = ", ".join(failed.written)
    return (
        f"{message} Written before it: {files}. Fix the cause and run "
        "'weevr migrate' again; the written files are already weevr 2.0 and stay as they are."
    )
