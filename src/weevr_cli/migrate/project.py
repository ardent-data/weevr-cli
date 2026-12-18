"""Migrating a project folder: every file once, then ``weevr.yaml`` (rule 5).

Everything is computed before anything is written, so a preview and a real
run see the same result, and a failure while computing touches no file.
"""

from __future__ import annotations

import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from weevr_cli.migrate.detect import KIND_BY_SUFFIX, is_migratable_path
from weevr_cli.migrate.document import (
    DocumentResult,
    Problem,
    ProjectContext,
    left_as_v1,
    migrate_document,
)
from weevr_cli.validation.results import ValidationIssue

PROJECT_FILE = "weevr.yaml"
FileStatus = Literal["migrated", "unchanged", "left_v1", "created"]
_NAME_UNSAFE = re.compile(r"[^A-Za-z0-9_]")
_MAX_NAME = 100


@dataclass(frozen=True)
class FileResult:
    """One file's outcome: its project-relative path, status, and the rules applied."""

    file: str
    status: FileStatus
    rules: tuple[int, ...] = ()


@dataclass
class Migration:
    """A computed migration of one folder.

    Attributes:
        root: The project folder.
        files: Every file's outcome, sorted by path (``weevr.yaml`` included).
        outputs: New bytes for each file that changes or is created.
        originals: The current bytes of each file in ``outputs`` that exists.
        created: Files the migration adds.
        issues: Report items, in file order.
    """

    root: Path
    files: list[FileResult] = field(default_factory=list)
    outputs: dict[str, bytes] = field(default_factory=dict)
    originals: dict[str, bytes] = field(default_factory=dict)
    created: list[str] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def left_v1(self) -> bool:
        """Whether any weevr document had to stay a v1 document."""
        return any(f.status == "left_v1" for f in self.files)


def project_name(folder: str) -> str:
    """The project ``name`` rule 5 derives from the folder's name."""
    name = folder[: -len(".weevr")] if folder.endswith(".weevr") else folder
    name = _NAME_UNSAFE.sub("_", name)
    if not name:
        return "project"
    if not name[0].isalpha() or not name[0].isascii():
        name = f"project_{name}"
    return name[:_MAX_NAME]


def plan_migration(root: Path, *, project_id: str | None = None) -> Migration:
    """Compute the migration of the project folder ``root``; nothing is written.

    Args:
        root: The v1 project folder; it becomes the v2 project root.
        project_id: The ``id`` for a new ``weevr.yaml``; a fresh UUID4 when
            None. Tests pass a fixed one to compare with golden files.

    Returns:
        The outcome per file, the new contents, and the report items.
    """
    migration = Migration(root)
    paths = sorted(p for p in root.rglob("*") if p.is_file())
    context = ProjectContext(frozenset(p.relative_to(root).as_posix() for p in paths))
    for path in paths:
        rel = path.relative_to(root).as_posix()
        if not is_migratable_path(rel):
            migration.files.append(FileResult(rel, "unchanged"))
            continue
        data = path.read_bytes()
        result = _migrate_bytes(rel, data, context)
        migration.files.append(FileResult(rel, result.status, result.rules))
        migration.issues.extend(result.issues)
        if result.output is not None:
            migration.outputs[rel] = result.output.encode("utf-8")
            migration.originals[rel] = data
    if not (root / PROJECT_FILE).exists():
        content = (
            f'kind: project\nconfig_version: "2.0"\n'
            f"id: {project_id or str(uuid.uuid4())}\nname: {project_name(root.name)}\n"
        )
        migration.outputs[PROJECT_FILE] = content.encode("utf-8")
        migration.created.append(PROJECT_FILE)
        migration.files.append(FileResult(PROJECT_FILE, "created", (5,)))
        migration.files.sort(key=lambda f: f.file)
    return migration


def _migrate_bytes(rel: str, data: bytes, context: ProjectContext) -> DocumentResult:
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError:
        if Path(rel).suffix.lower() in KIND_BY_SUFFIX:
            return left_as_v1(rel, [Problem("the file isn't UTF-8 text")])
        return DocumentResult(rel, "unchanged", None)
    return migrate_document(rel, raw, context)


def write_migration(migration: Migration) -> list[str]:
    """Write every changed or created file, each one atomically.

    Returns:
        The project-relative paths written, sorted.

    Raises:
        OSError: When a file can't be written; files written before it stay
            written, and the one that failed is untouched.
    """
    written: list[str] = []
    for rel in sorted(migration.outputs):
        target = migration.root / rel
        handle, temp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(migration.outputs[rel])
            if target.exists():
                os.chmod(temp, target.stat().st_mode & 0o777)
            os.replace(temp, target)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
        written.append(rel)
    return written
