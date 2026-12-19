"""Load a weave or loom together with its resolved children, and read its document tree."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from weevr.config import load_resolved as _core_load_resolved
from weevr.config.document import ResolvedDocument
from weevr.result import LoadedConfig

from weevr_cli.validation.engine import FABRIC_PLACEHOLDERS, display_path


def load_resolved(
    path: Path, *, project_root: Path | None = None, params: dict[str, Any] | None = None
) -> LoadedConfig:
    """Load a thread, weave, or loom with its hydrated child threads and weaves.

    Runs the same load as validation, with the same Fabric placeholders as
    the Fabric context, and keeps the children weevr-core resolved so plans
    can be built from them.

    Args:
        path: The ``.thread``, ``.weave``, or ``.loom`` file.
        project_root: The project root; defaults to the file's directory.
        params: Param values to load with (see ``engine.check_file``).

    Returns:
        The loaded config: its ``document`` tree (every child with the file
        it is written in), its load ``diagnostics``, and ``execution_plan``.

    Raises:
        weevr.errors.WeevError: If the config fails to load.
    """
    return _core_load_resolved(
        path,
        runtime_params=params or None,
        project_root=project_root,
        fabric_context=FABRIC_PLACEHOLDERS,
    )


def source_file(node: ResolvedDocument, project_root: Path | None) -> str | None:
    """The file a node of the tree is written in, project-relative; ``None`` if unknown."""
    if not node.source_ref:
        return None
    return display_path(Path(node.source_ref), project_root)


def _weave_nodes(document: ResolvedDocument) -> dict[str, ResolvedDocument]:
    if document.kind == "weave":
        return {document.name: document}
    if document.kind == "loom":
        return dict(document.children)
    return {}


def weave_files(loaded: LoadedConfig, *, project_root: Path | None) -> dict[str, str]:
    """Each weave's source file, by weave name.

    A weave config maps to its own file. A loom's weaves map to the file each
    is written in: its own file, or the loom's for a weave defined inline.
    Thread configs have no weaves.
    """
    files: dict[str, str] = {}
    for name, node in _weave_nodes(loaded.document).items():
        file = source_file(node, project_root)
        if file is not None:
            files[name] = file
    return files


def own_weave_files(loaded: LoadedConfig, *, project_root: Path) -> dict[str, str]:
    """A loom's weaves that are written in a file of their own, by weave name.

    Weaves defined inline in the loom are left out, as is everything for a
    weave or thread config. Needs the project root: an inline weave is told
    apart by sharing the loom's project-relative path.
    """
    document = loaded.document
    if document.kind != "loom":
        return {}
    loom_file = source_file(document, project_root)
    return {
        name: file
        for name, file in weave_files(loaded, project_root=project_root).items()
        if file != loom_file
    }


def _files_by_name(document: ResolvedDocument, project_root: Path | None) -> dict[str, set[str]]:
    """Every node of the tree, the root included, as name → the files it is written in."""
    files: dict[str, set[str]] = {}
    pending = [document]
    while pending:
        node = pending.pop()
        file = source_file(node, project_root)
        if file is not None:
            files.setdefault(node.name, set()).add(file)
        pending.extend(node.children.values())
    return files


def tree_files(loaded: LoadedConfig, *, project_root: Path | None) -> frozenset[str]:
    """Every file a node of the loaded tree is written in, the root's included."""
    return frozenset(
        file for files in _files_by_name(loaded.document, project_root).values() for file in files
    )


def node_files(loaded: LoadedConfig, *, project_root: Path | None) -> dict[str, str]:
    """The source file of each config in the tree whose name points to exactly one file.

    weevr-core reports some load warnings about a thread or weave with only
    its name (``Diagnostic.node``) and no file. This maps such a name back to
    the file the config is written in. A name that more than one file uses
    (two weaves of a loom, each with a thread ``inc`` from a different file) is
    left out, since the warning could belong to either.
    """
    return {
        name: next(iter(files))
        for name, files in _files_by_name(loaded.document, project_root).items()
        if len(files) == 1
    }
