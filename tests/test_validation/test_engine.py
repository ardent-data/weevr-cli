"""Tests for the weevr-core validation wrapper."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from weevr.diagnostics import Category, Diagnostic, Severity
from weevr.errors import ConfigSchemaError

from tests.helpers import write_doc, write_weevr_yaml
from weevr_cli.validation import engine
from weevr_cli.validation.engine import (
    dedupe_issues,
    issue_from_diagnostic,
    undefined_column_set,
    validate_file,
)
from weevr_cli.validation.results import ValidationIssue

GOOD_THREAD = (
    'config_version: "2.0"\n'
    "sources:\n"
    "  main: {type: delta, alias: silver.raw}\n"
    "target: {alias: silver.good}\n"
)


def _write(root: Path, rel: str, text: str) -> Path:
    """Write a document under a project root, declaring its kind from the extension."""
    if not (root / "weevr.yaml").exists():
        write_weevr_yaml(root)
    return write_doc(root / rel, text)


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
        'config_version: "2.0"\nsources:\n  main: {type: delta, alias: a}\n',
    )
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file, i.location) for i in issues] == [
        ("error", "C101", "no_target.thread", "target")
    ]
    assert (issues[0].line, issues[0].name) == (1, "missing-field")


def test_pydantic_errors_expand_to_one_issue_each(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "types.thread",
        'config_version: "2.0"\n'
        "sources:\n"
        "  main: {type: 123, alias: [1]}\n"
        "target: {alias: 5, mapping_mode: wrong}\n",
    )
    issues = validate_file(path, project_root=tmp_path)
    assert {(i.code, i.location) for i in issues} == {
        ("C102", "sources.main.type"),
        ("C102", "sources.main.alias"),
        ("C102", "target.alias"),
        ("C103", "target.mapping_mode"),
    }
    assert all(i.severity == "error" for i in issues)


def test_missing_declared_param_is_warning(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "param.thread",
        'config_version: "2.0"\n'
        "params: {run_date: {name: run_date, type: string}}\n"
        "sources:\n"
        '  main: {type: delta, alias: "silver.${param.run_date}"}\n'
        "target: {alias: silver.p}\n",
    )
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.location) for i in issues] == [
        ("warning", "P101", "params.run_date")
    ]


def test_unresolved_variable_is_warning(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "var.thread",
        'config_version: "2.0"\n'
        "sources:\n"
        '  main: {type: delta, alias: "${param.missing}"}\n'
        "target: {alias: silver.v}\n",
    )
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code) for i in issues] == [("warning", "P110")]


def test_unknown_variable_namespace_stays_error(tmp_path: Path) -> None:
    """Only a missing run-time value is downgraded; a malformed reference is not."""
    path = _write(
        tmp_path,
        "ns.thread",
        'config_version: "2.0"\n'
        "sources:\n"
        '  main: {type: delta, alias: "${env.missing}"}\n'
        "target: {alias: silver.v}\n",
    )
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code) for i in issues] == [("error", "P112")]


@pytest.mark.parametrize(
    ("name", "text", "code"),
    [
        (
            "ver.thread",
            'config_version: "9.0"\nsources: {main: {type: delta, alias: a}}\ntarget: {alias: b}\n',
            "C203",
        ),
        ("yaml.thread", 'config_version: "2.0"\nsources: [unclosed\n', "C005"),
        (
            "named.thread",
            'config_version: "2.0"\nname: other\n'
            "sources: {main: {type: delta, alias: a}}\ntarget: {alias: b}\n",
            "C205",
        ),
    ],
)
def test_other_config_errors_are_errors(tmp_path: Path, name: str, text: str, code: str) -> None:
    path = _write(tmp_path, name, text)
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", code, name)]


def test_missing_ref_is_reported_on_the_referencing_file(tmp_path: Path) -> None:
    path = _write(tmp_path, "w.weave", 'config_version: "2.0"\nthreads: [{ref: nope.thread}]\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file, i.location) for i in issues] == [
        ("error", "C301", "w.weave", "threads.0.ref")
    ]


def test_child_thread_error_is_attributed_to_child(tmp_path: Path) -> None:
    _write(tmp_path, "staging/bad.thread", 'config_version: "2.0"\nsources: {}\n')
    path = _write(
        tmp_path, "w.weave", 'config_version: "2.0"\nthreads: [{ref: staging/bad.thread}]\n'
    )
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.code, i.file) for i in issues] == [("C101", "staging/bad.thread")]


def test_file_outside_project_uses_given_path(tmp_path: Path) -> None:
    path = _write(tmp_path, "no_target.thread", 'config_version: "2.0"\nsources: {}\n')
    issues = validate_file(path, project_root=None)
    assert issues
    assert {i.file for i in issues} == {str(path)}


def test_broken_ref_outside_project_adds_hint(tmp_path: Path) -> None:
    path = _write(tmp_path, "w.weave", 'config_version: "2.0"\nthreads: [{ref: nope.thread}]\n')
    issues = validate_file(path, project_root=None)
    assert [i.code for i in issues] == ["C301"]
    assert issues[0].hint is not None
    assert "weevr.yaml" in issues[0].hint


def _raise_with(monkeypatch: pytest.MonkeyPatch, exc: Exception) -> None:
    def fake_load_config(*args: object, **kwargs: object) -> None:
        raise exc

    monkeypatch.setattr(engine, "load_config", fake_load_config)


def test_unknown_key_carries_upgrade_hint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _write(tmp_path, "x.thread", GOOD_THREAD)
    unknown = Diagnostic(
        code="C110",
        name="unknown-key",
        severity=Severity.ERROR,
        category=Category.CONFIG,
        message="Unknown key 'shiny'",
        file=str(path),
        pointer="/shiny",
    )
    _raise_with(monkeypatch, ConfigSchemaError("Schema validation failed", diagnostics=[unknown]))
    [issue] = validate_file(path, project_root=tmp_path)
    assert (issue.code, issue.location, issue.file) == ("C110", "shiny", "x.thread")
    assert issue.hint is not None
    assert "pip install --upgrade weevr-core" in issue.hint


def test_failed_load_without_diagnostics_is_still_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path, "x.thread", GOOD_THREAD)
    _raise_with(monkeypatch, ConfigSchemaError("Schema validation failed"))
    assert [
        (i.severity, i.code, i.message) for i in validate_file(path, project_root=tmp_path)
    ] == [("error", "CLI103", "Schema validation failed")]


def test_every_diagnostic_of_a_load_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path, "x.thread", GOOD_THREAD)
    other = _write(tmp_path, "y.thread", GOOD_THREAD)
    first = Diagnostic(
        code="C101", name="missing-field", severity=Severity.ERROR,
        category=Category.CONFIG, message="target is required", file=str(path), pointer="/target",
    )  # fmt: skip
    second = Diagnostic(
        code="P101", name="missing-required-parameter", severity=Severity.ERROR,
        category=Category.CONFIG, message="p is missing", file=str(other), pointer="/params/p",
    )  # fmt: skip
    _raise_with(monkeypatch, ConfigSchemaError("failed", diagnostics=[first, second]))
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [
        ("error", "C101", "x.thread"),
        ("warning", "P101", "y.thread"),
    ]


_PLAIN_THREAD = (
    'config_version: "2.0"\n'
    "sources: {fact: {type: csv, path: data/fact.csv}}\n"
    "target: {path: Tables/fact}\n"
    "write: {mode: overwrite}\n"
)


def test_invalid_pre_step_is_error_on_the_weave(tmp_path: Path) -> None:
    _write(tmp_path, "a/fact.thread", _PLAIN_THREAD)
    weave = _write(
        tmp_path,
        "a/nightly.weave",
        'config_version: "2.0"\n'
        "threads: [{ref: a/fact.thread}]\n"
        "pre_steps:\n"
        "  - {type: quality_gate, name: no_shrink, check: row_count_delta, target: fact,\n"
        "     max_decrease_pct: 10}\n",
    )
    issues = validate_file(weave, project_root=tmp_path)
    assert [(i.severity, i.code, i.file, i.location) for i in issues] == [
        ("error", "C404", "a/nightly.weave", "pre_steps")
    ]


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


def test_dedupe_issues_merges_same_pointer_with_different_messages() -> None:
    a = ValidationIssue(
        "error", "via loom", "t.thread", code="R201", pointer="/sources/raw/c", pointer_in_file=True
    )
    b = ValidationIssue(
        "error",
        "via weave",
        "t.thread",
        code="R201",
        pointer="/sources/raw/c",
        pointer_in_file=True,
    )
    assert dedupe_issues([a, b]) == [a]


def test_dedupe_issues_keeps_fallback_issues_with_different_messages() -> None:
    """A pointer into another file (the issue was placed on the loaded file) isn't a key."""
    a = ValidationIssue("warning", "thread one", "l.loom", code="C491", pointer="/execution")
    b = ValidationIssue("warning", "thread two", "l.loom", code="C491", pointer="/execution")
    assert dedupe_issues([a, b]) == [a, b]


def test_issue_from_diagnostic_marks_whether_the_pointer_is_in_its_file(tmp_path: Path) -> None:
    thread = tmp_path / "t.thread"
    thread.write_text("x: 1\n")
    own = Diagnostic(
        code="C491", name="n", severity=Severity.WARNING, category=Category.CONFIG,
        message="m", file=str(thread), pointer="/execution",
    )  # fmt: skip
    placed = Diagnostic(
        code="C491", name="n", severity=Severity.WARNING, category=Category.CONFIG,
        message="m", file=None, pointer="/execution",
    )  # fmt: skip
    a = issue_from_diagnostic(own, fallback="l.loom", project_root=tmp_path)
    b = issue_from_diagnostic(placed, fallback="l.loom", project_root=tmp_path)
    assert (a.file, a.pointer_in_file) == ("t.thread", True)
    assert (b.file, b.pointer_in_file) == ("l.loom", False)


def test_dedupe_issues_keeps_pointerless_issues_with_different_messages() -> None:
    a = ValidationIssue("error", "via loom", "t.thread", code="R201")
    b = ValidationIssue("error", "via weave", "t.thread", code="R201")
    assert dedupe_issues([a, b]) == [a, b]


def test_dedupe_issues_keeps_different_pointers_and_lines() -> None:
    def issue(pointer: str, line: int) -> ValidationIssue:
        return ValidationIssue(
            "error", "m", "t.thread", code="C103", pointer=pointer, line=line, pointer_in_file=True
        )

    a, b, c = issue("/a", 4), issue("/b", 4), issue("/a", 9)
    assert dedupe_issues([a, b, c]) == [a, b, c]


@pytest.mark.parametrize("ref", ['"/"', '""', "../outside.thread", "/staging/a.thread"])
def test_bad_ref_forms_are_reported_on_the_weave(tmp_path: Path, ref: str) -> None:
    _write(tmp_path, "staging/a.thread", GOOD_THREAD)
    path = _write(tmp_path, "w.weave", f'config_version: "2.0"\nthreads:\n  - ref: {ref}\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.file) for i in issues] == [("error", "w.weave")]


def test_non_utf8_file_is_an_error_not_a_crash(tmp_path: Path) -> None:
    path = tmp_path / "bin.thread"
    path.write_bytes(b"\xff\xfe\x00bad")
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "C003", "bin.thread")]


def test_non_string_ref_is_an_error_not_a_crash(tmp_path: Path) -> None:
    path = _write(tmp_path, "num.loom", 'config_version: "2.0"\nweaves:\n  - ref: 7\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "C304", "num.loom")]


def test_duplicate_weave_names_in_loom_are_error_on_loom(tmp_path: Path) -> None:
    _write(tmp_path, "a/t1.thread", GOOD_THREAD.replace("silver.good", "silver.a"))
    _write(tmp_path, "b/t2.thread", GOOD_THREAD.replace("silver.good", "silver.b"))
    _write(tmp_path, "a/main.weave", 'config_version: "2.0"\nthreads: [{ref: a/t1.thread}]\n')
    _write(tmp_path, "b/main.weave", 'config_version: "2.0"\nthreads: [{ref: b/t2.thread}]\n')
    path = _write(
        tmp_path,
        "daily.loom",
        'config_version: "2.0"\nweaves: [{ref: a/main.weave}, {ref: b/main.weave}]\n',
    )
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "C350", "daily.loom")]


def test_dimension_thread_with_write_mode_is_error_on_thread(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "dim.thread",
        'config_version: "2.0"\n'
        "sources: {main: {type: delta, alias: silver.raw}}\n"
        "target:\n"
        "  alias: gold.dim\n"
        "  dimension:\n"
        "    business_key: [id]\n"
        "    surrogate_key: {name: dim_sk, columns: [id]}\n"
        "write: {mode: overwrite}\n",
    )
    path = _write(tmp_path, "w.weave", 'config_version: "2.0"\nthreads: [{ref: dim.thread}]\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file, i.location) for i in issues] == [
        ("error", "C486", "dim.thread", "write.mode")
    ]


def test_resolve_with_undefined_lookup_is_error_on_thread(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "res.thread",
        'config_version: "2.0"\n'
        "sources: {main: {type: delta, alias: silver.raw}}\n"
        "steps:\n"
        "  - resolve: {name: cust_sk, lookup: missing, match: {cust_id: id}, pk: sk}\n"
        "target: {alias: silver.res}\n",
    )
    path = _write(tmp_path, "w.weave", 'config_version: "2.0"\nthreads: [{ref: res.thread}]\n')
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "R120", "res.thread")]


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
        'config_version: "2.0"\n'
        "sources: {fact: {type: csv, path: data/fact.csv}}\n"
        "steps:\n"
        "  - rename: {column_set: std}\n"
        "target: {path: Tables/fact_b}\n",
    )
    weave = _write(
        tmp_path, "b/sales.weave", 'config_version: "2.0"\nthreads: [{ref: b/fact.thread}]\n'
    )
    [issue] = validate_file(weave, project_root=tmp_path)
    assert issue.code == "R124"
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
