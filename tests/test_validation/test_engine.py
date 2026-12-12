"""Tests for the weevr-core validation wrapper."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator
from pydantic_core import PydanticCustomError
from weevr.errors import ConfigSchemaError

from tests.helpers import write_weevr_yaml
from weevr_cli.validation import engine
from weevr_cli.validation.engine import dedupe_issues, undefined_column_set, validate_file
from weevr_cli.validation.results import ValidationIssue

GOOD_THREAD = (
    'config_version: "1.0"\n'
    "sources:\n"
    "  main: {type: delta, alias: silver.raw}\n"
    "target: {alias: silver.good}\n"
)


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_valid_thread_has_no_issues(tmp_path: Path) -> None:
    path = _write(tmp_path, "good.thread", GOOD_THREAD)
    assert validate_file(path, project_root=tmp_path) == []


def test_fabric_references_load_without_warnings(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = _write(
        tmp_path,
        "fab.thread",
        "kind: thread\n"
        'config_version: "2.0"\n'
        "sources:\n"
        "  main: {type: delta, alias: silver.raw}\n"
        'target: {path: "abfss://${fabric.workspace_id}@x/${fabric.lakehouse_id}/Tables/t"}\n',
    )
    write_weevr_yaml(tmp_path)
    with caplog.at_level(logging.WARNING, logger="weevr"):
        assert validate_file(path, project_root=tmp_path) == []
    # Neither "left unresolved" (no Fabric context) nor "supplied but nothing
    # declares or references it" (a stray runtime param).
    assert [r.getMessage() for r in caplog.records if r.name.startswith("weevr")] == []


def test_fabric_placeholders_do_not_hide_later_errors(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "fab.thread",
        "kind: thread\n"
        'config_version: "2.0"\n'
        "sources:\n"
        "  main: {type: delta, alias: silver.raw}\n"
        'target: {path: "abfss://${fabric.workspace_id}@x/t", mapping_mode: wrong}\n',
    )
    write_weevr_yaml(tmp_path)
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.location) for i in issues] == [("error", "target.mapping_mode")]


def test_missing_required_field_is_error_with_location(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "no_target.thread",
        'config_version: "1.0"\nsources:\n  main: {type: delta, alias: a}\n',
    )
    issues = validate_file(path, project_root=tmp_path)
    assert len(issues) == 1
    assert issues[0].severity == "error"
    assert issues[0].location == "target"
    assert issues[0].file == "no_target.thread"
    assert issues[0].message == "Field required"


def test_pydantic_errors_expand_to_one_issue_each(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "types.thread",
        'config_version: "1.0"\n'
        "sources:\n"
        "  main: {type: 123, alias: [1]}\n"
        "target: {alias: 5, mapping_mode: wrong}\n",
    )
    issues = validate_file(path, project_root=tmp_path)
    assert {i.location for i in issues} == {
        "sources.main.type",
        "sources.main.alias",
        "target.alias",
        "target.mapping_mode",
    }
    assert all(i.severity == "error" for i in issues)


def test_missing_declared_param_is_warning(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "param.thread",
        'config_version: "1.0"\n'
        "params: {run_date: {type: string}}\n"
        "sources:\n"
        '  main: {type: delta, alias: "silver.${param.run_date}"}\n'
        "target: {alias: silver.p}\n",
    )
    issues = validate_file(path, project_root=tmp_path)
    assert len(issues) == 1
    assert issues[0].severity == "warning"
    assert issues[0].location == "run_date"
    assert "Required parameter 'run_date'" in issues[0].message


def test_unresolved_variable_is_warning(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "var.thread",
        'config_version: "1.0"\n'
        "sources:\n"
        '  main: {type: delta, alias: "${env.missing}"}\n'
        "target: {alias: silver.v}\n",
    )
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.location) for i in issues] == [("warning", "env.missing")]


@pytest.mark.parametrize(
    ("name", "text", "fragment"),
    [
        (
            "ver.thread",
            'config_version: "9.0"\nsources: {main: {type: delta, alias: a}}\ntarget: {alias: b}\n',
            "Unsupported thread config version",
        ),
        ("yaml.thread", 'config_version: "1.0"\nsources: [unclosed\n', "Invalid YAML syntax"),
        (
            "named.thread",
            'config_version: "1.0"\nname: other\n'
            "sources: {main: {type: delta, alias: a}}\ntarget: {alias: b}\n",
            "does not match filename stem",
        ),
    ],
)
def test_other_config_errors_are_errors(
    tmp_path: Path, name: str, text: str, fragment: str
) -> None:
    path = _write(tmp_path, name, text)
    issues = validate_file(path, project_root=tmp_path)
    assert len(issues) == 1
    assert issues[0].severity == "error"
    assert issues[0].file == name
    assert fragment in issues[0].message


def test_missing_ref_is_reported_on_the_referencing_file(tmp_path: Path) -> None:
    path = _write(tmp_path, "w.weave", 'config_version: "1.0"\nthreads: [{ref: nope.thread}]\n')
    issues = validate_file(path, project_root=tmp_path)
    assert len(issues) == 1
    assert issues[0].severity == "error"
    assert issues[0].file == "w.weave"
    assert "nope.thread" in issues[0].message


def test_child_thread_error_is_attributed_to_child(tmp_path: Path) -> None:
    _write(tmp_path, "staging/bad.thread", 'config_version: "1.0"\nsources: {}\n')
    path = _write(
        tmp_path, "w.weave", 'config_version: "1.0"\nthreads: [{ref: staging/bad.thread}]\n'
    )
    issues = validate_file(path, project_root=tmp_path)
    assert issues
    assert {i.file for i in issues} == {"staging/bad.thread"}


def test_file_outside_project_uses_given_path(tmp_path: Path) -> None:
    path = _write(tmp_path, "no_target.thread", 'config_version: "1.0"\nsources: {}\n')
    issues = validate_file(path, project_root=None)
    assert issues
    assert {i.file for i in issues} == {str(path)}


def test_broken_ref_outside_project_adds_hint(tmp_path: Path) -> None:
    path = _write(tmp_path, "w.weave", 'config_version: "1.0"\nthreads: [{ref: nope.thread}]\n')
    issues = validate_file(path, project_root=None)
    assert len(issues) == 1
    assert ".weevr project" in issues[0].message


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str


def test_unknown_field_error_carries_upgrade_hint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path, "x.thread", GOOD_THREAD)
    with pytest.raises(ValidationError) as exc_info:
        _Strict.model_validate({"name": "a", "shiny": 1})
    cause = exc_info.value

    def fake_load_config(*args: object, **kwargs: object) -> None:
        raise ConfigSchemaError("Schema validation failed", cause=cause, file_path=str(path))

    monkeypatch.setattr(engine, "load_config", fake_load_config)
    issues = validate_file(path, project_root=tmp_path)
    assert len(issues) == 1
    assert issues[0].location == "shiny"
    assert "pip install --upgrade weevr-core" in issues[0].message


_PLAIN_THREAD = (
    'config_version: "1.0"\n'
    "sources: {fact: {type: csv, path: data/fact.csv}}\n"
    "target: {path: Tables/fact}\n"
    "write: {mode: overwrite}\n"
)


def test_value_error_prefix_is_dropped(tmp_path: Path) -> None:
    _write(tmp_path, "a/fact.thread", _PLAIN_THREAD)
    weave = _write(
        tmp_path,
        "a/nightly.weave",
        'config_version: "1.0"\n'
        "threads: [{ref: a/fact.thread}]\n"
        "pre_steps:\n"
        "  - {type: quality_gate, name: no_shrink, check: row_count_delta, target: fact,\n"
        "     max_decrease_pct: 10}\n",
    )
    issues = validate_file(weave, project_root=tmp_path)
    assert [(i.severity, i.file, i.location) for i in issues] == [
        ("error", "a/nightly.weave", "pre_steps")
    ]
    assert issues[0].message.startswith("pre_steps[0] ('no_shrink'):")


class _Checked(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def _check(cls, value: str) -> str:
        if value == "prefixed":
            raise ValueError("Value error, said twice")
        if value == "custom":
            raise PydanticCustomError("value_error", "no prefix here")
        return value


@pytest.mark.parametrize(
    ("name", "expected"),
    [("prefixed", "Value error, said twice"), ("custom", "no prefix here")],
)
def test_value_error_prefix_is_dropped_once_and_only_when_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, expected: str
) -> None:
    path = _write(tmp_path, "x.thread", GOOD_THREAD)
    with pytest.raises(ValidationError) as exc_info:
        _Checked.model_validate({"name": name})
    cause = exc_info.value
    assert cause.errors()[0]["type"] == "value_error"

    def fake_load_config(*args: object, **kwargs: object) -> None:
        raise ConfigSchemaError("Schema validation failed", cause=cause, file_path=str(path))

    monkeypatch.setattr(engine, "load_config", fake_load_config)
    issues = validate_file(path, project_root=tmp_path)
    assert [i.message for i in issues] == [expected]


def test_unexpected_exceptions_propagate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _write(tmp_path, "x.thread", GOOD_THREAD)

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(engine, "load_config", boom)
    with pytest.raises(RuntimeError):
        validate_file(path, project_root=tmp_path)


def test_dedupe_issues_keeps_first_occurrence() -> None:
    a = ValidationIssue("error", "Field required", "t.thread", "target")
    b = ValidationIssue("error", "Field required", "t.thread", "target")
    c = ValidationIssue("warning", "Field required", "t.thread", "target")
    d = ValidationIssue("error", "Other", "t.thread", None)
    assert dedupe_issues([a, d, b, c]) == [a, d, c]


def test_dedupe_issues_keeps_different_codes_and_lines() -> None:
    a = ValidationIssue("error", "Bad", "t.thread", code="C103", line=4)
    b = ValidationIssue("error", "Bad", "t.thread", code="C110", line=4)
    c = ValidationIssue("error", "Bad", "t.thread", code="C103", line=9)
    assert dedupe_issues([a, b, c, a]) == [a, b, c]


@pytest.mark.parametrize("ref", ['"/"', '""', "../outside.thread", "/staging/a.thread"])
def test_bad_ref_forms_are_reported_on_the_weave(tmp_path: Path, ref: str) -> None:
    _write(tmp_path, "staging/a.thread", GOOD_THREAD)
    path = _write(tmp_path, "w.weave", f'config_version: "1.0"\nthreads:\n  - ref: {ref}\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.file) for i in issues] == [("error", "w.weave")]


def test_non_utf8_file_is_an_error_not_a_crash(tmp_path: Path) -> None:
    path = tmp_path / "bin.thread"
    path.write_bytes(b"\xff\xfe\x00bad")
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.file) for i in issues] == [("error", "bin.thread")]
    assert "UnicodeDecodeError" in issues[0].message


def test_non_string_ref_is_an_error_not_a_crash(tmp_path: Path) -> None:
    path = _write(tmp_path, "num.loom", 'config_version: "1.0"\nweaves:\n  - ref: 7\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.file) for i in issues] == [("error", "num.loom")]


def test_duplicate_weave_names_in_loom_are_error_on_loom(tmp_path: Path) -> None:
    _write(tmp_path, "a/t1.thread", GOOD_THREAD.replace("silver.good", "silver.a"))
    _write(tmp_path, "b/t2.thread", GOOD_THREAD.replace("silver.good", "silver.b"))
    _write(tmp_path, "a/main.weave", 'config_version: "1.0"\nthreads: [{ref: a/t1.thread}]\n')
    _write(tmp_path, "b/main.weave", 'config_version: "1.0"\nthreads: [{ref: b/t2.thread}]\n')
    path = _write(
        tmp_path,
        "daily.loom",
        'config_version: "1.0"\nweaves: [{ref: a/main.weave}, {ref: b/main.weave}]\n',
    )
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.file) for i in issues] == [("error", "daily.loom")]
    assert "Duplicate weave name 'main'" in issues[0].message


def test_dimension_thread_with_write_mode_is_error_on_thread(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "dim.thread",
        'config_version: "1.0"\n'
        "sources: {main: {type: delta, alias: silver.raw}}\n"
        "target:\n"
        "  alias: gold.dim\n"
        "  dimension:\n"
        "    business_key: [id]\n"
        "    surrogate_key: {name: dim_sk, columns: [id]}\n"
        "write: {mode: overwrite}\n",
    )
    path = _write(tmp_path, "w.weave", 'config_version: "1.0"\nthreads: [{ref: dim.thread}]\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.file) for i in issues] == [("error", "dim.thread")]
    assert "write.mode" in issues[0].message


def test_resolve_with_undefined_lookup_is_error_on_thread(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "res.thread",
        'config_version: "1.0"\n'
        "sources: {main: {type: delta, alias: silver.raw}}\n"
        "steps:\n"
        "  - resolve: {name: cust_sk, lookup: missing, match: {cust_id: id}, pk: sk}\n"
        "target: {alias: silver.res}\n",
    )
    path = _write(tmp_path, "w.weave", 'config_version: "1.0"\nthreads: [{ref: res.thread}]\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.file) for i in issues] == [("error", "res.thread")]
    assert "undefined lookup 'missing'" in issues[0].message


def test_hierarchy_variables_in_export_path_are_deferred(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "exp.thread",
        GOOD_THREAD + "exports:\n"
        "  - name: archive\n"
        "    type: parquet\n"
        '    path: "/archive/${loom.name}/${weave.name}/${thread.name}/"\n',
    )
    assert validate_file(path, project_root=tmp_path) == []


def test_import_is_quiet_with_unrelated_src_on_path(tmp_path: Path) -> None:
    src = tmp_path / "src"
    (src / "other").mkdir(parents=True)
    result = subprocess.run(
        [sys.executable, "-W", "error::UserWarning", "-c", "import weevr.config"],
        env={**os.environ, "PYTHONPATH": str(src)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_undefined_column_set_error_names_the_set(tmp_path: Path) -> None:
    """Pins weevr-core's wording: the loom-supplied column set check depends on it."""
    _write(
        tmp_path,
        "b/fact.thread",
        'config_version: "1.0"\n'
        "sources: {fact: {type: csv, path: data/fact.csv}}\n"
        "steps:\n"
        "  - rename: {column_set: std}\n"
        "target: {path: Tables/fact_b}\n",
    )
    weave = _write(
        tmp_path, "b/sales.weave", 'config_version: "1.0"\nthreads: [{ref: b/fact.thread}]\n'
    )
    [issue] = validate_file(weave, project_root=tmp_path)
    assert undefined_column_set(issue.message) == "std"


_UNDEFINED_LOOKUP = (
    "thread 'fact': source 'dim' references undefined lookup 'shared'; available lookups: (none)"
)


@pytest.mark.parametrize(
    "message",
    [
        _UNDEFINED_LOOKUP,
        "Field required",
        "",
    ],
)
def test_other_messages_name_no_column_set(message: str) -> None:
    assert undefined_column_set(message) is None
