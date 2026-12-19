"""Tests for recognising v1 documents and their kind."""

from __future__ import annotations

import pytest

from weevr_cli.migrate.detect import Parsed, block_root, detect_kind, is_migratable_path
from weevr_cli.migrate.lines import Text


def _parsed(raw: str) -> Parsed | None:
    return Parsed.of(Text.parse(raw))


@pytest.mark.parametrize(
    "raw",
    ['config_version: "1.0"\n', "config_version: '1.2'\n", "config_version: 1.0\n",
     "config_version: 1.10\n", "a: 1\nconfig_version: \"1.3\"\n"],
)  # fmt: skip
def test_v1_versions(raw: str) -> None:
    parsed = _parsed(raw)
    assert parsed is not None and parsed.is_v1


@pytest.mark.parametrize(
    "raw",
    ['config_version: "2.0"\n', "config_version: 1\n", "config_version: '1'\n",
     "config_version: 1.0a\n", "a: 1\n", "- config_version: '1.0'\n", "x\n"],
)  # fmt: skip
def test_not_v1(raw: str) -> None:
    parsed = _parsed(raw)
    assert parsed is None or not parsed.is_v1


def test_unparsable_text_has_no_parse() -> None:
    assert _parsed("a: [\n") is None


@pytest.mark.parametrize(
    ("raw", "ok"),
    [
        ('config_version: "1.0"\nkind: x\n', True),
        ('# lead\n---\nconfig_version: "1.0"\n', True),
        ('{config_version: "1.0"}\n', False),
        ('  config_version: "1.0"\n  a: 1\n', False),
    ],
)
def test_block_root(raw: str, ok: bool) -> None:
    parsed = _parsed(raw)
    assert parsed is not None
    assert block_root(parsed) is ok


@pytest.mark.parametrize(
    ("path", "raw", "kind"),
    [
        ("a.thread", "type: weave\n", "thread"),
        ("a.Weave", "x: 1\n", "weave"),
        ("a.LOOM", "x: 1\n", "loom"),
        ("a.warp", "x: 1\n", "warp"),
        ("a.yaml", "type: params\nweaves: []\n", "params"),
        ("a.yml", "type: other\nweaves: []\n", "loom"),
        ("a.yaml", "threads: []\nsources: {}\n", "weave"),
        ("a.yaml", "target: {}\n", "thread"),
        ("a.yaml", "sources: {}\n", "thread"),
        ("a.yaml", 'config_version: "1.0"\nenv: prod\n', "params"),
        ("a.yaml", 'config_version: "1.0"\n', None),
        ("a.yaml", "", None),
    ],
)
def test_detect_kind(path: str, raw: str, kind: str | None) -> None:
    parsed = _parsed(raw) if raw else None
    assert detect_kind(path, parsed) == kind


@pytest.mark.parametrize(
    ("path", "migratable"),
    [
        ("a.thread", True),
        ("sub/b.yml", True),
        ("README.md", False),
        (".weevr/cli.yaml", False),
        ("x/.hidden/a.thread", False),
        ("x/.platform", False),
        ("weevr.yaml", True),
    ],
)
def test_is_migratable_path(path: str, migratable: bool) -> None:
    assert is_migratable_path(path) is migratable
