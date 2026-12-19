"""Tests for migrating a whole project folder."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from weevr_cli.migrate.project import WriteFailed, plan_migration, project_name, write_migration

PROJECT_ID = "7c1e5a52-3b8f-4d2a-9e61-0f4b8d2c9a17"
_V1 = 'config_version: "1.0"\nsources: {}\n'


def _write(root: Path, files: dict[str, str | bytes]) -> Path:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_bytes(content.encode("utf-8"))
    return root


@pytest.mark.parametrize(
    ("folder", "name"),
    [
        ("sales.weevr", "sales"),
        ("2024 sales-eu.weevr", "project_2024_sales_eu"),
        ("Sales.Weevr", "Sales_Weevr"),
        (".weevr", "project"),
        ("_x", "project__x"),
        ("a" * 120, "a" * 100),
    ],
)
def test_project_name(folder: str, name: str) -> None:
    assert project_name(folder) == name


def test_folder_migration(tmp_path: Path) -> None:
    root = _write(
        tmp_path / "sales.weevr",
        {
            "a.thread": 'type: thread\nconfig_version: "1.0"\nsources: {}\n',
            "b.thread": 'kind: thread\nconfig_version: "2.0"\n',
            "bad.thread": "config_version: [1.0\n",
            "README.md": "# Sales\n",
            ".weevr/cli.yaml": 'config_version: "1.0"\nweaves: []\n',
            "x/.platform": "{}",
            "data.csv": b"a,b\r\n1,2\r\n",
        },
    )
    migration = plan_migration(root, project_id=PROJECT_ID)
    statuses = {f.file: f.status for f in migration.files}
    assert statuses == {
        "README.md": "unchanged",
        "a.thread": "migrated",
        "b.thread": "unchanged",
        "bad.thread": "left_v1",
        "data.csv": "unchanged",
        "x/.platform": "unchanged",
        "weevr.yaml": "created",
    }
    assert migration.created == ["weevr.yaml"]
    assert (
        migration.outputs["weevr.yaml"]
        == (f'kind: project\nconfig_version: "2.0"\nid: {PROJECT_ID}\nname: sales\n').encode()
    )
    assert [i.code for i in migration.issues] == ["CLI201"]
    assert migration.left_v1
    # Nothing is written until asked.
    assert not (root / "weevr.yaml").exists()

    written = write_migration(migration)
    assert written == ["a.thread", "weevr.yaml"]
    assert (root / "a.thread").read_text() == 'kind: thread\nconfig_version: "2.0"\nsources: {}\n'
    assert (root / "data.csv").read_bytes() == b"a,b\r\n1,2\r\n"
    again = plan_migration(root, project_id=PROJECT_ID)
    assert again.outputs == {}


def test_existing_weevr_yaml_is_kept(tmp_path: Path) -> None:
    root = _write(
        tmp_path / "p", {"weevr.yaml": "kind: project\n", "a.thread": 'config_version: "1.0"\n'}
    )
    migration = plan_migration(root)
    assert migration.created == []
    assert "weevr.yaml" not in migration.outputs


def test_fresh_project_id_is_a_lowercase_uuid4(tmp_path: Path) -> None:
    root = _write(tmp_path / "p", {})
    text = plan_migration(root).outputs["weevr.yaml"].decode()
    match = re.search(r"^id: (.+)$", text, re.MULTILINE)
    assert match is not None
    assert re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", match[1]
    )


def test_non_utf8_typed_file_is_reported(tmp_path: Path) -> None:
    root = _write(tmp_path / "p", {"a.thread": b"config_version: '1.0'\n\xff\n", "b.yaml": b"\xff"})
    migration = plan_migration(root)
    statuses = {f.file: f.status for f in migration.files}
    assert statuses["a.thread"] == "left_v1"
    assert statuses["b.yaml"] == "unchanged"
    assert [(i.code, i.file) for i in migration.issues] == [("CLI201", "a.thread")]


def test_write_is_all_or_nothing_per_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _write(tmp_path / "p", {"a.thread": 'config_version: "1.0"\n'})
    migration = plan_migration(root)

    def fail(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("weevr_cli.migrate.project.os.replace", fail)
    with pytest.raises(WriteFailed) as raised:
        write_migration(migration)
    assert raised.value.written == []
    assert raised.value.file == "a.thread"
    assert (root / "a.thread").read_text() == 'config_version: "1.0"\n'
    assert sorted(p.name for p in root.iterdir()) == ["a.thread"]


def test_dot_folders_are_not_walked(tmp_path: Path) -> None:
    root = _write(
        tmp_path / "sales.weevr",
        {
            "a.thread": 'config_version: "1.0"\nsources: {}\n',
            ".git/objects/ab/cdef": b"\x00\x01",
            ".git/x.thread": 'config_version: "1.0"\nsources: {}\n',
            ".hidden/b.thread": 'config_version: "1.0"\nsources: {}\n',
        },
    )

    migration = plan_migration(root, project_id=PROJECT_ID)

    assert {f.file for f in migration.files} == {"a.thread", "weevr.yaml"}


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_symlinks_are_left_alone(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "shared.thread").write_text(_V1, encoding="utf-8")
    (outside / "inner.thread").write_text(_V1, encoding="utf-8")
    root = _write(tmp_path / "sales.weevr", {"a.thread": _V1})
    (root / "link.thread").symlink_to(outside / "shared.thread")
    (root / "linked_dir").symlink_to(outside, target_is_directory=True)

    migration = plan_migration(root, project_id=PROJECT_ID)
    write_migration(migration)

    statuses = {f.file: f.status for f in migration.files}
    assert statuses["link.thread"] == "unchanged"
    assert not any(f.startswith("linked_dir/") for f in statuses)
    assert statuses["a.thread"] == "migrated"
    assert (root / "link.thread").is_symlink()
    assert (outside / "shared.thread").read_text(encoding="utf-8") == _V1
    assert (outside / "inner.thread").read_text(encoding="utf-8") == _V1


def test_write_failure_names_the_files_already_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _write(tmp_path / "p", {"a.thread": _V1, "b.thread": _V1})
    migration = plan_migration(root, project_id=PROJECT_ID)
    real = os.replace

    def replace(src: str, dst: Path) -> None:
        if Path(dst).name == "b.thread":
            raise OSError(28, "No space left on device")
        real(src, dst)

    monkeypatch.setattr("weevr_cli.migrate.project.os.replace", replace)
    with pytest.raises(WriteFailed) as raised:
        write_migration(migration)

    assert raised.value.written == ["a.thread"]
    assert raised.value.file == "b.thread"
    assert "No space left on device" in str(raised.value)


def test_created_file_gets_the_umask_default_mode(tmp_path: Path) -> None:
    root = _write(tmp_path / "p", {"a.thread": _V1})
    old = os.umask(0o022)
    try:
        write_migration(plan_migration(root, project_id=PROJECT_ID))
    finally:
        os.umask(old)

    assert (root / "weevr.yaml").stat().st_mode & 0o777 == 0o644
