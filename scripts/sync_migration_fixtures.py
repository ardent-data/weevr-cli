"""Copy weevr's v1 to v2 migration fixtures into tests/fixtures/migration.

The fixtures are weevr's: a v1 project, its expected v2 result, and the
resolved values the variable rules must produce. weevr-cli's migrate is
tested against them byte for byte, so the copy is pinned to one weevr commit,
recorded in tests/fixtures/migration/SOURCE.

Usage:
    uv run python scripts/sync_migration_fixtures.py <weevr git ref>
"""

from __future__ import annotations

import json
import shutil
import sys
import urllib.request
from pathlib import Path

REPO = "ardent-data/weevr"
PREFIX = "tests/fixtures/migration/"
DEST = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "migration"


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "weevr-cli-fixture-sync"})
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - fixed host
        return response.read()


def main(ref: str) -> None:
    """Replace the fixture copy with the files at ``ref`` and record the commit."""
    commit = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits/{ref}"))["sha"]
    tree = json.loads(_get(f"https://api.github.com/repos/{REPO}/git/trees/{commit}?recursive=1"))
    paths = [
        entry["path"]
        for entry in tree["tree"]
        if entry["type"] == "blob" and entry["path"].startswith(PREFIX)
    ]
    if not paths:
        raise SystemExit(f"No files under {PREFIX} at {ref}")
    if DEST.exists():
        shutil.rmtree(DEST)
    for path in paths:
        target = DEST / path[len(PREFIX) :]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_get(f"https://raw.githubusercontent.com/{REPO}/{commit}/{path}"))
    (DEST / "SOURCE").write_text(
        f"https://github.com/{REPO}/tree/{commit}/{PREFIX.rstrip('/')}\n"
        "Copied by scripts/sync_migration_fixtures.py; do not edit by hand.\n",
        encoding="utf-8",
    )
    print(f"{len(paths)} files from {REPO}@{commit[:12]}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
