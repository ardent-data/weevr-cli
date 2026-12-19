"""Tests for migration rule 4: looms name their weaves by file."""

from __future__ import annotations

import pytest

from weevr_cli.migrate.document import DocumentResult, ProjectContext, migrate_document

_HEAD = 'config_version: "1.0"\nweaves:\n'
_KIND = 'kind: loom\nconfig_version: "2.0"\nweaves:\n'


def _migrate(weaves: str, files: set[str], head: str = _HEAD) -> DocumentResult:
    return migrate_document("l.loom", head + weaves, ProjectContext(frozenset(files)))


def _out(weaves: str, files: set[str]) -> str:
    result = _migrate(weaves, files)
    assert result.status == "migrated", result.issues
    assert result.output is not None
    return result.output[len(_KIND) :]


def test_spec_example() -> None:
    weaves = (
        "  - dims\n"
        "  - name: facts\n"
        "    condition:\n"
        "      when: \"table_exists('raw.orders')\"\n"
        "  - ref: weaves/returns.weave\n"
    )
    assert _out(weaves, {"dims.weave", "facts.weave", "weaves/returns.weave"}) == (
        "  - ref: dims.weave\n"
        "  - ref: facts.weave\n"
        "    condition:\n"
        "      when: \"table_exists('raw.orders')\"\n"
        "  - ref: weaves/returns.weave\n"
    )


def test_dash_spacing_and_comments_are_kept() -> None:
    weaves = "  -   dims   # first\n  -  name: facts  # second\n"
    assert _out(weaves, {"dims.weave", "facts.weave"}) == (
        "  -   ref: dims.weave   # first\n  -  ref: facts.weave  # second\n"
    )


def test_quoted_names_and_unsafe_paths() -> None:
    weaves = "  - \"dims\"\n  - name: 'my weave'\n"
    assert _out(weaves, {"dims.weave", "my weave.weave"}) == (
        '  - ref: dims.weave\n  - ref: "my weave.weave"\n'
    )


def test_name_with_a_folder_part() -> None:
    assert _out("  - sub/dims\n", {"sub/dims.weave"}) == "  - ref: sub/dims.weave\n"


def test_missing_weave_file_is_left_and_reported() -> None:
    result = _migrate("  - dims\n  - name: facts\n", set())
    assert result.output is not None
    assert result.output.endswith("  - dims\n  - name: facts\n")
    assert [(i.code, i.line) for i in result.issues] == [("CLI203", 3), ("CLI203", 4)]


def test_inline_weave_is_left_and_shadowing_reported() -> None:
    weaves = '  - name: dims\n    config_version: "1.0"\n    threads: []\n'
    result = _migrate(weaves, {"dims.weave"})
    assert result.output is not None
    assert "  - name: dims\n" in result.output
    assert [(i.code, i.line) for i in result.issues] == [("CLI205", 3)]


def test_inline_weave_without_a_same_named_file_is_quiet() -> None:
    result = _migrate("  - name: dims\n    threads: []\n", set())
    assert result.issues == []


@pytest.mark.parametrize(
    "weaves",
    ["weaves: [dims, facts]\n", "weaves:\n  - {name: facts}\n"],
)
def test_flow_style_entries_are_left_and_reported(weaves: str) -> None:
    raw = 'config_version: "1.0"\n' + weaves
    result = migrate_document(
        "l.loom", raw, ProjectContext(frozenset({"dims.weave", "facts.weave"}))
    )
    assert result.output is not None
    assert result.output.endswith(weaves)
    assert {i.code for i in result.issues} == {"CLI204"}


def test_entries_with_ref_or_other_keys_are_untouched() -> None:
    weaves = "  - ref: dims.weave\n  - name: facts\n    ref: facts.weave\n"
    assert _out(weaves, {"dims.weave", "facts.weave"}) == weaves


def test_weaves_outside_a_loom_are_not_touched() -> None:
    raw = 'config_version: "1.0"\nweaves:\n  - dims\n'
    result = migrate_document("w.weave", raw, ProjectContext(frozenset({"dims.weave"})))
    assert result.output is not None
    assert result.output.endswith("  - dims\n")
