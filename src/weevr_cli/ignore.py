"""Ignore-file parsing for weevr projects.

Two project-wide ignore files are supported. Both are optional, neither takes
precedence over the other, and patterns from both are unioned:

- ``.weevr/ignore`` — lives alongside other weevr config (``cli.yaml``).
- ``.weevrignore`` at the project root — the gitignore-style convention
  familiar from ``.gitignore``, ``.dockerignore``, etc.

The legacy deploy-only file, ``.weevr/deploy-ignore``, is no longer read.
``deploy`` and ``status`` refuse to run while it exists, so its patterns can't
be dropped without anyone noticing; ``validate`` and ``list`` print a notice.

All sources use gitignore-style pattern syntax via ``pathspec``.
"""

from __future__ import annotations

from pathlib import Path

import pathspec

PROJECT_IGNORE_PATH = (".weevr", "ignore")
ROOT_IGNORE_FILENAME = ".weevrignore"
DEPLOY_IGNORE_PATH = (".weevr", "deploy-ignore")


def _read_lines(path: Path) -> list[str]:
    """Read pattern lines from an ignore file. Returns [] if missing."""
    if not path.is_file():
        return []
    return path.read_text(encoding="utf-8").splitlines()


def load_combined_ignore(project_root: Path) -> pathspec.PathSpec:
    """Load the project-wide ignore set every command uses.

    Args:
        project_root: Root directory of the weevr project.

    Returns:
        A ``PathSpec`` matcher over ``.weevr/ignore`` and ``.weevrignore``.
    """
    lines: list[str] = []
    lines.extend(_read_lines(project_root / Path(*PROJECT_IGNORE_PATH)))
    lines.extend(_read_lines(project_root / ROOT_IGNORE_FILENAME))
    return pathspec.PathSpec.from_lines("gitignore", lines)


def has_deploy_ignore(project_root: Path) -> bool:
    """Return True if the legacy ``.weevr/deploy-ignore`` file exists."""
    return (project_root / Path(*DEPLOY_IGNORE_PATH)).is_file()


def deploy_ignore_refusal() -> str:
    """Why ``deploy`` and ``status`` won't run while ``.weevr/deploy-ignore`` exists."""
    return (
        ".weevr/deploy-ignore is no longer read. Move its patterns into .weevr/ignore "
        "or .weevrignore, then delete it."
    )


def deploy_ignore_notice() -> str:
    """The one-line notice ``validate`` and ``list`` print for ``.weevr/deploy-ignore``."""
    return (
        ".weevr/deploy-ignore is no longer read; deploy and status refuse to run until "
        "its patterns are moved into .weevr/ignore or .weevrignore and it is deleted."
    )


def is_ignored(spec: pathspec.PathSpec, relative_path: str) -> bool:
    """Check whether a relative path matches any ignore pattern.

    Args:
        spec: Compiled ``PathSpec`` matcher.
        relative_path: Path relative to project root, forward slashes.

    Returns:
        True if the path should be ignored.
    """
    return spec.match_file(relative_path)
