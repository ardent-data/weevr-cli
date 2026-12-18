"""Locating the weevr project a command runs in.

A weevr 2.0 project is rooted at the nearest folder holding ``weevr.yaml``,
whatever it is named. A weevr 1.x project (a ``*.weevr`` folder holding
``.weevr/cli.yaml`` and no ``weevr.yaml``) is recognised so commands can stop
with a pointer to migration instead of misreading it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from weevr_cli.config import WEEVR_PROJECT_EXT

PROJECT_FILE = "weevr.yaml"

V1_PROJECT_MESSAGE = (
    "This is a weevr 1.x project (a .weevr folder with .weevr/cli.yaml and no weevr.yaml). "
    "weevr-cli 3.0 works with weevr 2.0 projects, rooted at a folder holding weevr.yaml. "
    "Run 'weevr migrate' to convert it (preview first with 'weevr migrate --diff'), or keep using "
    'weevr-cli 2.0.x for now: pip install "weevr-cli<3".'
)

NOT_FOUND_MESSAGE = (
    "No weevr project found: no weevr.yaml in this folder or any folder above it. "
    "Run 'weevr init' to create one."
)


@dataclass(frozen=True)
class Root:
    """A weevr 2.0 project rooted at ``path`` (the folder holding ``weevr.yaml``)."""

    path: Path


@dataclass(frozen=True)
class V1Layout:
    """A weevr 1.x project layout at ``path``."""

    path: Path


@dataclass(frozen=True)
class NotFound:
    """No project above the starting folder."""


ProjectLocation = Root | V1Layout | NotFound


def is_v1_layout(folder: Path) -> bool:
    """Whether ``folder`` is the root of a weevr 1.x project."""
    return (
        folder.name.endswith(WEEVR_PROJECT_EXT)
        and (folder / ".weevr" / "cli.yaml").is_file()
        and not (folder / PROJECT_FILE).exists()
    )


def locate_project(start: Path | None = None) -> ProjectLocation:
    """Find the project that ``start`` belongs to.

    The root is the nearest folder at or above ``start`` holding ``weevr.yaml``.
    Walking up from ``start`` towards that root (or to the filesystem root when
    there is none), the first weevr 1.x layout met wins over it, so a legacy
    project nested in a 2.0 tree is still reported as legacy.

    Args:
        start: Folder to start from. Defaults to the current directory.

    Returns:
        ``Root``, ``V1Layout`` or ``NotFound``. Never raises.
    """
    # Imported here: weevr-core is slow to import and every command runs this.
    from weevr.config import LocalConfigLocation, find_project_root

    try:
        current = (start if start is not None else Path.cwd()).resolve()
        found = find_project_root(LocalConfigLocation(current))
        root = found.path.resolve() if isinstance(found, LocalConfigLocation) else None

        while current != root:
            if is_v1_layout(current):
                return V1Layout(current)
            parent = current.parent
            if parent == current:
                break
            current = parent
    except (OSError, RuntimeError, ValueError):
        # RuntimeError: a symlink loop on Python 3.12 (OSError from 3.13).
        return NotFound()

    return Root(root) if root is not None else NotFound()


def project_error(location: V1Layout | NotFound) -> tuple[str, str]:
    """Build the error message and code for a location that isn't a project root.

    Args:
        location: A v1 layout or no project.

    Returns:
        ``(message, code)``: ``v1_project`` or ``config_not_found``.
    """
    if isinstance(location, V1Layout):
        return V1_PROJECT_MESSAGE, "v1_project"
    return NOT_FOUND_MESSAGE, "config_not_found"
