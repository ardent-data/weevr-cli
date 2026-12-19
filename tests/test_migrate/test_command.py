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


def test_path_inside_a_v1_layout_migrates_the_layout(tmp_path: Path) -> None:
    root = _v1_project(tmp_path)
    (root / "threads").mkdir()
    (root / "threads" / "b.thread").write_text(_V1_THREAD, encoding="utf-8")

    result = runner.invoke(app, ["migrate", str(root / "threads"), "--force"])

    assert result.exit_code == 0, result.output
    assert (root / "weevr.yaml").is_file()
    assert not (root / "threads" / "weevr.yaml").exists()
    assert (root / "a.thread").read_text(encoding="utf-8").startswith("kind: thread")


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


_EVERY_CODE = {
    # CLI201: flow root; CLI202: fallback; CLI206: root type that isn't a kind
    "a.thread": '{config_version: "1.0"}\n',
    "b.thread": 'type: other\nconfig_version: "1.0"\nalias: ${run_date}\n',
    # CLI203: no such weave; CLI204: flow entry; CLI205: inline weave named like a file
    "l.loom": (
        'config_version: "1.0"\nweaves:\n  - missing\n  - {name: w}\n  - name: w\n    threads: []\n'
    ),
    "w.weave": 'config_version: "1.0"\nthreads: []\n',
    # CLI207: a v1 YAML document whose kind can't be told
    "c.yaml": 'config_version: "1.0"\n',
}


def _every_code(tmp_path: Path) -> dict[str, object]:
    root = make_v1_layout(tmp_path / "all.weevr")
    for rel, content in _EVERY_CODE.items():
        (root / rel).write_text(content, encoding="utf-8")
    result = runner.invoke(app, ["--json", "migrate", str(root), "--diff"])
    assert result.exit_code == 1
    return json.loads(result.output)


def test_every_report_item_says_what_to_do(tmp_path: Path) -> None:
    data = _every_code(tmp_path)
    issues = data["issues"]
    assert isinstance(issues, list)
    codes = {issue["code"] for issue in issues}
    assert codes == {"CLI201", "CLI202", "CLI203", "CLI204", "CLI205", "CLI206", "CLI207"}
    for issue in issues:
        assert issue["hint"], issue
        assert issue["file"], issue
        assert issue["docs_url"].endswith(issue["code"].lower()), issue
        if issue["code"] not in ("CLI201", "CLI207"):
            assert isinstance(issue["line"], int), issue
    left = next(issue for issue in issues if issue["code"] == "CLI201")
    assert "flow style" in left["message"]


def test_json_report_shape_is_pinned(tmp_path: Path) -> None:
    data = _every_code(tmp_path)
    assert list(data) == [
        "project",
        "written",
        "files",
        "created",
        "rewrites",
        "issues",
        "exit_code",
        "diff",
    ]
    files = data["files"]
    rewrites = data["rewrites"]
    issues = data["issues"]
    assert isinstance(files, list) and isinstance(rewrites, list) and isinstance(issues, list)
    assert all(list(f) == ["file", "status", "rules"] for f in files)
    assert {f["status"] for f in files} == {"migrated", "unchanged", "left_v1", "created"}
    assert rewrites and all(
        list(r) == ["file", "line", "from", "to", "rule", "dotted", "fallback"] for r in rewrites
    )
    assert all(
        list(i)
        == [
            "severity",
            "file",
            "message",
            "location",
            "code",
            "name",
            "line",
            "column",
            "pointer",
            "hint",
            "docs_url",
        ]
        for i in issues
    )


def test_text_summary_counts(tmp_path: Path) -> None:
    root = make_v1_layout(tmp_path / "all.weevr")
    for rel, content in _EVERY_CODE.items():
        (root / rel).write_text(content, encoding="utf-8")
    result = runner.invoke(app, ["migrate", str(root), "--check"], terminal_width=200)
    assert result.exit_code == 1
    # Migrated: b.thread, l.loom, w.weave. Unchanged: c.yaml (dot-folders are not walked).
    # Left as v1: a.thread. Warnings: CLI202, CLI203, CLI204, CLI205, CLI206, CLI207.
    assert "3 files migrated, 1 unchanged, 1 left as v1, 6 warnings" in result.output
    assert "Would migrate all.weevr" in result.output


def _fail_writing(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    import os

    real = os.replace

    def replace(src: str, dst: Path) -> None:
        if Path(dst).name == name:
            raise OSError(28, "No space left on device")
        real(src, dst)

    monkeypatch.setattr("weevr_cli.migrate.project.os.replace", replace)


def test_write_failure_is_reported_with_what_was_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _v1_project(tmp_path)
    _fail_writing(monkeypatch, "weevr.yaml")

    result = runner.invoke(app, ["migrate", str(root), "--force"], terminal_width=200)

    assert result.exit_code == 1
    assert "weevr.yaml" in result.output
    assert "a.thread" in result.output
    assert "No space left on device" in result.output
    assert "Traceback" not in result.output


def test_write_failure_in_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _v1_project(tmp_path)
    _fail_writing(monkeypatch, "a.thread")

    result = runner.invoke(app, ["--json", "migrate", str(root), "--force"])

    assert result.exit_code == 1
    error = json.loads(result.stderr)
    assert error["code"] == "write_failed"
    assert "a.thread" in error["error"]
    assert "Nothing was written" in error["error"]
