"""Tests for migration rules 11 and 12: blocks that move to their v2 place."""

from __future__ import annotations

import pytest

from weevr_cli.migrate.document import DocumentResult, migrate_document

_HEAD = 'config_version: "1.0"\n'
_KIND = 'kind: weave\nconfig_version: "2.0"\n'


def _migrate(body: str) -> DocumentResult:
    return migrate_document("w.weave", _HEAD + body)


def _out(body: str) -> str:
    result = _migrate(body)
    assert result.status == "migrated", result.issues
    assert result.output is not None
    return result.output[len(_KIND) :]


# --- rule 11: defaults.audit_columns ---


def test_audit_columns_without_target_move_in_under_a_new_target() -> None:
    body = (
        "defaults:\n"
        "  audit_columns:  # stamped on every fact\n"
        "    _a: \"'x'\"\n"
        "    # about b\n"
        "    _b: y\n"
        "threads: []\n"
    )
    assert _out(body) == (
        "defaults:\n"
        "  target:\n"
        "    audit_columns:  # stamped on every fact\n"
        "      _a: \"'x'\"\n"
        "      # about b\n"
        "      _b: y\n"
        "threads: []\n"
    )


def test_audit_columns_move_to_the_end_of_a_target_block() -> None:
    body = (
        "defaults:\n"
        "  audit_columns:\n"
        "    _a: x\n"
        "  target:\n"
        "      mode: merge\n"
        "      # trailing comment\n"
        "  other: 1\n"
    )
    assert _out(body) == (
        "defaults:\n"
        "  target:\n"
        "      mode: merge\n"
        "      audit_columns:\n"
        "        _a: x\n"
        "      # trailing comment\n"
        "  other: 1\n"
    )


def test_audit_columns_merge_and_existing_keys_win() -> None:
    body = (
        "defaults:\n"
        "  audit_columns:\n"
        "    _loaded_by: \"'sales'\"\n"
        "    # Replaced by the target entry below.\n"
        "    _run_id: \"'legacy'\"\n"
        "    # comes along\n"
        "    _extra: z  # note\n"
        "  target:\n"
        "    audit_columns:\n"
        "      _run_id: \"'nightly'\"\n"
        "\n"
        "threads: []\n"
    )
    assert _out(body) == (
        "defaults:\n"
        "  target:\n"
        "    audit_columns:\n"
        "      _run_id: \"'nightly'\"\n"
        "      _loaded_by: \"'sales'\"\n"
        "      # comes along\n"
        "      _extra: z  # note\n"
        "\n"
        "threads: []\n"
    )


def test_moved_entries_keep_their_rewritten_references() -> None:
    body = "defaults:\n  audit_columns:\n    _env: \"'${env}'\"\n"
    assert _out(body) == (
        "defaults:\n  target:\n    audit_columns:\n      _env: \"'${param.env}'\"\n"
    )


def test_moved_lines_keep_their_endings() -> None:
    raw = (
        'config_version: "1.0"\r\n'
        "defaults:\r\n  audit_columns:\r\n    _a: x\r\n  target:\r\n    m: 1"
    )
    result = migrate_document("w.weave", raw)
    assert result.output == (
        'kind: weave\r\nconfig_version: "2.0"\r\ndefaults:\r\n'
        "  target:\r\n    m: 1\r\n    audit_columns:\r\n      _a: x"
    )


@pytest.mark.parametrize(
    "defaults",
    [
        "defaults:\n  audit_columns: {_a: x}\n",
        "defaults:\n  audit_columns:\n",
        "defaults:\n  audit_columns:\n    _a: |\n      x\n",
        "defaults:\n  audit_columns:\n    _a:\n      b: 1\n",
        "defaults:\n  audit_columns:\n    _a: x\n  target: {mode: m}\n",
        "defaults:\n  audit_columns:\n    _a: x\n  target:\n",
        "defaults:\n  audit_columns:\n    _a: x\n  target:\n    audit_columns: {_b: y}\n",
        "defaults: {audit_columns: {_a: x}}\n",
    ],
)
def test_other_audit_column_shapes_leave_the_document(defaults: str) -> None:
    result = _migrate(defaults)
    assert result.status == "left_v1"
    assert [i.code for i in result.issues] == ["CLI201"]
    assert "audit_columns" in result.issues[0].message


def test_inline_audit_columns_are_untouched() -> None:
    body = "threads:\n  - name: t\n    defaults:\n      audit_columns:\n        _a: x\n"
    assert _out(body) == body


# --- rule 12: execution.log_level and execution.trace ---


def test_execution_with_nothing_else_becomes_telemetry_in_place() -> None:
    body = "execution:  # nightly logging\n  log_level: verbose  # chatty\n  trace: false\n"
    assert _out(body) == (
        "telemetry:  # nightly logging\n  level: verbose  # chatty\n  spans: false\n"
    )


def test_other_execution_keys_stay_and_telemetry_follows() -> None:
    body = (
        "execution:\n"
        "  trace: false\n"
        "  max_parallel_threads: 2\n"
        "  # a note\n"
        "  log_level: debug\n"
        "  capture_samples:\n"
        "    rows: 10\n"
        "\n"
        "threads: []\n"
    )
    assert _out(body) == (
        "execution:\n"
        "  max_parallel_threads: 2\n"
        "  # a note\n"
        "  capture_samples:\n"
        "    rows: 10\n"
        "telemetry:\n"
        "  spans: false\n"
        "  level: debug\n"
        "\n"
        "threads: []\n"
    )


def test_moved_last_lines_and_endings() -> None:
    raw = 'config_version: "1.0"\r\nexecution:\r\n  max_parallel_threads: 2\r\n  trace: true'
    result = migrate_document("w.weave", raw)
    assert result.output == (
        'kind: weave\r\nconfig_version: "2.0"\r\n'
        "execution:\r\n  max_parallel_threads: 2\r\ntelemetry:\r\n  spans: true"
    )


def test_a_reference_in_a_moved_value_is_rewritten() -> None:
    body = "execution:\n  log_level: ${level}\n  retries: 1\n"
    assert _out(body) == ("execution:\n  retries: 1\ntelemetry:\n  level: ${param.level}\n")


def test_execution_without_logging_keys_is_untouched() -> None:
    body = "execution:\n  max_parallel_threads: 2\n"
    assert _out(body) == body


@pytest.mark.parametrize(
    "execution",
    [
        "execution: {log_level: debug}\n",
        "execution:\n  log_level:\n    debug\n",
        'execution:\n  "trace": true\n',
        '"execution":\n  trace: true\n',
        "execution:\n  trace: true\ntelemetry:\n  level: info\n",
    ],
)
def test_other_execution_shapes_leave_the_document(execution: str) -> None:
    result = _migrate(execution)
    assert result.status == "left_v1"
    assert [i.code for i in result.issues] == ["CLI201"]
    assert "execution" in result.issues[0].message or "telemetry" in result.issues[0].message


def test_inline_execution_is_untouched() -> None:
    body = "threads:\n  - name: t\n    execution:\n      log_level: debug\n"
    assert _out(body) == body
