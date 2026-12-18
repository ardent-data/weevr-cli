"""Tests for migration rules 1-3: kind, config_version and the root type."""

from __future__ import annotations

import pytest

from weevr_cli.migrate.document import DocumentResult, migrate_document


def _migrate(raw: str, path: str = "a.thread") -> DocumentResult:
    return migrate_document(path, raw)


def _out(raw: str, path: str = "a.thread") -> str:
    result = _migrate(raw, path)
    assert result.status == "migrated", result.issues
    assert result.output is not None
    return result.output


def test_spec_example_thread() -> None:
    raw = (
        'type: thread\nconfig_version: "1.0"\n\n'
        "sources:\n  orders:\n    type: delta\n    alias: raw.orders\n"
    )
    assert _out(raw) == (
        'kind: thread\nconfig_version: "2.0"\n\n'
        "sources:\n  orders:\n    type: delta\n    alias: raw.orders\n"
    )


def test_kind_goes_before_the_first_key_below_comments() -> None:
    raw = (
        "# Customer dimension.\n\n"
        "target:\n  alias: gold.dim_customer\n\n"
        'config_version: "1.0"  # set when the thread was created\n'
    )
    assert _out(raw) == (
        "# Customer dimension.\n\n"
        "kind: thread\ntarget:\n  alias: gold.dim_customer\n\n"
        'config_version: "2.0"  # set when the thread was created\n'
    )


def test_directive_and_document_marker_stay_above_kind() -> None:
    raw = '%YAML 1.1\n---\n# note\nconfig_version: "1.0"\n'
    assert _out(raw) == '%YAML 1.1\n---\n# note\nkind: thread\nconfig_version: "2.0"\n'


@pytest.mark.parametrize(
    ("version", "bumped"),
    [
        ('"1.0"', '"2.0"'),
        ("'1.2'", "'2.0'"),
        ("1.0", '"2.0"'),
        ("1.10", '"2.0"'),
    ],
)
def test_version_forms(version: str, bumped: str) -> None:
    assert _out(f"config_version: {version}\n") == f"kind: thread\nconfig_version: {bumped}\n"


def test_spacing_and_comment_around_the_version_are_kept() -> None:
    raw = 'config_version :   "1.0"   # pinned\n'
    assert _out(raw) == 'kind: thread\nconfig_version :   "2.0"   # pinned\n'


def test_inline_threads_of_a_weave_are_bumped() -> None:
    raw = (
        'config_version: "1.0"\nthreads:\n'
        '  - name: a\n    config_version: "1.0"\n'
        "  - config_version: '1.1'\n    name: b\n"
        "  - ref: c.thread\n"
    )
    assert _out(raw, "w.weave") == (
        'kind: weave\nconfig_version: "2.0"\nthreads:\n'
        '  - name: a\n    config_version: "2.0"\n'
        "  - config_version: '2.0'\n    name: b\n"
        "  - ref: c.thread\n"
    )


def test_inline_weaves_and_their_threads_in_a_loom_are_bumped() -> None:
    raw = (
        'config_version: "1.0"\nweaves:\n'
        '  - name: audit\n    config_version: "1.0"\n    threads:\n'
        '      - name: log\n        config_version: "1.0"\n'
    )
    assert _out(raw, "l.loom") == (
        'kind: loom\nconfig_version: "2.0"\nweaves:\n'
        '  - name: audit\n    config_version: "2.0"\n    threads:\n'
        '      - name: log\n        config_version: "2.0"\n'
    )


def test_block_scalar_text_is_never_edited() -> None:
    raw = 'config_version: "1.0"\nnote: |\n  config_version: "1.0"\n  type: thread\n'
    assert _out(raw) == (
        'kind: thread\nconfig_version: "2.0"\nnote: |\n  config_version: "1.0"\n  type: thread\n'
    )


def test_existing_kind_is_not_added_again() -> None:
    raw = 'kind: thread\nconfig_version: "1.0"\n'
    assert _out(raw) == 'kind: thread\nconfig_version: "2.0"\n'


def test_type_line_is_replaced_by_kind_in_place() -> None:
    raw = "# lead\r\ntype: weave\r\nconfig_version: '1.0'\r\nthreads: []\r\n"
    assert (
        _out(raw, "w.weave") == "# lead\r\nkind: weave\r\nconfig_version: '2.0'\r\nthreads: []\r\n"
    )


def test_root_type_params_kind_is_dropped_in_a_yaml_file() -> None:
    raw = 'type: params\nconfig_version: "1.0"\nenv: prod\n'
    assert _out(raw, "p.yaml") == 'kind: params\nconfig_version: "2.0"\nenv: prod\n'


def test_root_type_with_another_value_is_kept_and_reported() -> None:
    raw = 'config_version: "1.0"\ntype: daily\nenv: prod\n'
    result = _migrate(raw, "p.yaml")
    assert result.output == 'kind: params\nconfig_version: "2.0"\ntype: daily\nenv: prod\n'
    assert [(i.code, i.line) for i in result.issues] == [("CLI206", 2)]


def test_nested_type_is_untouched() -> None:
    raw = 'type: thread\nconfig_version: "1.0"\nsources:\n  a:\n    type: thread\n'
    assert _out(raw) == ('kind: thread\nconfig_version: "2.0"\nsources:\n  a:\n    type: thread\n')


def test_bom_endings_and_missing_final_newline_are_kept() -> None:
    raw = "\ufeffconfig_version: '1.0'\r\nsources: {}"
    assert _out(raw) == "\ufeffkind: thread\r\nconfig_version: '2.0'\r\nsources: {}"


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ('{config_version: "1.0"}\n', "flow"),
        ('"config_version": "1.0"\n', "in quotes"),
        ('config_version: "1.0"\nsources:\n  a:\n    config_version: "1.0"\n', "/sources/a"),
        ('config_version: "1.0"\na: 1\u2028b: 2\n', "line break"),
    ],
)
def test_documents_the_rules_cannot_edit_are_left_as_v1(raw: str, reason: str) -> None:
    result = _migrate(raw)
    assert result.status == "left_v1"
    assert result.output is None
    (issue,) = result.issues
    assert issue.code == "CLI201"
    assert reason in issue.message
    assert issue.hint


@pytest.mark.parametrize(
    "raw",
    ['config_version: "2.0"\nkind: thread\n', "a: 1\n", "- x\n", "not: [yaml\n"],
)
def test_non_v1_text_is_unchanged(raw: str) -> None:
    result = _migrate(raw, "a.yaml")
    assert result.status == "unchanged"
    assert result.output is None
    assert result.issues == []


def test_typed_file_that_does_not_parse_is_left_as_v1() -> None:
    result = _migrate("config_version: [1.0\n", "a.thread")
    assert result.status == "left_v1"
    assert [i.code for i in result.issues] == ["CLI201"]


def test_yaml_document_with_no_kind_is_reported() -> None:
    result = _migrate('config_version: "1.0"\n', "a.yaml")
    assert result.status == "unchanged"
    assert [i.code for i in result.issues] == ["CLI207"]


def test_migrating_twice_changes_nothing() -> None:
    once = _out("type: thread\nconfig_version: 1.0\nsources: {}\n")
    assert _migrate(once).status == "unchanged"
