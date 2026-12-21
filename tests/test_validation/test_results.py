"""Tests for ValidationResult and ValidationIssue data structures."""

from __future__ import annotations

from weevr.diagnostics import Category, Diagnostic, Severity

from weevr_cli.validation.results import ValidationIssue, ValidationResult


def test_validation_result_empty() -> None:
    """Empty result is valid with no issues."""
    result = ValidationResult(issues=[], files_checked=0)
    assert result.is_valid
    assert result.errors == []
    assert result.warnings == []


def test_validation_result_with_errors() -> None:
    """Result with errors is not valid."""
    issues = [
        ValidationIssue(
            severity="error",
            message="Missing required field: config_version",
            file="staging/stg_customers.thread",
        ),
    ]
    result = ValidationResult(issues=issues, files_checked=1)
    assert not result.is_valid
    assert len(result.errors) == 1
    assert len(result.warnings) == 0


def test_validation_result_with_warnings() -> None:
    """Result with only warnings is still valid."""
    issues = [
        ValidationIssue(
            severity="warning",
            message="Orphaned file: not referenced by any weave or loom",
            file="old/unused.thread",
        ),
    ]
    result = ValidationResult(issues=issues, files_checked=1)
    assert result.is_valid
    assert len(result.errors) == 0
    assert len(result.warnings) == 1


def test_strict_mode() -> None:
    """apply_strict promotes warnings to errors."""
    issues = [
        ValidationIssue(
            severity="warning",
            message="Orphaned file",
            file="old/unused.thread",
        ),
    ]
    result = ValidationResult(issues=issues, files_checked=1)
    assert result.is_valid

    result.apply_strict()
    assert not result.is_valid
    assert len(result.errors) == 1
    assert len(result.warnings) == 0
    assert result.issues[0].severity == "error"


def test_validation_issue_location() -> None:
    """ValidationIssue supports optional location field."""
    issue = ValidationIssue(
        severity="error",
        message="Invalid type",
        file="test.thread",
        location="sources.raw_customers.type",
    )
    assert issue.location == "sources.raw_customers.type"


def test_validation_result_to_dict() -> None:
    """to_dict produces the expected JSON-serializable structure."""
    issues = [
        ValidationIssue(severity="error", message="Bad field", file="a.thread"),
        ValidationIssue(severity="warning", message="Orphan", file="b.thread"),
    ]
    result = ValidationResult(issues=issues, files_checked=5)
    data = result.to_dict()
    assert data["valid"] is False
    assert data["errors"] == 1
    assert data["warnings"] == 1
    assert data["files_checked"] == 5
    assert len(data["issues"]) == 2
    assert data["issues"][0]["severity"] == "error"


def _diag(**overrides: object) -> Diagnostic:
    fields: dict[str, object] = {
        "code": "C103",
        "name": "invalid-value",
        "severity": Severity.ERROR,
        "category": Category.CONFIG,
        "message": "Input should be 'auto' or 'explicit'",
        "file": "/p/t.thread",
        "pointer": "/target/mapping_mode",
        "line": 4,
        "column": 30,
        "hint": "Use auto or explicit.",
        "docs_url": "https://example.test/diagnostics/#c103",
    }
    fields.update(overrides)
    return Diagnostic(**fields)  # type: ignore[arg-type]


def test_issue_from_diagnostic_maps_fields() -> None:
    issue = ValidationIssue.from_diagnostic(_diag(), file="t.thread")
    assert issue.to_dict() == {
        "severity": "error",
        "file": "t.thread",
        "message": "Input should be 'auto' or 'explicit'",
        "location": "target.mapping_mode",
        "code": "C103",
        "name": "invalid-value",
        "line": 4,
        "column": 30,
        "pointer": "/target/mapping_mode",
        "hint": "Use auto or explicit.",
        "docs_url": "https://example.test/diagnostics/#c103",
    }


def test_issue_from_diagnostic_root_pointer_has_no_location() -> None:
    assert ValidationIssue.from_diagnostic(_diag(pointer=""), file="t").location is None
    assert ValidationIssue.from_diagnostic(_diag(pointer=None), file="t").location is None


def test_issue_from_diagnostic_pointer_unescapes_tokens() -> None:
    issue = ValidationIssue.from_diagnostic(_diag(pointer="/steps/0/a~1b~0c"), file="t")
    assert issue.location == "steps.0.a/b~c"


def test_issue_from_diagnostic_severity_override_and_info() -> None:
    assert ValidationIssue.from_diagnostic(_diag(), file="t", severity="warning").severity == (
        "warning"
    )
    info = _diag(severity=Severity.INFO)
    assert ValidationIssue.from_diagnostic(info, file="t").severity == "info"
    assert ValidationIssue.from_diagnostic(info, file="t", severity="warning").severity == (
        "warning"
    )
    warning = _diag(severity=Severity.WARNING)
    assert ValidationIssue.from_diagnostic(warning, file="t").severity == "warning"


def test_info_issues_are_counted_and_never_fail() -> None:
    issues = [
        ValidationIssue(severity="info", message="Note", file="a.thread"),
        ValidationIssue(severity="warning", message="Orphan", file="b.thread"),
    ]
    result = ValidationResult(issues=issues, files_checked=2)
    assert [i.message for i in result.infos] == ["Note"]
    assert result.is_valid is True
    data = result.to_dict()
    assert (data["errors"], data["warnings"], data["info"]) == (0, 1, 1)


def test_strict_leaves_info_alone() -> None:
    issues = [
        ValidationIssue(severity="info", message="Note", file="a.thread"),
        ValidationIssue(severity="warning", message="Orphan", file="b.thread"),
    ]
    result = ValidationResult(issues=issues, files_checked=2)
    result.apply_strict()
    assert [i.severity for i in result.issues] == ["info", "error"]
    assert result.to_dict()["info"] == 1


def test_plain_issue_dict_has_every_key() -> None:
    issue = ValidationIssue("warning", "m", "f")
    assert set(issue.to_dict()) == {
        "severity", "file", "message", "location", "code", "name",
        "line", "column", "pointer", "hint", "docs_url",
    }  # fmt: skip
