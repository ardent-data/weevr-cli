"""Tests for the git guard migrate runs before writing in place."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.helpers import make_v1_layout
from weevr_cli.cli import app
from weevr_cli.migrate.git_guard import guard

runner = CliRunner()
_V1_THREAD = 'config_version: "1.0"\nsources: {}\n'


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=dev@example.com", "-c", "user.name=dev", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def _committed_project(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    root = make_v1_layout(tmp_path / "sales.weevr")
    (root / "a.thread").write_text(_V1_THREAD, encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "v1")
    return root


def test_clean_work_tree_passes(tmp_path: Path) -> None:
    assert guard(_committed_project(tmp_path)) is None


def test_uncommitted_change_is_refused(tmp_path: Path) -> None:
    root = _committed_project(tmp_path)
    (root / "a.thread").write_text(_V1_THREAD + "# edit\n", encoding="utf-8")
    refusal = guard(root)
    assert refusal is not None
    assert refusal[1] == "uncommitted_changes"
    assert "a.thread" in refusal[0]


def test_untracked_file_is_refused(tmp_path: Path) -> None:
    root = _committed_project(tmp_path)
    (root / "new.thread").write_text(_V1_THREAD, encoding="utf-8")
    refusal = guard(root)
    assert refusal is not None and refusal[1] == "uncommitted_changes"


def test_staged_rename_lists_the_new_path(tmp_path: Path) -> None:
    root = _committed_project(tmp_path)
    _git(root, "mv", "a.thread", "b.thread")

    refusal = guard(root)

    assert refusal is not None
    assert "sales.weevr/b.thread" in refusal[0]
    assert "->" not in refusal[0]


def test_non_ascii_path_is_listed_as_written(tmp_path: Path) -> None:
    root = _committed_project(tmp_path)
    (root / "café.thread").write_text(_V1_THREAD, encoding="utf-8")

    refusal = guard(root)

    assert refusal is not None
    assert "sales.weevr/café.thread" in refusal[0]
    assert '"' not in refusal[0]


def test_changes_outside_the_folder_do_not_count(tmp_path: Path) -> None:
    root = _committed_project(tmp_path)
    (tmp_path / "other.txt").write_text("x", encoding="utf-8")
    assert guard(root) is None


def test_folder_outside_git_is_refused(tmp_path: Path) -> None:
    root = make_v1_layout(tmp_path / "sales.weevr")
    refusal = guard(root)
    assert refusal is not None and refusal[1] == "not_in_git"


def test_missing_git_is_treated_as_outside_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr("weevr_cli.migrate.git_guard.subprocess.run", missing)
    refusal = guard(tmp_path)
    assert refusal is not None and refusal[1] == "not_in_git"


def test_command_refuses_then_force_writes(tmp_path: Path) -> None:
    root = make_v1_layout(tmp_path / "sales.weevr")
    (root / "a.thread").write_text(_V1_THREAD, encoding="utf-8")
    refused = runner.invoke(app, ["--json", "migrate", str(root)])
    assert refused.exit_code == 1
    assert json.loads(refused.stderr)["code"] == "not_in_git"
    assert (root / "a.thread").read_text() == _V1_THREAD
    assert not (root / "weevr.yaml").exists()
    forced = runner.invoke(app, ["migrate", str(root), "--force"])
    assert forced.exit_code == 0, forced.output
    assert (root / "weevr.yaml").exists()


def test_command_writes_in_a_clean_repository(tmp_path: Path) -> None:
    root = _committed_project(tmp_path)
    result = runner.invoke(app, ["migrate", str(root)])
    assert result.exit_code == 0, result.output
    assert (root / "a.thread").read_text().startswith("kind: thread")


def test_diff_writes_nothing_and_needs_no_force(tmp_path: Path) -> None:
    root = make_v1_layout(tmp_path / "sales.weevr")
    (root / "a.thread").write_text(_V1_THREAD, encoding="utf-8")
    result = runner.invoke(app, ["migrate", str(root), "--diff"], terminal_width=200)
    assert result.exit_code == 0, result.output
    assert "--- a/a.thread" in result.output
    assert "+++ b/a.thread" in result.output
    assert "+kind: thread" in result.output
    assert '-config_version: "1.0"' in result.output
    assert "+++ b/weevr.yaml" in result.output
    assert "Would migrate" in result.output
    assert (root / "a.thread").read_text() == _V1_THREAD
    assert not (root / "weevr.yaml").exists()


def test_diff_in_json(tmp_path: Path) -> None:
    root = make_v1_layout(tmp_path / "sales.weevr")
    (root / "a.thread").write_text(_V1_THREAD, encoding="utf-8")
    data = json.loads(runner.invoke(app, ["--json", "migrate", str(root), "--diff"]).output)
    assert data["written"] is False
    assert "+kind: thread" in data["diff"]


def test_check_fails_while_anything_would_change(tmp_path: Path) -> None:
    root = make_v1_layout(tmp_path / "sales.weevr")
    (root / "a.thread").write_text(_V1_THREAD, encoding="utf-8")
    result = runner.invoke(app, ["migrate", str(root), "--check"])
    assert result.exit_code == 1
    assert not (root / "weevr.yaml").exists()
    assert runner.invoke(app, ["migrate", str(root), "--force"]).exit_code == 0
    assert runner.invoke(app, ["migrate", str(root), "--check"]).exit_code == 0
