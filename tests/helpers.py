"""Shared helpers for building weevr projects in tests."""

from __future__ import annotations

import uuid
from pathlib import Path

import yaml

from weevr_cli.documents import kind_from_extension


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


def write_doc(path: Path, text: str) -> Path:
    """Write a weevr document, declaring its kind from the extension when the text doesn't.

    Lets a test give just a document's body: ``a.thread`` gets ``kind: thread``.

    Args:
        path: Where to write (parent folders are created).
        text: The document's YAML.

    Returns:
        ``path``.
    """
    kind = kind_from_extension(path)
    if kind is not None and not text.startswith("kind:"):
        text = f"kind: {kind}\n{text}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
