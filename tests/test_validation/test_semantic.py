"""Tests for post-load semantic and plan-time checks."""

from __future__ import annotations

from pathlib import Path

import pytest
from weevr.diagnostics import diagnostic as make_diagnostic
from weevr.result import LoadedConfig, PlanIssue

from tests.helpers import write_doc, write_weevr_yaml
from weevr_cli.validation.engine import validate_file
from weevr_cli.validation.results import ValidationIssue
from weevr_cli.validation.semantic import check_resolved, check_resolved_tree


def _write(root: Path, rel: str, text: str) -> Path:
    """Write a document under a project root, declaring its kind from the extension."""
    if not (root / "weevr.yaml").exists():
        write_weevr_yaml(root)
    return write_doc(root / rel, text)


def _thread(source: str, target: str, extra: str = "") -> str:
    return (
        'config_version: "2.0"\n'
        f"sources: {{main: {{type: delta, alias: {source}}}}}\n"
        f"target: {{alias: {target}}}\n"
        f"{extra}"
    )


def _weave(*refs: str, extra: str = "") -> str:
    lines = "".join(f"  - ref: {r}\n" for r in refs)
    return f'config_version: "2.0"\nthreads:\n{lines}{extra}'


_INCLUSIVE_APPEND = (
    "load: {mode: incremental_watermark, watermark_column: ts, watermark_type: timestamp,"
    " watermark_inclusive: true}\n"
    "write: {mode: append}\n"
)

_WATERMARK_OVERWRITE = (
    "load: {mode: incremental_watermark, watermark_column: ts, watermark_type: timestamp}\n"
    "write: {mode: overwrite}\n"
)


def test_clean_weave_has_no_issues(tmp_path: Path) -> None:
    _write(tmp_path, "s/a.thread", _thread("silver.raw", "silver.a"))
    _write(
        tmp_path,
        "s/full.thread",
        _thread("silver.a", "silver.b", "load: {mode: full}\nwrite: {mode: overwrite}\n"),
    )
    inline = (
        "  - name: inline_one\n"
        '    config_version: "2.0"\n'
        "    sources: {main: {type: delta, alias: silver.b}}\n"
        "    target: {alias: silver.c}\n"
    )
    path = _write(tmp_path, "w.weave", _weave("s/a.thread", "s/full.thread", extra=inline))
    assert check_resolved(path, project_root=tmp_path) == []


def test_watermark_with_overwrite_is_error_on_thread_file(tmp_path: Path) -> None:
    """weevr-core 2 rejects this at load, so the plan-time pass adds nothing."""
    _write(tmp_path, "s/inc.thread", _thread("silver.raw", "silver.inc", _WATERMARK_OVERWRITE))
    path = _write(tmp_path, "w.weave", _weave("s/inc.thread"))
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "C482", "s/inc.thread")]
    assert check_resolved(path, project_root=tmp_path) == []


def test_inline_thread_issue_goes_on_weave_file(tmp_path: Path) -> None:
    inline = (
        "  - name: inc\n"
        '    config_version: "2.0"\n'
        "    sources: {main: {type: delta, alias: silver.raw}}\n"
        "    target: {alias: silver.inc}\n"
        "    load: {mode: incremental_watermark, watermark_column: ts, watermark_type: timestamp}\n"
        "    write: {mode: overwrite}\n"
    )
    path = _write(tmp_path, "w.weave", 'config_version: "2.0"\nthreads:\n' + inline)
    issues = validate_file(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "C482", "w.weave")]


def test_thread_scoped_execution_is_warning(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "s/a.thread",
        _thread("silver.raw", "silver.a", "execution: {max_parallel_threads: 2}\n"),
    )
    path = _write(tmp_path, "w.weave", _weave("s/a.thread"))
    issues = check_resolved(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("warning", "C491", "s/a.thread")]


def test_same_target_writers_without_order_is_error(tmp_path: Path) -> None:
    _write(tmp_path, "s/a.thread", _thread("silver.one", "silver.same"))
    _write(tmp_path, "s/b.thread", _thread("silver.two", "silver.same"))
    path = _write(tmp_path, "w.weave", _weave("s/a.thread", "s/b.thread"))
    issues = check_resolved(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "D102", "w.weave")]
    assert "silver.same" in issues[0].message


def test_dependency_cycle_is_error(tmp_path: Path) -> None:
    _write(tmp_path, "s/a.thread", _thread("silver.z", "silver.x"))
    _write(tmp_path, "s/b.thread", _thread("silver.x", "silver.y"))
    _write(tmp_path, "s/c.thread", _thread("silver.y", "silver.z"))
    path = _write(tmp_path, "w.weave", _weave("s/a.thread", "s/b.thread", "s/c.thread"))
    issues = check_resolved(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "D101", "w.weave")]


def test_loom_attributes_plan_issue_to_weave_file(tmp_path: Path) -> None:
    _write(tmp_path, "s/a.thread", _thread("silver.one", "silver.same"))
    _write(tmp_path, "s/b.thread", _thread("silver.two", "silver.same"))
    _write(tmp_path, "w/bad.weave", _weave("s/a.thread", "s/b.thread"))
    _write(tmp_path, "s/c.thread", _thread("silver.raw", "silver.c"))
    _write(tmp_path, "good.weave", _weave("s/c.thread"))
    path = _write(
        tmp_path,
        "daily.loom",
        'config_version: "2.0"\nweaves:\n  - ref: w/bad.weave\n  - ref: good.weave\n',
    )
    issues = check_resolved(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file) for i in issues] == [("error", "D102", "w/bad.weave")]


def test_config_that_fails_to_load_has_no_stage2_issues(tmp_path: Path) -> None:
    path = _write(tmp_path, "w.weave", _weave("missing.thread"))
    assert check_resolved(path, project_root=tmp_path) == []


def _with_plan_issues(monkeypatch: pytest.MonkeyPatch, plan_issues: list[PlanIssue]) -> None:
    """Make every resolved load report ``plan_issues`` from its plan checks."""
    monkeypatch.setattr(LoadedConfig, "validate_plans", lambda self: plan_issues)


def test_plan_issue_without_diagnostic_is_generic_plan_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path, "s/a.thread", _thread("silver.raw", "silver.a"))
    path = _write(tmp_path, "w.weave", _weave("s/a.thread"))
    _with_plan_issues(monkeypatch, [PlanIssue("w", "planner gave up", None)])
    issues = check_resolved(path, project_root=tmp_path)
    assert [(i.severity, i.code, i.file, i.message) for i in issues] == [
        ("error", "D100", "w.weave", "planner gave up")
    ]


def test_plan_issue_from_another_file_drops_its_position(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A plan issue goes on the weave; a line in the thread file would point at the wrong place."""
    thread = _write(tmp_path, "s/a.thread", _thread("silver.raw", "silver.a"))
    path = _write(tmp_path, "w.weave", _weave("s/a.thread"))
    cycle = make_diagnostic("D101", "cycle", file=str(thread), pointer="/target", line=3, column=9)
    _with_plan_issues(monkeypatch, [PlanIssue("w", "cycle", None, cycle)])
    [issue] = check_resolved(path, project_root=tmp_path)
    assert (issue.code, issue.file) == ("D101", "w.weave")
    assert (issue.line, issue.column, issue.pointer, issue.location) == (None, None, None, None)


def test_plan_issue_on_the_weave_file_keeps_its_position(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path, "s/a.thread", _thread("silver.raw", "silver.a"))
    path = _write(tmp_path, "w.weave", _weave("s/a.thread"))
    cycle = make_diagnostic("D101", "cycle", file=str(path), pointer="/threads", line=3, column=1)
    _with_plan_issues(monkeypatch, [PlanIssue("w", "cycle", None, cycle)])
    [issue] = check_resolved(path, project_root=tmp_path)
    assert (issue.file, issue.line, issue.location) == ("w.weave", 3, "threads")


def _codes(issues: list[ValidationIssue]) -> list[tuple[str, str | None, str]]:
    return [(i.severity, i.code, i.file) for i in issues]


def test_thread_load_warning_is_reported_once_on_thread_file(tmp_path: Path) -> None:
    _write(tmp_path, "s/inc.thread", _thread("silver.raw", "silver.inc", _INCLUSIVE_APPEND))
    path = _write(tmp_path, "w.weave", _weave("s/inc.thread"))
    issues = check_resolved(path, project_root=tmp_path)
    assert _codes(issues) == [("warning", "C484", "s/inc.thread")]


def test_aliased_thread_load_warning_is_on_thread_file(tmp_path: Path) -> None:
    _write(tmp_path, "s/inc.thread", _thread("silver.raw", "silver.inc", _INCLUSIVE_APPEND))
    path = _write(
        tmp_path,
        "w.weave",
        'config_version: "2.0"\nthreads:\n  - ref: s/inc.thread\n    as: renamed\n',
    )
    issues = check_resolved(path, project_root=tmp_path)
    assert _codes(issues) == [("warning", "C484", "s/inc.thread")]


def test_inline_thread_load_warning_stays_on_weave_file(tmp_path: Path) -> None:
    inline = (
        "  - name: inc\n"
        '    config_version: "2.0"\n'
        "    sources: {main: {type: delta, alias: silver.raw}}\n"
        "    target: {alias: silver.inc}\n"
        "    load: {mode: incremental_watermark, watermark_column: ts, watermark_type: timestamp,"
        " watermark_inclusive: true}\n"
        "    write: {mode: append}\n"
    )
    path = _write(tmp_path, "w.weave", 'config_version: "2.0"\nthreads:\n' + inline)
    issues = check_resolved(path, project_root=tmp_path)
    assert _codes(issues) == [("warning", "C484", "w.weave")]


def test_loom_load_warning_names_the_thread_file(tmp_path: Path) -> None:
    _write(tmp_path, "s/inc.thread", _thread("silver.raw", "silver.inc", _INCLUSIVE_APPEND))
    _write(tmp_path, "w/one.weave", _weave("s/inc.thread"))
    _write(tmp_path, "w/two.weave", _weave("s/inc.thread"))
    path = _write(
        tmp_path,
        "daily.loom",
        'config_version: "2.0"\nweaves:\n  - ref: w/one.weave\n  - ref: w/two.weave\n',
    )
    issues = check_resolved(path, project_root=tmp_path)
    assert set(_codes(issues)) == {("warning", "C484", "s/inc.thread")}


def test_ambiguous_thread_name_keeps_warning_on_loaded_file(tmp_path: Path) -> None:
    _write(tmp_path, "a/inc.thread", _thread("silver.raw", "silver.one", _INCLUSIVE_APPEND))
    _write(tmp_path, "b/inc.thread", _thread("silver.raw", "silver.two"))
    _write(tmp_path, "w/one.weave", _weave("a/inc.thread"))
    _write(tmp_path, "w/two.weave", _weave("b/inc.thread"))
    path = _write(
        tmp_path,
        "daily.loom",
        'config_version: "2.0"\nweaves:\n  - ref: w/one.weave\n  - ref: w/two.weave\n',
    )
    issues = check_resolved(path, project_root=tmp_path)
    assert _codes(issues) == [("warning", "C484", "daily.loom")]


def test_load_warning_that_names_a_file_keeps_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A warning weevr-core already locates is reported where it says."""
    _write(tmp_path, "s/a.thread", _thread("silver.raw", "silver.a"))
    other = _write(tmp_path, "s/other.thread", _thread("silver.raw", "silver.o"))
    path = _write(tmp_path, "w.weave", _weave("s/a.thread"))
    located = make_diagnostic("C484", "inclusive append", node="a").located(str(other))
    monkeypatch.setattr(LoadedConfig, "diagnostics", property(lambda self: (located,)))
    issues = check_resolved(path, project_root=tmp_path)
    assert _codes(issues) == [("warning", "C484", "s/other.thread")]


def test_thread_loaded_alone_reports_its_own_load_warning(tmp_path: Path) -> None:
    path = _write(tmp_path, "s/inc.thread", _thread("silver.raw", "silver.inc", _INCLUSIVE_APPEND))
    issues, files = check_resolved_tree(path, project_root=tmp_path)
    assert _codes(issues) == [("warning", "C484", "s/inc.thread")]
    assert files == frozenset({"s/inc.thread"})


def test_weave_load_covers_the_files_of_its_threads(tmp_path: Path) -> None:
    _write(tmp_path, "s/a.thread", _thread("silver.raw", "silver.a"))
    _write(tmp_path, "s/b.thread", _thread("silver.a", "silver.b"))
    path = _write(tmp_path, "w.weave", _weave("s/a.thread", "s/b.thread"))
    _, files = check_resolved_tree(path, project_root=tmp_path)
    assert files == frozenset({"w.weave", "s/a.thread", "s/b.thread"})


def test_failed_load_covers_nothing(tmp_path: Path) -> None:
    path = _write(tmp_path, "w.weave", _weave("s/missing.thread"))
    assert check_resolved_tree(path, project_root=tmp_path) == ([], frozenset())
