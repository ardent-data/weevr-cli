"""Tests for the resolved-children loader and its document-tree helpers."""

from __future__ import annotations

from pathlib import Path

from weevr.model import Thread

from tests.helpers import write_doc, write_weevr_yaml
from weevr_cli.validation.resolved import (
    load_resolved,
    node_files,
    own_weave_files,
    weave_files,
)

_THREAD = 'config_version: "2.0"\nsources: {main: {type: delta, alias: silver.raw}}\n'


def _project(root: Path) -> Path:
    write_weevr_yaml(root)
    write_doc(root / "s" / "a.thread", _THREAD + "target: {alias: silver.a}\n")
    write_doc(root / "w" / "own.weave", 'config_version: "2.0"\nthreads:\n  - ref: s/a.thread\n')
    return root


def test_load_resolved_returns_typed_threads_with_fabric_placeholders(tmp_path: Path) -> None:
    write_weevr_yaml(tmp_path)
    (tmp_path / "a.thread").write_text(
        "kind: thread\n"
        'config_version: "2.0"\n'
        "sources: {main: {type: delta, alias: silver.raw}}\n"
        'target: {path: "abfss://${fabric.workspace_id}@x/Tables/a"}\n'
    )
    (tmp_path / "w.weave").write_text(
        'kind: weave\nconfig_version: "2.0"\nthreads:\n  - ref: a.thread\n'
    )

    loaded = load_resolved(tmp_path / "w.weave", project_root=tmp_path)

    thread = loaded.document.weave_threads()["w"]["a"]
    assert isinstance(thread, Thread)
    assert thread.target.path == "abfss://<fabric.workspace_id>@x/Tables/a"


def test_weave_config_maps_to_its_own_file(tmp_path: Path) -> None:
    root = _project(tmp_path)
    loaded = load_resolved(root / "w" / "own.weave", project_root=root)
    assert weave_files(loaded, project_root=root) == {"own": "w/own.weave"}
    assert own_weave_files(loaded, project_root=root) == {}


def test_loom_weaves_map_to_the_file_they_are_written_in(tmp_path: Path) -> None:
    root = _project(tmp_path)
    write_doc(
        root / "daily.loom",
        'config_version: "2.0"\n'
        "weaves:\n"
        "  - ref: ./w/own.weave\n"
        "  - name: extra\n"
        '    config_version: "2.0"\n'
        "    threads:\n"
        "      - ref: s/a.thread\n",
    )
    loaded = load_resolved(root / "daily.loom", project_root=root)
    assert weave_files(loaded, project_root=root) == {"own": "w/own.weave", "extra": "daily.loom"}
    assert own_weave_files(loaded, project_root=root) == {"own": "w/own.weave"}


def test_thread_config_has_no_weaves(tmp_path: Path) -> None:
    root = _project(tmp_path)
    loaded = load_resolved(root / "s" / "a.thread", project_root=root)
    assert weave_files(loaded, project_root=root) == {}
    assert own_weave_files(loaded, project_root=root) == {}


def test_node_files_names_each_config_once(tmp_path: Path) -> None:
    root = _project(tmp_path)
    loaded = load_resolved(root / "w" / "own.weave", project_root=root)
    assert node_files(loaded, project_root=root) == {"own": "w/own.weave", "a": "s/a.thread"}


def test_node_files_drops_a_name_used_by_two_files(tmp_path: Path) -> None:
    root = _project(tmp_path)
    write_doc(root / "t" / "a.thread", _THREAD + "target: {alias: silver.other}\n")
    write_doc(root / "w" / "two.weave", 'config_version: "2.0"\nthreads:\n  - ref: t/a.thread\n')
    write_doc(
        root / "daily.loom",
        'config_version: "2.0"\nweaves:\n  - ref: w/own.weave\n  - ref: w/two.weave\n',
    )
    loaded = load_resolved(root / "daily.loom", project_root=root)
    files = node_files(loaded, project_root=root)
    assert "a" not in files
    assert files["own"] == "w/own.weave"
    assert files["two"] == "w/two.weave"
