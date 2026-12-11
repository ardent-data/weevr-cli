"""Implementation of the weevr init command."""

from __future__ import annotations

import uuid
from pathlib import Path

from weevr_cli.config import WEEVR_PROJECT_EXT
from weevr_cli.output import print_error, print_json
from weevr_cli.project import PROJECT_FILE, V1_PROJECT_MESSAGE, is_v1_layout
from weevr_cli.state import AppState
from weevr_cli.templates import (
    get_example_files,
    is_valid_project_name,
    render_cli_yaml,
    render_project_yaml,
    sanitise_project_name,
)


def _normalize_project_path(name: str) -> Path:
    """Resolve the project directory, appending .weevr to a named folder.

    Args:
        name: Project name or "." for the current directory.

    Returns:
        Resolved Path. "." is the current directory whatever it is called.
    """
    if name == ".":
        return Path.cwd()

    path = Path(name)
    if not path.name.endswith(WEEVR_PROJECT_EXT):
        path = Path(f"{name}{WEEVR_PROJECT_EXT}")
    return path


def init_project(
    name: str,
    *,
    examples: bool = False,
    interactive: bool = False,
    project_name: str | None = None,
    state: AppState,
) -> None:
    """Create a new weevr project.

    Creates a project directory (with the .weevr suffix by default) holding
    `weevr.yaml` and a `.weevr/cli.yaml` configuration file.

    Args:
        name: Project directory name, or "." for current directory.
        examples: Whether to include example files.
        interactive: Whether to run the interactive wizard.
        project_name: Project name; derived from the folder name when omitted.
        state: Application state with console and json_mode.
    """
    target = _normalize_project_path(name)

    def fail(message: str, code: str) -> SystemExit:
        print_error(message, code, json_mode=state.json_mode, console=state.console)
        return SystemExit(1)

    if is_v1_layout(target):
        raise fail(V1_PROJECT_MESSAGE, "v1_project")
    if (target / PROJECT_FILE).exists():
        raise fail(f"Project already exists: {PROJECT_FILE} found in {target}", "project_exists")

    default_name = sanitise_project_name(target.resolve().name)
    if project_name is not None and not is_valid_project_name(project_name):
        raise fail(
            f"Invalid project name '{project_name}': use letters, digits and underscores, "
            "starting with a letter, at most 100 characters.",
            "invalid_project_name",
        )

    # An existing cli.yaml holds the user's CLI settings: keep it as it is.
    cli_yaml_path = target / ".weevr" / "cli.yaml"
    keep_cli_yaml = cli_yaml_path.is_file()

    # Collect config from wizard or use template
    cli_yaml_content: str | None = None
    if interactive:
        resolved_name, cli_yaml_content = _run_wizard(
            state, project_name or default_name, ask_targets=not keep_cli_yaml
        )
    else:
        resolved_name = project_name or default_name
        if not keep_cli_yaml:
            cli_yaml_content = render_cli_yaml()

    files: dict[str, str] = {PROJECT_FILE: render_project_yaml(resolved_name, uuid.uuid4())}
    if cli_yaml_content is not None:
        files[".weevr/cli.yaml"] = cli_yaml_content
    if examples:
        files.update(get_example_files())

    # Create every folder before writing any file, so a folder that can't be
    # created leaves no half-made project behind.
    # On failure, files this run created are removed and files it overwrote
    # get their previous content back.
    previous: dict[Path, bytes | None] = {}
    try:
        for rel_path in files:
            (target / rel_path).parent.mkdir(parents=True, exist_ok=True)
        for rel_path, content in files.items():
            file_path = target / rel_path
            previous[file_path] = file_path.read_bytes() if file_path.is_file() else None
            file_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        for file_path, old in previous.items():
            if old is None:
                file_path.unlink(missing_ok=True)
            else:
                file_path.write_bytes(old)
        print_error(
            f"Failed to create project: {exc}",
            "filesystem_error",
            json_mode=state.json_mode,
            console=state.console,
        )
        raise SystemExit(1) from exc

    created_files = list(files)

    # Output
    display_name = target.name
    if state.json_mode:
        print_json({"created": display_name, "name": resolved_name, "files": created_files})
    else:
        state.console.print(f"[green]Created weevr project:[/green] {display_name}")
        state.console.print(f"  name: {resolved_name}")
        for f in created_files:
            state.console.print(f"  {f}")


def _run_wizard(
    state: AppState, default_name: str, *, ask_targets: bool = True
) -> tuple[str, str | None]:
    """Run interactive wizard to collect the project name and deploy targets.

    Args:
        state: Application state with console.
        default_name: Suggested project name.
        ask_targets: Whether to ask for deploy targets (False when the project
            already has a cli.yaml, which is kept).

    Returns:
        The project name, and the rendered cli.yaml content (None when targets
        weren't asked for).
    """
    from rich.prompt import Confirm, Prompt

    console = state.console
    targets: dict[str, dict[str, str]] = {}
    first_target: str | None = None

    console.print("\n[bold]weevr project setup[/bold]\n")

    while True:
        project_name = Prompt.ask("Project name", default=default_name, console=console)
        if is_valid_project_name(project_name):
            break
        console.print(
            "[red]Use letters, digits and underscores, starting with a letter "
            "(at most 100 characters).[/red]"
        )

    if not ask_targets:
        return project_name, None

    while True:
        target_name = Prompt.ask(
            "Target name", default="dev" if not targets else "prod", console=console
        )
        workspace_id = ""
        while not workspace_id.strip():
            workspace_id = Prompt.ask("Workspace ID", console=console)
        lakehouse_id = ""
        while not lakehouse_id.strip():
            lakehouse_id = Prompt.ask("Lakehouse ID", console=console)
        path_prefix = Prompt.ask("Path prefix (optional)", default="", console=console)

        target_config: dict[str, str] = {
            "workspace_id": workspace_id,
            "lakehouse_id": lakehouse_id,
        }
        if path_prefix:
            target_config["path_prefix"] = path_prefix

        targets[target_name] = target_config
        if first_target is None:
            first_target = target_name

        if not Confirm.ask("Add another target?", default=False, console=console):
            break

    default_target = first_target
    if len(targets) > 1:
        default_target = Prompt.ask(
            "Default target",
            choices=list(targets.keys()),
            default=first_target,
            console=console,
        )

    return project_name, render_cli_yaml(targets=targets, default_target=default_target)
