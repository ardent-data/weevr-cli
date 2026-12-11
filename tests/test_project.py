"""Tests for project location."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import make_v1_layout, write_weevr_yaml
from weevr_cli.project import (
    V1_PROJECT_MESSAGE,
    NotFound,
    Root,
    V1Layout,
    locate_project,
    project_error,
)


@pytest.mark.parametrize("folder", ["proj", "proj.weevr"])
def test_root_found_from_root(tmp_path: Path, folder: str) -> None:
    root = tmp_path / folder
    write_weevr_yaml(root)
    assert locate_project(root) == Root(root.resolve())


@pytest.mark.parametrize("folder", ["proj", "proj.weevr"])
def test_root_found_from_subfolder(tmp_path: Path, folder: str) -> None:
    root = tmp_path / folder
    write_weevr_yaml(root)
    sub = root / "a" / "b"
    sub.mkdir(parents=True)
    assert locate_project(sub) == Root(root.resolve())


def test_root_with_cli_yaml_is_a_root(tmp_path: Path) -> None:
    root = make_v1_layout(tmp_path / "proj.weevr")
    write_weevr_yaml(root)
    assert locate_project(root) == Root(root.resolve())


def test_nearest_weevr_yaml_wins(tmp_path: Path) -> None:
    outer = tmp_path / "outer"
    write_weevr_yaml(outer)
    inner = outer / "inner"
    write_weevr_yaml(inner)
    sub = inner / "sub"
    sub.mkdir()
    assert locate_project(sub) == Root(inner.resolve())
    assert locate_project(outer) == Root(outer.resolve())


def test_defaults_to_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "proj"
    write_weevr_yaml(root)
    monkeypatch.chdir(root)
    assert locate_project() == Root(root.resolve())


def test_v1_layout_at_root(tmp_path: Path) -> None:
    v1 = make_v1_layout(tmp_path / "old.weevr")
    assert locate_project(v1) == V1Layout(v1.resolve())


def test_v1_layout_from_subfolder(tmp_path: Path) -> None:
    v1 = make_v1_layout(tmp_path / "old.weevr")
    sub = v1 / "staging"
    sub.mkdir()
    assert locate_project(sub) == V1Layout(v1.resolve())


def test_v1_layout_nested_in_v2_tree(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    write_weevr_yaml(root)
    v1 = make_v1_layout(root / "legacy.weevr")
    sub = v1 / "staging"
    sub.mkdir()
    assert locate_project(sub) == V1Layout(v1.resolve())
    assert locate_project(root) == Root(root.resolve())


def test_v2_project_inside_v1_tree_is_root(tmp_path: Path) -> None:
    v1 = make_v1_layout(tmp_path / "old.weevr")
    inner = v1 / "new"
    write_weevr_yaml(inner)
    assert locate_project(inner) == Root(inner.resolve())


def test_weevr_folder_without_cli_yaml_is_not_a_marker(tmp_path: Path) -> None:
    folder = tmp_path / "old.weevr"
    (folder / ".weevr").mkdir(parents=True)
    assert locate_project(folder) == NotFound()


def test_cli_yaml_in_folder_not_named_weevr_is_not_a_marker(tmp_path: Path) -> None:
    folder = make_v1_layout(tmp_path / "old")
    assert locate_project(folder) == NotFound()


def test_not_found(tmp_path: Path) -> None:
    assert locate_project(tmp_path) == NotFound()


def test_missing_start_never_raises(tmp_path: Path) -> None:
    assert locate_project(tmp_path / "does" / "not" / "exist") == NotFound()


def test_unreadable_location_never_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise PermissionError("denied")

    monkeypatch.setattr("weevr.config.find_project_root", boom)
    assert locate_project(tmp_path) == NotFound()


def test_project_error_v1(tmp_path: Path) -> None:
    message, code = project_error(V1Layout(tmp_path))
    assert code == "v1_project"
    assert message == V1_PROJECT_MESSAGE


def test_project_error_not_found() -> None:
    _message, code = project_error(NotFound())
    assert code == "config_not_found"


def test_v1_message_names_migrate_and_2x() -> None:
    assert "weevr migrate" in V1_PROJECT_MESSAGE
    assert "2.0.x" in V1_PROJECT_MESSAGE


def test_symlink_loop_never_raises(tmp_path: Path) -> None:
    (tmp_path / "a").symlink_to(tmp_path / "b")
    (tmp_path / "b").symlink_to(tmp_path / "a")
    assert locate_project(tmp_path / "a") == NotFound()
