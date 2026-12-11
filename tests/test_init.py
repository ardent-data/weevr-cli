import json
import stat
import uuid
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from weevr_cli.cli import app

runner = CliRunner()


def _project_doc(folder: Path) -> dict[str, str]:
    return yaml.safe_load((folder / "weevr.yaml").read_text())


def _make_v1(folder: Path) -> Path:
    (folder / ".weevr").mkdir(parents=True)
    (folder / ".weevr" / "cli.yaml").write_text(
        yaml.dump({"targets": {"dev": {"workspace_id": "ws", "lakehouse_id": "lh"}}})
    )
    return folder


def test_init_creates_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init", "my-project"])
    assert result.exit_code == 0

    project = tmp_path / "my-project.weevr"
    assert project.is_dir()
    assert (project / ".weevr" / "cli.yaml").is_file()


def test_init_auto_appends_weevr_suffix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init", "my-project"])
    assert result.exit_code == 0
    assert (tmp_path / "my-project.weevr").is_dir()
    assert not (tmp_path / "my-project").exists()


def test_init_explicit_weevr_suffix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init", "my-project.weevr"])
    assert result.exit_code == 0
    assert (tmp_path / "my-project.weevr").is_dir()
    assert not (tmp_path / "my-project.weevr.weevr").exists()


def test_init_dot_in_weevr_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "my-project.weevr"
    project.mkdir()
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["init", "."])
    assert result.exit_code == 0
    assert (project / ".weevr" / "cli.yaml").is_file()


def test_init_dot_in_any_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "plain-folder"
    folder.mkdir()
    monkeypatch.chdir(folder)
    result = runner.invoke(app, ["init", "."])
    assert result.exit_code == 0
    assert (folder / "weevr.yaml").is_file()
    assert (folder / ".weevr" / "cli.yaml").is_file()
    assert _project_doc(folder)["name"] == "plain_folder"


def test_init_dot_in_v1_folder_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _make_v1(tmp_path / "old.weevr")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "init", "."])
    assert result.exit_code == 1
    assert "v1_project" in result.output + (result.stderr or "")
    assert not (project / "weevr.yaml").exists()


def test_init_existing_project_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    project = tmp_path / "my-project.weevr"
    project.mkdir()
    (project / "weevr.yaml").write_text("kind: project\n")

    result = runner.invoke(app, ["--json", "init", "my-project"])
    assert result.exit_code == 1
    assert "project_exists" in result.output + (result.stderr or "")
    assert not (project / ".weevr").exists()


def test_init_in_v1_folder_by_name_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    project = _make_v1(tmp_path / "old.weevr")
    result = runner.invoke(app, ["--json", "init", "old"])
    assert result.exit_code == 1
    assert "v1_project" in result.output + (result.stderr or "")
    assert not (project / "weevr.yaml").exists()


def test_init_inside_v1_tree_succeeds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    v1 = _make_v1(tmp_path / "old.weevr")
    monkeypatch.chdir(v1)
    result = runner.invoke(app, ["init", "child"])
    assert result.exit_code == 0
    assert (v1 / "child.weevr" / "weevr.yaml").is_file()


def test_init_inside_another_project_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert runner.invoke(app, ["init", "outer"]).exit_code == 0
    monkeypatch.chdir(tmp_path / "outer.weevr")
    result = runner.invoke(app, ["init", "inner"])
    assert result.exit_code == 0
    assert (tmp_path / "outer.weevr" / "inner.weevr" / "weevr.yaml").is_file()


def test_init_writes_loadable_weevr_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from weevr.config import load_config

    monkeypatch.chdir(tmp_path)
    assert runner.invoke(app, ["init", "demo"]).exit_code == 0
    project = tmp_path / "demo.weevr"
    doc = _project_doc(project)
    assert doc["kind"] == "project"
    assert doc["config_version"] == "2.0"
    assert doc["name"] == "demo"
    assert str(uuid.UUID(doc["id"])) == doc["id"]
    assert "requires_weevr" not in doc
    assert (project / ".weevr" / "cli.yaml").is_file()
    load_config(project / "weevr.yaml")


def test_init_name_is_sanitised(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner.invoke(app, ["init", "2025-sales"])
    assert _project_doc(tmp_path / "2025-sales.weevr")["name"] == "p_2025_sales"


def test_init_project_name_option(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init", "demo", "--project-name", "Custom_1"])
    assert result.exit_code == 0
    assert _project_doc(tmp_path / "demo.weevr")["name"] == "Custom_1"


@pytest.mark.parametrize("bad", ["1abc", "has-dash", "", "x" * 101])
def test_init_invalid_project_name(
    bad: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", "init", "demo", "--project-name", bad])
    assert result.exit_code == 1
    assert "invalid_project_name" in result.output + (result.stderr or "")
    assert not (tmp_path / "demo.weevr").exists()


def test_init_output_lists_files_and_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", "init", "my-project"])
    data = json.loads(result.output)
    assert data["name"] == "my_project"
    assert "weevr.yaml" in data["files"]
    assert ".weevr/cli.yaml" in data["files"]

    result = runner.invoke(app, ["init", "other-one"])
    assert "weevr.yaml" in result.output
    assert "other_one" in result.output


def test_init_interactive_asks_for_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    # Invalid name first, then a valid one.
    user_input = "bad-name\nchosen\ndev\nws\nlh\n\nn\n"
    result = runner.invoke(app, ["init", "my-project", "-i"], input=user_input)
    assert result.exit_code == 0
    assert _project_doc(tmp_path / "my-project.weevr")["name"] == "chosen"


def test_init_interactive_name_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init", "my-project", "-i"], input="\ndev\nws\nlh\n\nn\n")
    assert result.exit_code == 0
    assert _project_doc(tmp_path / "my-project.weevr")["name"] == "my_project"


def test_init_creates_missing_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init", "brand-new"])
    assert result.exit_code == 0
    assert (tmp_path / "brand-new.weevr" / ".weevr" / "cli.yaml").is_file()


def test_init_cli_yaml_content(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner.invoke(app, ["init", "my-project"])
    content = (tmp_path / "my-project.weevr" / ".weevr" / "cli.yaml").read_text()
    assert "#" in content
    assert "targets" in content.lower()
    assert "schema" not in content.lower()


def test_init_json_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", "init", "my-project"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["created"] == "my-project.weevr"
    assert ".weevr/cli.yaml" in data["files"]


def test_init_with_examples(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["init", "my-project", "--examples"])
    assert result.exit_code == 0

    project = tmp_path / "my-project.weevr"
    thread_files = list(project.rglob("*.thread"))
    weave_files = list(project.rglob("*.weave"))
    loom_files = list(project.rglob("*.loom"))
    assert len(thread_files) >= 1
    assert len(weave_files) >= 1
    assert len(loom_files) >= 1


def test_init_examples_content(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner.invoke(app, ["init", "my-project", "--examples"])

    project = tmp_path / "my-project.weevr"
    for thread_file in project.rglob("*.thread"):
        content = thread_file.read_text()
        assert "config_version" in content
        assert "sources:" in content


def test_init_examples_cross_reference(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner.invoke(app, ["init", "my-project", "--examples"])

    project = tmp_path / "my-project.weevr"
    loom_files = list(project.rglob("*.loom"))
    weave_files = list(project.rglob("*.weave"))
    thread_files = list(project.rglob("*.thread"))

    weave_content = weave_files[0].read_text()
    thread_path = str(thread_files[0].relative_to(project))
    assert thread_path in weave_content

    loom_content = loom_files[0].read_text()
    weave_path = str(weave_files[0].relative_to(project))
    assert weave_path in loom_content


def test_init_examples_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", "init", "my-project", "--examples"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "files" in data
    assert len(data["files"]) > 1
    assert any(f.endswith(".thread") for f in data["files"])


def test_init_interactive_basic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    user_input = "\ndev\nws-123\nlh-456\nweevr/proj\nn\n"
    result = runner.invoke(app, ["init", "my-project", "--interactive"], input=user_input)
    assert result.exit_code == 0

    config_path = tmp_path / "my-project.weevr" / ".weevr" / "cli.yaml"
    content = config_path.read_text()
    assert "ws-123" in content
    assert "lh-456" in content


def test_init_interactive_multiple_targets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    user_input = "\ndev\nws-dev\nlh-dev\n\ny\nprod\nws-prod\nlh-prod\n\nn\ndev\n"
    result = runner.invoke(app, ["init", "my-project", "--interactive"], input=user_input)
    assert result.exit_code == 0

    config_path = tmp_path / "my-project.weevr" / ".weevr" / "cli.yaml"
    content = config_path.read_text()
    assert "ws-dev" in content
    assert "ws-prod" in content


def test_init_interactive_json_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    user_input = "\ndev\nws-123\nlh-456\n\nn\n"
    result = runner.invoke(app, ["--json", "init", "my-project", "--interactive"], input=user_input)
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["created"] == "my-project.weevr"


def test_init_filesystem_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    readonly = tmp_path / "readonly"
    readonly.mkdir()
    readonly.chmod(stat.S_IRUSR | stat.S_IXUSR)

    result = runner.invoke(app, ["init", "readonly/subdir"])
    readonly.chmod(stat.S_IRWXU)

    assert result.exit_code == 1
    assert "filesystem_error" in result.output or "error" in result.output.lower()


def test_init_keeps_existing_cli_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "plain"
    (folder / ".weevr").mkdir(parents=True)
    existing = "targets:\n  dev:\n    workspace_id: keep-me\n"
    (folder / ".weevr" / "cli.yaml").write_text(existing)
    monkeypatch.chdir(folder)

    result = runner.invoke(app, ["--json", "init", "."])

    assert result.exit_code == 0
    assert (folder / ".weevr" / "cli.yaml").read_text() == existing
    assert (folder / "weevr.yaml").is_file()
    assert json.loads(result.output)["files"] == ["weevr.yaml"]


def test_init_interactive_keeps_existing_cli_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "plain"
    (folder / ".weevr").mkdir(parents=True)
    existing = "targets:\n  dev:\n    workspace_id: keep-me\n"
    (folder / ".weevr" / "cli.yaml").write_text(existing)
    monkeypatch.chdir(folder)

    # Only the project name is asked for; no target prompts follow.
    result = runner.invoke(app, ["init", ".", "-i"], input="chosen\n")

    assert result.exit_code == 0
    assert (folder / ".weevr" / "cli.yaml").read_text() == existing
    assert _project_doc(folder)["name"] == "chosen"


def test_init_write_failure_leaves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "blocked"
    folder.mkdir()
    (folder / ".weevr").write_text("a file where the folder should be")
    monkeypatch.chdir(folder)

    result = runner.invoke(app, ["--json", "init", "."])

    assert result.exit_code == 1
    assert "filesystem_error" in result.output
    assert not (folder / "weevr.yaml").exists()


def test_init_example_write_failure_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "ex"
    folder.mkdir()
    (folder / "staging").write_text("a file where the examples folder should be")
    monkeypatch.chdir(folder)

    result = runner.invoke(app, ["--json", "init", ".", "--examples"])

    assert result.exit_code == 1
    assert "filesystem_error" in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)


def test_init_failure_keeps_files_that_existed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "ex"
    folder.mkdir()
    (folder / "staging").mkdir()
    (folder / "staging" / "stg_customers.thread").write_text("mine\n")
    monkeypatch.chdir(folder)

    real_write_text = Path.write_text

    def failing_write_text(self: Path, *args: object, **kwargs: object) -> int:
        if self.name == "daily.loom":
            raise OSError("disk full")
        return real_write_text(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "write_text", failing_write_text)
    result = runner.invoke(app, ["--json", "init", ".", "--examples"])

    assert result.exit_code == 1
    assert "filesystem_error" in result.output
    assert (folder / "staging" / "stg_customers.thread").read_text() == "mine\n"
    assert not (folder / "weevr.yaml").exists()
