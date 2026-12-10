"""Tests for finding the looms that supply a weave's column sets."""

from __future__ import annotations

from pathlib import Path

import pathspec

from weevr_cli.validation.loom_scope import LoomScope

_SET = "column_sets:\n  std: {source: {type: yaml, path: mappings/std.yaml}}\n"


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _loom(weaves: str, sets: str = _SET) -> str:
    return 'config_version: "1.0"\n' + sets + f"weaves: {weaves}\n"


def test_loom_referencing_weave_by_ref_supplies_set(tmp_path: Path) -> None:
    _write(tmp_path, "b/main.loom", _loom("[{ref: b/sales.weave}]"))
    scope = LoomScope(tmp_path)
    assert scope.looms_defining("b/sales.weave", "std") == ["b/main.loom"]


def test_ref_is_normalized(tmp_path: Path) -> None:
    _write(tmp_path, "main.loom", _loom("[{ref: ./b/../b/sales.weave}]"))
    assert LoomScope(tmp_path).looms_defining("b/sales.weave", "std") == ["main.loom"]


def test_loom_referencing_weave_by_bare_name_supplies_set(tmp_path: Path) -> None:
    _write(tmp_path, "main.loom", _loom("[sales, {name: other}]"))
    scope = LoomScope(tmp_path)
    assert scope.looms_defining("sales.weave", "std") == ["main.loom"]
    assert scope.looms_defining("other.weave", "std") == ["main.loom"]


def test_loom_defining_a_different_set_does_not_supply(tmp_path: Path) -> None:
    _write(tmp_path, "main.loom", _loom("[{ref: b/sales.weave}]"))
    assert LoomScope(tmp_path).looms_defining("b/sales.weave", "other") == []


def test_loom_not_referencing_the_weave_does_not_supply(tmp_path: Path) -> None:
    _write(tmp_path, "main.loom", _loom("[{ref: b/other.weave}]"))
    assert LoomScope(tmp_path).looms_defining("b/sales.weave", "std") == []


def test_loom_without_column_sets_does_not_supply(tmp_path: Path) -> None:
    _write(tmp_path, "main.loom", _loom("[{ref: b/sales.weave}]", sets=""))
    assert LoomScope(tmp_path).looms_defining("b/sales.weave", "std") == []


def test_ignored_loom_does_not_supply(tmp_path: Path) -> None:
    _write(tmp_path, "scratch/main.loom", _loom("[{ref: b/sales.weave}]"))
    spec = pathspec.PathSpec.from_lines("gitignore", ["scratch/"])
    assert LoomScope(tmp_path, ignore_spec=spec).looms_defining("b/sales.weave", "std") == []


def test_unparseable_looms_are_skipped(tmp_path: Path) -> None:
    _write(tmp_path, "bad.loom", "weaves: [unclosed\n")
    _write(tmp_path, "list.loom", "- not a mapping\n")
    (tmp_path / "bin.loom").write_bytes(b"\xff\xfe\x00")
    _write(tmp_path, "good.loom", _loom("[{ref: b/sales.weave}]"))
    assert LoomScope(tmp_path).looms_defining("b/sales.weave", "std") == ["good.loom"]


def test_all_supplying_looms_are_returned_sorted(tmp_path: Path) -> None:
    _write(tmp_path, "z/nightly.loom", _loom("[{ref: b/sales.weave}]"))
    _write(tmp_path, "a/main.loom", _loom("[{ref: b/sales.weave}]"))
    assert LoomScope(tmp_path).looms_defining("b/sales.weave", "std") == [
        "a/main.loom",
        "z/nightly.loom",
    ]
