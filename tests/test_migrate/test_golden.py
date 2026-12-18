"""weevr's published v1 fixture projects migrate to their v2 goldens, and the result loads.

The fixtures are vendored from weevr (see ``tests/fixtures/migration/SOURCE``)
and refreshed with ``scripts/sync_migration_fixtures.py``; they are weevr's,
so a mismatch is fixed in the rules here, or reported upstream.
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from weevr_cli.cli import app
from weevr_cli.migrate.project import Migration, plan_migration, write_migration

FIXTURES = Path(__file__).parent.parent / "fixtures" / "migration"
PROJECT_ID = "7c1e5a52-3b8f-4d2a-9e61-0f4b8d2c9a17"
PROJECTS = ["sales.weevr", "vars.weevr"]
VARS_RESOLVED = json.loads((FIXTURES / "vars_resolved.json").read_text(encoding="utf-8"))
# Names in the vars fixture only a run supplies: no rule declares them.
VARS_FALLBACKS = {"storage.container", "run_date", "tier", "storage.region"}

runner = CliRunner()


def _tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _migrated(tmp_path: Path, project: str) -> tuple[Path, Migration]:
    root = tmp_path / project
    shutil.copytree(FIXTURES / "v1" / project, root)
    migration = plan_migration(root, project_id=PROJECT_ID)
    write_migration(migration)
    return root, migration


@pytest.mark.parametrize("project", PROJECTS)
def test_v1_project_migrates_to_the_v2_golden_byte_for_byte(tmp_path: Path, project: str) -> None:
    root, _ = _migrated(tmp_path, project)
    migrated, expected = _tree(root), _tree(FIXTURES / "v2" / project)
    assert sorted(migrated) == sorted(expected)
    for path, content in expected.items():
        assert migrated[path] == content, path


@pytest.mark.parametrize("project", PROJECTS)
def test_migrating_the_v2_golden_changes_nothing(tmp_path: Path, project: str) -> None:
    root = tmp_path / project
    shutil.copytree(FIXTURES / "v2" / project, root)
    migration = plan_migration(root, project_id=PROJECT_ID)
    assert migration.outputs == {}
    assert migration.rewrites == []
    assert migration.issues == []
    assert {f.status for f in migration.files} == {"unchanged"}


def test_non_documents_are_copied_byte_for_byte(tmp_path: Path) -> None:
    root, migration = _migrated(tmp_path, "sales.weevr")
    v1 = _tree(FIXTURES / "v1" / "sales.weevr")
    unchanged = {f.file for f in migration.files if f.status == "unchanged"}
    assert {"README.md", "reference/codes.csv"} <= unchanged
    for path in unchanged:
        assert (root / path).read_bytes() == v1[path], path


@pytest.mark.parametrize(
    ("project", "warnings"),
    [("sales.weevr", {"CLI101"}), ("vars.weevr", {"CLI101", "P110"})],
)
def test_migrated_project_validates_without_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, project: str, warnings: set[str]
) -> None:
    root, _ = _migrated(tmp_path, project)
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["--json", "validate"])
    data = json.loads(result.output)
    assert data["errors"] == 0, data["issues"]
    assert {issue["code"] for issue in data["issues"]} == warnings
    assert result.exit_code == 0


def test_sales_rules_each_apply(tmp_path: Path) -> None:
    _, migration = _migrated(tmp_path, "sales.weevr")
    rules = {rule for f in migration.files for rule in f.rules}
    assert {1, 2, 3, 4, 5, 11, 12} <= rules
    assert migration.issues == []


def test_vars_rewrites_cover_every_reference_rule(tmp_path: Path) -> None:
    _, migration = _migrated(tmp_path, "vars.weevr")
    assert {r.rule for r in migration.rewrites} == {7, 8, 9, 10}
    assert any(r.dotted for r in migration.rewrites)
    fallbacks = [r for r in migration.rewrites if r.fallback]
    assert {r.old.strip("${}").partition(":")[0] for r in fallbacks} == VARS_FALLBACKS
    assert {r.file for r in fallbacks} == {"threads/orders.thread"}
    assert {i.code for i in migration.issues} == {"CLI202"}
    assert not migration.left_v1


def test_vars_rewrites_name_the_line_of_the_v1_document(tmp_path: Path) -> None:
    _, migration = _migrated(tmp_path, "vars.weevr")
    for rewrite in migration.rewrites:
        lines = (FIXTURES / "v1" / "vars.weevr" / rewrite.file).read_text().splitlines()
        assert rewrite.old in lines[rewrite.line - 1], rewrite


def _dig(data: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        data = data[part]
    return data


@pytest.mark.parametrize("scenario", sorted(VARS_RESOLVED["scenarios"]))
def test_migrated_vars_project_resolves_to_the_values_v1_produced(
    tmp_path: Path, scenario: str, caplog: pytest.LogCaptureFixture
) -> None:
    from weevr.config import load_resolved

    root, _ = _migrated(tmp_path, "vars.weevr")
    case = VARS_RESOLVED["scenarios"][scenario]
    with caplog.at_level(logging.ERROR):
        loaded = load_resolved(
            root / VARS_RESOLVED["load"],
            runtime_params=case["runtime_params"],
            fabric_context=VARS_RESOLVED["fabric_context"],
        )
    # Only the fallbacks warn: they need a params: declaration.
    assert {d.code for d in loaded.diagnostics} == {"P120"}
    threads = loaded.document.weave_threads()
    dumped = threads[VARS_RESOLVED["weave"]][VARS_RESOLVED["thread"]].model_dump(
        mode="json", exclude_none=True
    )
    for path, expected in case["values"].items():
        actual = _dig(dumped, path)
        if isinstance(actual, str):
            actual = actual.replace(str(root.resolve()), "<root>").replace(str(root), "<root>")
        assert actual == expected, path
