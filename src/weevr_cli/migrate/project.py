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

from weevr_cli.migrate.defaults import with_conversions
from weevr_cli.migrate.detect import KIND_BY_SUFFIX, Parsed, is_migratable_path
from weevr_cli.migrate.document import (
    DocumentResult,
    Problem,
    Rewrite,
    left_as_v1,
    migrate_document,
)
from weevr_cli.migrate.lines import Text
from weevr_cli.migrate.scope import ProjectContext, build_context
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
        rewrites: The references given a namespace, in file order.
    """

    root: Path
    files: list[FileResult] = field(default_factory=list)
    outputs: dict[str, bytes] = field(default_factory=dict)
    originals: dict[str, bytes] = field(default_factory=dict)
    created: list[str] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    rewrites: list[Rewrite] = field(default_factory=list)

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
    paths, links = _walk(root)
    contents = {
        rel: path.read_bytes()
        for rel, path in sorted(paths.items())
        if rel not in links and is_migratable_path(rel)
    }
    documents = {rel: _parse(data) for rel, data in contents.items()}
    context = with_conversions(build_context(documents, frozenset(paths)), documents)
    for rel in sorted(paths):
        if rel not in contents:
            migration.files.append(FileResult(rel, "unchanged"))
            continue
        data = contents[rel]
        result = _migrate_bytes(rel, data, context)
        migration.files.append(FileResult(rel, result.status, result.rules))
        migration.issues.extend(result.issues)
        migration.rewrites.extend(result.rewrites)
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


def _walk(root: Path) -> tuple[dict[str, Path], frozenset[str]]:
    """The project's files by relative path, and which of them are symlinks.

    Dot-folders (``.git`` and the like) are never migrated, so they aren't
    entered. Symlinked folders aren't followed, and symlinked files are listed
    but never read or replaced: what they point at may sit outside the project.
    """
    paths: dict[str, Path] = {}
    links: set[str] = set()
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        here = Path(folder)
        for name in files:
            path = here / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                links.add(rel)
                paths[rel] = path
            elif path.is_file():
                paths[rel] = path
    return paths, frozenset(links)


def _parse(data: bytes) -> Parsed | None:
    try:
        return Parsed.of(Text.parse(data.decode("utf-8")))
    except UnicodeDecodeError:
        return None


def _migrate_bytes(rel: str, data: bytes, context: ProjectContext) -> DocumentResult:
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError:
        if Path(rel).suffix.lower() in KIND_BY_SUFFIX:
            return left_as_v1(rel, [Problem("the file isn't UTF-8 text")])
        return DocumentResult(rel, "unchanged", None)
    return migrate_document(rel, raw, context)


class WriteFailed(Exception):
    """A file couldn't be written; the ones before it were.

    Attributes:
        file: The project-relative path that failed; it is untouched.
        written: The paths written before it, sorted.
        error: The underlying error.
    """

    def __init__(self, file: str, written: list[str], error: OSError) -> None:
        """Record the file that failed, what came before it, and why."""
        self.file = file
        self.written = written
        self.error = error
        super().__init__(f"{file}: {error.strerror or error}")


def write_migration(migration: Migration) -> list[str]:
    """Write every changed or created file, each one atomically.

    A changed file keeps its permissions; a new one gets the default mode the
    umask allows, as any other file the user creates would.

    Returns:
        The project-relative paths written, sorted.

    Raises:
        WriteFailed: When a file can't be written; files written before it
            stay written, and the one that failed is untouched.
    """
    written: list[str] = []
    new_mode = 0o666 & ~_umask()
    for rel in sorted(migration.outputs):
        target = migration.root / rel
        try:
            _write_file(target, migration.outputs[rel], new_mode)
        except OSError as error:
            raise WriteFailed(rel, written, error) from error
        written.append(rel)
    return written


def _write_file(target: Path, content: bytes, new_mode: int) -> None:
    handle, temp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
        mode = target.stat().st_mode & 0o777 if target.exists() else new_mode
        os.chmod(temp, mode)
        os.replace(temp, target)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def _umask() -> int:
    """The process umask; reading it means setting it, so it is put straight back."""
    mask = os.umask(0o022)
    os.umask(mask)
    return mask
