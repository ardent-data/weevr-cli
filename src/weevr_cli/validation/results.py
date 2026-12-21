"""Validation result data structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from weevr.diagnostics import Diagnostic

Severity = Literal["error", "warning", "info"]


_SEVERITIES: dict[str, Severity] = {"error": "error", "warning": "warning", "info": "info"}


def pointer_to_location(pointer: str | None) -> str | None:
    """Turn a JSON pointer into the dotted path issues have always used.

    ``/target/mapping_mode`` becomes ``target.mapping_mode``; the root pointer
    and a missing one give ``None``.
    """
    if not pointer:
        return None
    tokens = pointer.lstrip("/").split("/")
    return ".".join(t.replace("~1", "/").replace("~0", "~") for t in tokens)


@dataclass
class ValidationIssue:
    """A single validation finding.

    Attributes:
        severity: "error", "warning" or "info". Only errors fail validation.
        message: Human-readable description of the issue.
        file: Path to the file where the issue was found.
        location: Optional dotted path to the value within the file.
        code: Stable code: weevr-core's (``C103``) or the CLI's (``CLI101``).
        name: Kebab-case label for the code.
        line: 1-based line in ``file``, when known.
        column: 1-based column in ``file``, when known.
        pointer: JSON pointer to the value within ``file``.
        hint: What to change, when known.
        docs_url: Where the code is documented.
        pointer_in_file: Whether ``pointer`` points into ``file``. False when
            the issue was placed on another file (the one being checked)
            because weevr-core named none. Not part of the JSON output.
    """

    severity: Severity
    message: str
    file: str
    location: str | None = None
    code: str | None = None
    name: str | None = None
    line: int | None = None
    column: int | None = None
    pointer: str | None = None
    hint: str | None = None
    docs_url: str | None = None
    pointer_in_file: bool = field(default=False, repr=False)

    @classmethod
    def from_diagnostic(
        cls,
        diagnostic: Diagnostic,
        *,
        file: str,
        severity: Severity | None = None,
        pointer_in_file: bool = False,
    ) -> ValidationIssue:
        """Build an issue from one of weevr-core's diagnostics.

        Args:
            diagnostic: The diagnostic to report.
            file: The file to report it on, as shown to the user.
            severity: Overrides the diagnostic's severity, which is kept
                otherwise (``error``, ``warning`` or ``info``).
            pointer_in_file: Whether ``file`` is the file the diagnostic names.

        Returns:
            The issue.
        """
        if severity is None:
            severity = _SEVERITIES.get(diagnostic.severity.value, "warning")
        return cls(
            severity=severity,
            message=diagnostic.message,
            file=file,
            location=pointer_to_location(diagnostic.pointer),
            code=diagnostic.code,
            name=diagnostic.name,
            line=diagnostic.line,
            column=diagnostic.column,
            pointer=diagnostic.pointer,
            hint=diagnostic.hint or None,
            docs_url=diagnostic.docs_url,
            pointer_in_file=pointer_in_file,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary."""
        return {
            "severity": self.severity,
            "file": self.file,
            "message": self.message,
            "location": self.location,
            "code": self.code,
            "name": self.name,
            "line": self.line,
            "column": self.column,
            "pointer": self.pointer,
            "hint": self.hint,
            "docs_url": self.docs_url,
        }


@dataclass
class ValidationResult:
    """Aggregated validation outcome across one or more files.

    Attributes:
        issues: All validation issues found.
        files_checked: Number of files that were validated.
    """

    issues: list[ValidationIssue] = field(default_factory=list)
    files_checked: int = 0

    @property
    def errors(self) -> list[ValidationIssue]:
        """Return only error-severity issues."""
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        """Return only warning-severity issues."""
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def infos(self) -> list[ValidationIssue]:
        """Return only info-severity issues."""
        return [i for i in self.issues if i.severity == "info"]

    @property
    def is_valid(self) -> bool:
        """True if there are no errors."""
        return len(self.errors) == 0

    def apply_strict(self) -> None:
        """Promote all warnings to errors."""
        for issue in self.issues:
            if issue.severity == "warning":
                issue.severity = "error"

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON output contract structure."""
        return {
            "valid": self.is_valid,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "info": len(self.infos),
            "files_checked": self.files_checked,
            "issues": [i.to_dict() for i in self.issues],
        }
