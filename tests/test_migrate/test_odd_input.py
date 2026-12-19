"""Odd input never crashes a migration: the document is left as v1 or unchanged."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tests.helpers import make_v1_layout
from weevr_cli.migrate import document
from weevr_cli.migrate.detect import Parsed, nodes
from weevr_cli.migrate.document import migrate_document
from weevr_cli.migrate.lines import Text
from weevr_cli.migrate.project import plan_migration

_HEAD = 'config_version: "1.0"\n'


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("t.thread", "sources: {}\nx: &a [*a]\n"),
        ("t.thread", "sources: {}\nx: &a {y: *a}\n"),
        ("w.weave", "threads: &a\n  - threads: *a\n"),
        ("p.yaml", "name: x\nloop: &a [*a]\n"),
    ],
)
def test_recursive_alias_leaves_the_document_as_v1(path: str, body: str) -> None:
    result = migrate_document(path, _HEAD + body)

    assert result.status == "left_v1"
    assert [i.code for i in result.issues] == ["CLI201"]
    assert "refers to itself" in result.issues[0].message


def test_recursive_alias_in_a_project_is_reported(tmp_path: Path) -> None:
    root = make_v1_layout(tmp_path / "sales.weevr")
    (root / "a.thread").write_text(_HEAD + "sources: {}\nx: &a [*a]\n", encoding="utf-8")
    (root / "w.weave").write_text(_HEAD + "threads: &a\n  - threads: *a\n", encoding="utf-8")

    migration = plan_migration(root, project_id="x")

    status = {f.file: f.status for f in migration.files}
    assert status["a.thread"] == "left_v1"
    assert status["w.weave"] == "left_v1"


def test_shared_alias_without_a_cycle_still_migrates() -> None:
    body = "sources: {}\nbase: &a {k: 1}\nother: *a\n"

    result = migrate_document("t.thread", _HEAD + body)

    assert result.status == "migrated", result.issues


def test_duplicate_converted_defaults_key_leaves_the_document() -> None:
    body = "sources: {}\ndefaults:\n  x: 1\n  x: 2\nfilter: ${x}\n"

    result = migrate_document("t.thread", _HEAD + body)

    assert result.status == "left_v1"
    assert "'x' appears more than once" in result.issues[0].message


def test_unexpected_error_in_a_rule_becomes_cli201(monkeypatch: pytest.MonkeyPatch) -> None:
    from weevr_cli.migrate import blocks

    def boom(draft: document.Draft) -> None:
        raise KeyError("surprise")

    monkeypatch.setattr(blocks, "apply", boom)

    result = migrate_document("t.thread", _HEAD + "sources: {}\n")

    assert result.status == "left_v1"
    assert "KeyError" in result.issues[0].message


def test_nodes_visits_each_node_once_even_in_a_cycle() -> None:
    root = yaml.compose("x: &a [*a, 1]\n", Loader=yaml.SafeLoader)

    found = nodes(root)

    assert len(found) == len({id(n) for n, _ in found})
    assert [n.value for n, is_key in found if is_key] == ["x"]


def test_parsed_knows_when_it_refers_to_itself() -> None:
    looped = Parsed.of(Text.parse("x: &a [*a]\n"))
    shared = Parsed.of(Text.parse("a: &a {k: 1}\nb: *a\n"))

    assert looped is not None and looped.recursive
    assert shared is not None and not shared.recursive
