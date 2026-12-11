"""Shared helpers for building weevr projects in tests."""

from __future__ import annotations

import uuid
from pathlib import Path

import yaml


def write_weevr_yaml(root: Path, name: str = "test_project") -> Path:
    """Write a minimal ``weevr.yaml`` at ``root``, making it a project root.

    Args:
        root: Folder to turn into a project root (created if missing).
        name: Project name written to the file.

    Returns:
        Path to the written ``weevr.yaml``.
    """
    root.mkdir(parents=True, exist_ok=True)
    path = root / "weevr.yaml"
    path.write_text(
        yaml.dump(
            {
                "kind": "project",
                "config_version": "2.0",
                "id": str(uuid.uuid4()),
                "name": name,
            }
        ),
        encoding="utf-8",
    )
    return path


def make_v1_layout(root: Path) -> Path:
    """Create a weevr 1.x project layout: a ``*.weevr`` folder with ``.weevr/cli.yaml``.

    Args:
        root: Project folder; its name should end with ``.weevr``.

    Returns:
        The project folder.
    """
    (root / ".weevr").mkdir(parents=True, exist_ok=True)
    (root / ".weevr" / "cli.yaml").write_text(
        yaml.dump({"targets": {"dev": {"workspace_id": "ws-1", "lakehouse_id": "lh-1"}}}),
        encoding="utf-8",
    )
    return root
