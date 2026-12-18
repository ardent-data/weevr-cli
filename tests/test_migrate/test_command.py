"""Tests for the weevr migrate command."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.helpers import make_v1_layout, write_weevr_yaml
from weevr_cli.cli import app
from weevr_cli.project import V1_PROJECT_MESSAGE

runner = CliRunner()

_V1_THREAD = 'type: thread\nconfig_version: "1.0"\nsources: {}\n'


def _v1_project(tmp_path: Path) -> Path:
    root = make_v1_layout(tmp_path / "sales.weevr")
    (root / "a.thread").write_text(_V1_THREAD, encoding="utf-8")
    return root


def test_migrates_the_v1_project_it_runs_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _v1_project(tmp_path)
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["migrate", "--force"], terminal_width=200)
    assert result.exit_code == 0, result.output
    assert (root / "a.thread").read_text() == 'kind: thread\nconfig_version: "2.0"\nsources: {}\n'
    assert "name: sales" in (root / "weevr.yaml").read_text()
    assert "1 files migrated" in result.output
    assert "weevr validate" in result.output


def test_path_argument_names_the_folder(tmp_path: Path) -> None:
    root = _v1_project(tmp_path)
    result = runner.invoke(app, ["migrate", str(root), "--force"])
    assert result.exit_code == 0, result.output
    assert (root / "weevr.yaml").exists()


def test_json_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _v1_project(tmp_path)
    (root / "flow.thread").write_text('{config_version: "1.0"}\n', encoding="utf-8")
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["--json", "migrate", "--force"])
    assert result.exit_code == 1
    data = json.loads(result.output)
    assert set(data) == {
        "project",
        "written",
        "files",
        "created",
        "rewrites",
        "issues",
        "exit_code",
    }
    assert data["project"] == "sales.weevr"
    assert data["written"] is True
    assert data["created"] == ["weevr.yaml"]
    assert data["exit_code"] == 1
    files = {f["file"]: f for f in data["files"]}
    assert files["a.thread"] == {"file": "a.thread", "status": "migrated", "rules": [1, 2, 3]}
    assert files["flow.thread"]["status"] == "left_v1"
    assert [(i["code"], i["file"]) for i in data["issues"]] == [("CLI201", "flow.thread")]
    # The files that could be migrated are still written.
    assert (root / "a.thread").read_text().startswith("kind: thread")
    assert (root / "flow.thread").read_text() == '{config_version: "1.0"}\n'


def test_nothing_to_migrate_in_a_v2_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "proj"
    write_weevr_yaml(root)
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["migrate"])
    assert result.exit_code == 0
    assert "Nothing to migrate" in result.output


def test_outside_any_project_asks_for_a_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", "migrate"])
    assert result.exit_code == 1
    assert json.loads(result.stderr)["code"] == "no_v1_project"


def test_path_must_be_a_folder(tmp_path: Path) -> None:
    file = tmp_path / "a.thread"
    file.write_text(_V1_THREAD, encoding="utf-8")
    result = runner.invoke(app, ["--json", "migrate", str(file)])
    assert result.exit_code == 1
    assert json.loads(result.stderr)["code"] == "not_a_folder"


def test_v1_project_message_points_at_migrate() -> None:
    assert "weevr migrate" in V1_PROJECT_MESSAGE
    assert "later" not in V1_PROJECT_MESSAGE
