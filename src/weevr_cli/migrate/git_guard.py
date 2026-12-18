"""The check before migrate rewrites a folder in place: can git undo it?

Migrate edits the user's files. It writes only when the folder is in a git
work tree with nothing uncommitted under it, so ``git restore`` (or
``git checkout``) brings back the v1 project exactly. ``--force`` skips this.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

NOT_IN_GIT = (
    "{folder} is not in a git repository, so this in-place rewrite could not be undone. "
    "Preview it with 'weevr migrate --diff', commit the folder to git or back it up, "
    "then run again, or pass --force."
)
UNCOMMITTED = (
    "{folder} has uncommitted changes ({files}), so git could not undo this rewrite "
    "cleanly. Commit or stash them first, or pass --force."
)
_SHOWN = 5


def guard(folder: Path) -> tuple[str, str] | None:
    """Return ``(message, code)`` when migrate must not write ``folder``, else None.

    Codes: ``not_in_git`` (no git work tree, or no git) and
    ``uncommitted_changes`` (modified or untracked files under the folder).
    """
    try:
        inside = _git(folder, "rev-parse", "--is-inside-work-tree")
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            return NOT_IN_GIT.format(folder=folder.name), "not_in_git"
        status = _git(folder, "status", "--porcelain", "--untracked-files=all", "--", ".")
    except (FileNotFoundError, OSError):
        return NOT_IN_GIT.format(folder=folder.name), "not_in_git"
    if status.returncode != 0:
        return NOT_IN_GIT.format(folder=folder.name), "not_in_git"
    changed = [line[3:] for line in status.stdout.splitlines() if line.strip()]
    if not changed:
        return None
    files = ", ".join(changed[:_SHOWN]) + (
        f" and {len(changed) - _SHOWN} more" if len(changed) > _SHOWN else ""
    )
    return UNCOMMITTED.format(folder=folder.name, files=files), "uncommitted_changes"


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
    )
