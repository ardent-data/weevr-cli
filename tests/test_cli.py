import json
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml
from click.testing import Result
from typer.testing import CliRunner

from tests.helpers import make_v1_layout, write_weevr_yaml
from weevr_cli import __version__
from weevr_cli.cli import app

runner = CliRunner()


def test_version_flag() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == (
        f"weevr-cli {__version__} (weevr-core {version('weevr-core')})"
    )


def test_version_json() -> None:
    result = runner.invoke(app, ["--json", "--version"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["version"] == __version__
    assert data["weevr_core_version"] == version("weevr-core")


def test_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "weevr" in result.output.lower()


def test_init_help() -> None:
    result = runner.invoke(app, ["init", "--help"])
    assert result.exit_code == 0
    assert "project" in result.output.lower()


def test_validate_help() -> None:
    result = runner.invoke(app, ["validate", "--help"])
    assert result.exit_code == 0


def test_deploy_help() -> None:
    result = runner.invoke(app, ["deploy", "--help"])
    assert result.exit_code == 0


def test_no_args_shows_help() -> None:
    result = runner.invoke(app, [])
    assert "Usage" in result.output or "usage" in result.output.lower()


def test_json_flag_available() -> None:
    result = runner.invoke(app, ["--json", "--help"])
    assert result.exit_code == 0


def test_validate_no_files_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 1


def test_validate_no_files_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_weevr_yaml(tmp_path)
    (tmp_path / "empty").mkdir()
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", "validate", "empty"])
    assert result.exit_code == 1
    combined = result.output + (result.stderr or "")
    assert "no_files_found" in combined


def test_appstate_in_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init", "test-proj"])
    assert result.exit_code == 0


def test_config_loaded_when_present(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "test.weevr"
    write_weevr_yaml(project)
    weevr_dir = project / ".weevr"
    weevr_dir.mkdir()
    (weevr_dir / "cli.yaml").write_text(
        yaml.dump(
            {
                "targets": {
                    "dev": {
                        "workspace_id": "ws-111",
                        "lakehouse_id": "lh-222",
                    },
                },
            }
        )
    )
    monkeypatch.chdir(project)
    # deploy still requires config — verify it loads without config_not_found
    result = runner.invoke(app, ["deploy"])
    assert "config_not_found" not in result.output


def test_validate_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "test.weevr"
    write_weevr_yaml(project)
    (project / ".weevr").mkdir()
    thread = project / "staging" / "stg.thread"
    thread.parent.mkdir()
    thread.write_text(
        'kind: thread\nconfig_version: "2.0"\n'
        "sources:\n  raw:\n    type: csv\n    path: Files/raw.csv\n"
        "target:\n  path: Tables/raw\n"
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0


def test_schema_command_is_removed() -> None:
    result = runner.invoke(app, ["schema", "version"])
    assert result.exit_code != 0
    assert "No such command" in result.output


def test_plugins_subcommand_exists() -> None:
    result = runner.invoke(app, ["plugins", "--help"])
    assert result.exit_code == 0
    assert "list" in result.output.lower()
    assert "info" in result.output.lower()


def test_plugins_list_runs() -> None:
    result = runner.invoke(app, ["plugins", "list"])
    assert result.exit_code == 0


def test_help_shows_plugins() -> None:
    result = runner.invoke(app, ["--help"])
    assert "plugins" in result.output.lower()


def _error_code(result: Result) -> str | None:
    """Return the code of the JSON error a command wrote to stderr, if any."""
    for line in reversed(result.stderr.splitlines()):
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "code" in data:
            return data["code"]
    return None


_ROOT_COMMANDS = [["validate"], ["list"], ["status"], ["deploy", "--force"]]


@pytest.mark.parametrize("args", _ROOT_COMMANDS, ids=lambda a: a[0])
def test_v1_layout_stops_root_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    project = make_v1_layout(tmp_path / "old.weevr")
    (project / "staging").mkdir()
    monkeypatch.chdir(project / "staging")
    result = runner.invoke(app, ["--json", *args])
    assert result.exit_code == 1
    assert _error_code(result) == "v1_project"


def test_v1_layout_stops_validate_with_explicit_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_v1_layout(tmp_path / "old.weevr")
    (project / "stg.thread").write_text("name: stg\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate", "stg.thread"])
    assert result.exit_code == 1
    assert _error_code(result) == "v1_project"


@pytest.mark.parametrize("args", _ROOT_COMMANDS, ids=lambda a: a[0])
def test_no_project_stops_root_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", *args])
    assert result.exit_code == 1
    assert _error_code(result) == "config_not_found"


def test_validate_file_outside_any_project_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "stg.thread").write_text("name: stg\n")
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", "validate", "stg.thread"])
    assert _error_code(result) is None
    assert json.loads(result.stdout)["files_checked"] == 1


@pytest.mark.parametrize("folder", ["plain", "named.weevr"])
def test_list_works_without_cli_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str
) -> None:
    project = tmp_path / folder
    write_weevr_yaml(project)
    (project / "stg.thread").write_text("name: stg\n")
    (project / "sub").mkdir()
    monkeypatch.chdir(project / "sub")
    result = runner.invoke(app, ["--json", "list"])
    assert result.exit_code == 0
    assert "stg.thread" in result.stdout


def test_validate_works_without_cli_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "plain"
    write_weevr_yaml(project)
    (project / "stg.thread").write_text("name: stg\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    assert _error_code(result) is None
    # weevr.yaml and stg.thread
    assert json.loads(result.stdout)["files_checked"] == 2


def _make_layout(kind: str, tmp_path: Path) -> Path:
    if kind == "v1":
        return make_v1_layout(tmp_path / "old.weevr")
    return tmp_path


@pytest.mark.parametrize("kind", ["v1", "none"])
@pytest.mark.parametrize(
    "args",
    [["--version"], ["init", "fresh"], ["new", "thread", "stg"], ["plugins", "list"]],
    ids=lambda a: a[0].lstrip("-"),
)
def test_commands_without_a_root_still_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, args: list[str]
) -> None:
    monkeypatch.chdir(_make_layout(kind, tmp_path))
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
