"""Main CLI application."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path

import typer

from weevr_cli import __version__
from weevr_cli.commands.plugins_cmd import plugins_app
from weevr_cli.config import ConfigError, load_config
from weevr_cli.output import create_console, print_error, print_json
from weevr_cli.plugins.discovery import discover_and_mount_plugins
from weevr_cli.project import NotFound, Root, V1Layout, locate_project, project_error
from weevr_cli.state import AppState

app = typer.Typer(
    name="weevr",
    help="CLI for managing weevr projects — scaffolding, validation, and deployment.",
    no_args_is_help=True,
)


def _version_callback(ctx: typer.Context, value: bool) -> None:
    """Print version and exit."""
    if not value:
        return
    try:
        core_version = package_version("weevr-core")
    except PackageNotFoundError:
        core_version = "not installed"
    json_mode = ctx.params.get("json", False)
    if json_mode:
        print_json({"version": __version__, "weevr_core_version": core_version})
    else:
        typer.echo(f"weevr-cli {__version__} (weevr-core {core_version})")
    raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    json: bool = typer.Option(
        False,
        "--json",
        help="Output in JSON format for machine consumption.",
        is_eager=True,
    ),
    version: bool | None = typer.Option(
        None,
        "--version",
        "-v",
        help="Show version and exit.",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    """Weevr CLI — manage weevr projects from your terminal."""
    console = create_console(json_mode=json)

    # Runs before every command, so nothing here may fail: problems are kept on
    # the state and reported by the commands that need a project.
    project = locate_project()
    config = None
    config_error: ConfigError | None = None
    if isinstance(project, Root):
        config_path = project.path / ".weevr" / "cli.yaml"
        if config_path.is_file():
            try:
                config = load_config(config_path)
            except ConfigError as exc:
                config_error = exc

    ctx.obj = AppState(
        console=console,
        config=config,
        json_mode=json,
        config_error=config_error,
        project=project,
    )


def _project_error_exit(state: AppState, location: V1Layout | NotFound) -> typer.Exit:
    """Report why there is no usable project and return the exit to raise."""
    message, code = project_error(location)
    print_error(message, code, json_mode=state.json_mode, console=state.console)
    return typer.Exit(code=1)


def require_project(ctx: typer.Context) -> Path:
    """Get the project root, failing outside a weevr 2.0 project.

    Args:
        ctx: Typer context with AppState in obj.

    Returns:
        The project root (the folder holding weevr.yaml).

    Raises:
        typer.Exit: In a weevr 1.x layout (v1_project) or with no project
            (config_not_found).
    """
    state: AppState = ctx.obj
    if isinstance(state.project, Root):
        return state.project.path
    raise _project_error_exit(state, state.project)


def require_project_state(ctx: typer.Context) -> AppState:
    """Get AppState for a command that needs a project but not a cli.yaml.

    Args:
        ctx: Typer context with AppState in obj.

    Returns:
        The AppState; its config is None when the project has no cli.yaml.

    Raises:
        typer.Exit: Outside a project, or when cli.yaml exists but is malformed.
    """
    require_project(ctx)
    state: AppState = ctx.obj
    if state.config_error is not None:
        print_error(
            str(state.config_error),
            state.config_error.code,
            json_mode=state.json_mode,
            console=state.console,
        )
        raise typer.Exit(code=1)
    return state


@app.command()
def init(
    ctx: typer.Context,
    name: str = typer.Argument(".", help="Project name or directory."),
    examples: bool = typer.Option(False, "--examples", help="Include example files."),
    interactive: bool = typer.Option(False, "--interactive", "-i", help="Interactive wizard."),
    project_name: str | None = typer.Option(
        None, "--project-name", help="Project name written to weevr.yaml."
    ),
) -> None:
    """Create a new weevr project."""
    from weevr_cli.commands.init import init_project

    state: AppState = ctx.obj
    try:
        init_project(
            name,
            examples=examples,
            interactive=interactive,
            project_name=project_name,
            state=state,
        )
    except SystemExit as exc:
        raise typer.Exit(code=int(exc.code) if exc.code is not None else 1) from exc


@app.command()
def new(
    ctx: typer.Context,
    file_type: str = typer.Argument(..., help="File type: thread, weave, loom, or warp."),
    name: str = typer.Argument(..., help="Name for the new file."),
    force: bool = typer.Option(False, "--force", help="Overwrite existing file."),
) -> None:
    """Generate a new thread, weave, loom, or warp file from a template."""
    from weevr_cli.commands.new import new_file

    state: AppState = ctx.obj
    try:
        new_file(file_type, name, force=force, state=state)
    except SystemExit as exc:
        raise typer.Exit(code=int(exc.code) if exc.code is not None else 1) from exc


@app.command()
def validate(
    ctx: typer.Context,
    path: str | None = typer.Argument(None, help="File or directory to validate."),
    strict: bool = typer.Option(False, "--strict", help="Treat warnings as errors."),
    param: list[str] = typer.Option(  # noqa: B008
        [],
        "--param",
        metavar="NAME=VALUE",
        help="Value for a param (repeatable). Params with no value get a placeholder.",
    ),
) -> None:
    """Validate project files against schemas and check reference integrity."""
    from weevr_cli.commands.validate import run_validate
    from weevr_cli.validation.params import parse_param_args

    try:
        params = parse_param_args(param)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--param") from exc
    state: AppState = ctx.obj
    # A file or folder named explicitly can be validated outside any project.
    if path is None:
        project_root: Path | None = require_project(ctx)
    elif isinstance(state.project, V1Layout):
        raise _project_error_exit(state, state.project)
    else:
        project_root = state.project.path if isinstance(state.project, Root) else None
    try:
        run_validate(path, strict=strict, state=state, project_root=project_root, params=params)
    except SystemExit as exc:
        raise typer.Exit(code=int(exc.code) if exc.code is not None else 1) from exc


@app.command()
def deploy(
    ctx: typer.Context,
    paths: list[str] | None = typer.Argument(  # noqa: B008
        None, help="Specific files to deploy."
    ),
    target: str = typer.Option("", "--target", "-t", help="Named deploy target."),
    workspace_id: str | None = typer.Option(None, "--workspace-id", help="Override workspace."),
    lakehouse_id: str | None = typer.Option(
        None, "--lakehouse-id", help="Override lakehouse GUID."
    ),
    lakehouse_name: str | None = typer.Option(
        None,
        "--lakehouse-name",
        help="Override lakehouse friendly name (mutually exclusive with --lakehouse-id).",
    ),
    path_prefix: str | None = typer.Option(None, "--path-prefix", help="Override path prefix."),
    full: bool = typer.Option(False, "--full", help="Full overwrite instead of smart sync."),
    clean: bool = typer.Option(False, "--clean", help="Remove remote files not present locally."),
    clean_all: bool = typer.Option(False, "--all", help="With --clean, remove all remote files."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would change."),
    skip_validation: bool = typer.Option(
        False, "--skip-validation", help="Skip pre-deploy validation."
    ),
    strict_validation: bool = typer.Option(
        False, "--strict-validation", help="Block deploy on validation warnings."
    ),
    force: bool = typer.Option(False, "--force", help="Skip confirmation prompts."),
) -> None:
    """Deploy project files to a Fabric Lakehouse."""
    from weevr_cli.commands.deploy import run_deploy

    state = require_project_state(ctx)
    project_root = require_project(ctx)
    try:
        run_deploy(
            paths=paths,
            target_name=target,
            workspace_id=workspace_id,
            lakehouse_id=lakehouse_id,
            lakehouse_name=lakehouse_name,
            path_prefix=path_prefix,
            full=full,
            clean=clean,
            clean_all=clean_all and clean,
            dry_run=dry_run,
            skip_validation=skip_validation,
            strict_validation=strict_validation,
            force=force,
            project_root=project_root,
            state=state,
        )
    except SystemExit as exc:
        raise typer.Exit(code=int(exc.code) if exc.code is not None else 1) from exc


@app.command()
def status(
    ctx: typer.Context,
    target: str = typer.Option("", "--target", "-t", help="Named deploy target."),
    workspace_id: str | None = typer.Option(None, "--workspace-id", help="Override workspace."),
    lakehouse_id: str | None = typer.Option(
        None, "--lakehouse-id", help="Override lakehouse GUID."
    ),
    lakehouse_name: str | None = typer.Option(
        None,
        "--lakehouse-name",
        help="Override lakehouse friendly name (mutually exclusive with --lakehouse-id).",
    ),
    path_prefix: str | None = typer.Option(None, "--path-prefix", help="Override path prefix."),
    exit_code: bool = typer.Option(False, "--exit-code", help="Exit 1 if differences exist."),
    verbose: bool = typer.Option(False, "--verbose", help="Show all files including non-weevr."),
) -> None:
    """Show diff between local files and deployed state."""
    from weevr_cli.commands.status import run_status

    state = require_project_state(ctx)
    project_root = require_project(ctx)
    try:
        run_status(
            target_name=target,
            workspace_id=workspace_id,
            lakehouse_id=lakehouse_id,
            lakehouse_name=lakehouse_name,
            path_prefix=path_prefix,
            exit_code=exit_code,
            verbose=verbose,
            project_root=project_root,
            state=state,
        )
    except SystemExit as exc:
        raise typer.Exit(code=int(exc.code) if exc.code is not None else 1) from exc


@app.command(name="list")
def list_cmd(
    ctx: typer.Context,
    format: str = typer.Option(
        "tree", "--format", "-f", help="Output format: tree, table, dag, or params."
    ),
) -> None:
    """Display project structure and dependency relationships."""
    from weevr_cli.commands.list_cmd import run_list

    project_root = require_project(ctx)
    state: AppState = ctx.obj
    try:
        run_list(format=format, project_root=project_root, state=state)
    except SystemExit as exc:
        raise typer.Exit(code=int(exc.code) if exc.code is not None else 1) from exc


@app.command(name="migrate")
def migrate_cmd(
    ctx: typer.Context,
    path: Path | None = typer.Argument(  # noqa: B008
        None,
        help="The weevr 1.x project folder. Default: the one the current folder is in.",
        show_default=False,
    ),
    diff: bool = typer.Option(False, "--diff", help="Show the changes as a diff; write nothing."),
    check: bool = typer.Option(
        False, "--check", help="Write nothing; exit 1 if anything would change."
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="Write even if the folder has uncommitted changes or isn't in git.",
    ),
) -> None:
    """Convert a weevr 1.x project to weevr 2.0, in place.

    Refuses to write unless git could undo it (a clean git work tree), or with --force.
    """
    from weevr_cli.commands.migrate import fail, resolve_target, run_migrate

    state: AppState = ctx.obj
    target = resolve_target(path, state.project)
    if isinstance(target, tuple):
        raise typer.Exit(code=fail(*target, state=state))
    raise typer.Exit(code=run_migrate(target, state=state, diff=diff, check=check, force=force))


app.add_typer(plugins_app, name="plugins")
discover_and_mount_plugins(app)
