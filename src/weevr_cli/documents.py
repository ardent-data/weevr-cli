"""Finding the weevr documents in a folder by their declared kind."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from weevr.config import discover_documents

# Kinds whose documents can also be named by extension (``raw.thread``).
TYPED_KINDS = frozenset({"thread", "weave", "loom", "warp"})


@dataclass(frozen=True)
class Document:
    """A document found under a folder.

    Attributes:
        path: Forward-slash path relative to the folder searched.
        kind: The declared ``kind``, or the kind its extension names when it
            declares none; None for a document with neither.
    """

    path: str
    kind: str | None


def kind_from_extension(path: str | Path) -> str | None:
    """Return the kind a ``.thread``/``.weave``/``.loom``/``.warp`` name implies."""
    kind = PurePosixPath(str(path)).suffix.lower().lstrip(".")
    return kind if kind in TYPED_KINDS else None


def find_documents(root: Path) -> list[Document]:
    """List the documents under ``root``, sorted by path.

    These are the documents weevr-core sees: typed-extension files, and
    ``.yaml``/``.yml`` files declaring a known kind (``weevr.yaml`` is kind
    ``project``). Dot-directories and ``.platform`` files are skipped. A typed
    file without a readable kind keeps the kind its extension names, so it is
    still checked and reported.

    weevr-core parses each candidate file to read its kind, and callers parse
    the documents again for their own checks; for project-sized trees that
    second read is cheap next to loading each document.

    Args:
        root: An existing local folder.

    Returns:
        The documents, sorted by relative path.
    """
    return [
        Document(found.path, found.kind or kind_from_extension(found.path))
        for found in discover_documents(root)
    ]
