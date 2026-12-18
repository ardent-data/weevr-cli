"""Implementation of the weevr migrate command."""

from __future__ import annotations

from pathlib import Path

from weevr_cli.migrate.project import plan_migration, write_migration
from weevr_cli.migrate.report import exit_code, render_report, report_json
from weevr_cli.output import print_error, print_json
from weevr_cli.project import NotFound, ProjectLocation, Root, V1Layout
from weevr_cli.state import AppState

NO_PROJECT_MESSAGE = (
    "No weevr project here to migrate. Run 'weevr migrate' inside a weevr 1.x project "
    "folder, or pass the folder: weevr migrate path/to/project.weevr"
)


def resolve_target(path: Path | None, location: ProjectLocation) -> Path | tuple[str, str]:
    """The folder to migrate, or ``(message, code)`` when there is none.

    Args:
        path: The folder given on the command line, if any.
        location: The project the current folder belongs to.
    """
    if path is not None:
        if not path.is_dir():
            return f"Not a folder: {path}", "not_a_folder"
        return path.resolve()
    if isinstance(location, V1Layout | Root):
        return location.path
    assert isinstance(location, NotFound)
    return NO_PROJECT_MESSAGE, "no_v1_project"


def run_migrate(target: Path, *, state: AppState) -> int:
    """Migrate ``target`` in place and report; returns the exit code."""
    migration = plan_migration(target)
    write_migration(migration)
    if state.json_mode:
        print_json(report_json(migration, written=True))
    else:
        render_report(migration, state.console, written=True)
    return exit_code(migration)


def fail(message: str, code: str, *, state: AppState) -> int:
    """Report a refusal or usage problem; returns the exit code."""
    print_error(message, code, json_mode=state.json_mode, console=state.console)
    return 1
