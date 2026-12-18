"""What a document's rules need from the rest of the project: files and the scope chain.

A reference is classified in its scope chain (rule 6): the document that
holds it, then the looms and weaves above it, level by level. A parent
names its children by ``ref:`` entries in ``weaves:`` and ``threads:``
lists, and a loom also by weave names (rule 4), which point at
``<name>.weave`` at the project root.
"""

from __future__ import annotations

import posixpath
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

import yaml

from weevr_cli.migrate.detect import Parsed, mapping_entry

_NAME_ONLY_KEYS = frozenset({"name", "condition"})


@dataclass(frozen=True)
class ProjectContext:
    """The project around one document.

    Attributes:
        files: Every file in the project folder, project-relative with ``/``.
        parents: For each document, the documents that reference it.
        params: For each document, the param names its ``params:`` blocks
            declare (its inline weaves' and threads' included).
    """

    files: frozenset[str] = frozenset()
    parents: Mapping[str, frozenset[str]] = field(default_factory=dict)
    params: Mapping[str, frozenset[str]] = field(default_factory=dict)

    def weave_file(self, name: str) -> str | None:
        """The ``<name>.weave`` path at the project root, when that file exists."""
        path = f"{name}.weave"
        return path if path in self.files else None

    def chain(self, path: str) -> list[str]:
        """The scope chain of ``path``: itself, then its parents level by level.

        Each level is sorted by path and each document appears once, so a
        reference cycle ends at the first revisit.
        """
        order = [path]
        seen = {path}
        level = [path]
        while level:
            above = {p for doc in level for p in self.parents.get(doc, ()) if p not in seen}
            level = sorted(above)
            seen.update(level)
            order.extend(level)
        return order


def build_context(
    documents: Mapping[str, Parsed | None], files: frozenset[str] | None = None
) -> ProjectContext:
    """Index the project's documents for the rules.

    Args:
        documents: Each parsed document by project-relative path (None when it
            doesn't parse).
        files: Every file in the project; the documents' paths when None.
    """
    files = files if files is not None else frozenset(documents)
    weave_files = frozenset(p for p in files if p.endswith(".weave"))
    parents: dict[str, set[str]] = {}
    params: dict[str, frozenset[str]] = {}
    for path, parsed in documents.items():
        if parsed is None or not isinstance(parsed.root, yaml.MappingNode):
            continue
        params[path] = declared_params(parsed.root)
        for child in children(parsed.root, files, weave_files):
            if child != path:
                parents.setdefault(child, set()).add(path)
    return ProjectContext(
        files,
        {child: frozenset(of) for child, of in parents.items()},
        params,
    )


def declared_params(root: yaml.Node) -> frozenset[str]:
    """The names declared by ``params:`` at the root and in inline weaves and threads."""
    names: set[str] = set()
    for holder in _holders(root):
        entry = mapping_entry(holder, "params")
        if entry is not None and isinstance(entry[1], yaml.MappingNode):
            names.update(k.value for k, _ in entry[1].value if isinstance(k, yaml.ScalarNode))
    return frozenset(names)


def children(
    root: yaml.Node, files: frozenset[str], weave_files: frozenset[str] = frozenset()
) -> Iterator[str]:
    """The project files a document references: ``ref:`` paths and loom weave names."""
    for holder in _holders(root):
        for key in ("weaves", "threads"):
            entry = mapping_entry(holder, key)
            if entry is None or not isinstance(entry[1], yaml.SequenceNode):
                continue
            for item in entry[1].value:
                target = _target(item, by_name=key == "weaves")
                if target is None:
                    continue
                path, is_name = target
                if is_name:
                    path = f"{path}.weave"
                    if path in weave_files:
                        yield path
                    continue
                path = posixpath.normpath(path.lstrip("/"))
                if path in files:
                    yield path


def _target(item: yaml.Node, *, by_name: bool) -> tuple[str, bool] | None:
    """``(path, False)`` for a ``ref:``, ``(name, True)`` for a weave named by name."""
    if isinstance(item, yaml.ScalarNode):
        return (item.value, True) if by_name and item.tag.endswith(":str") else None
    if not isinstance(item, yaml.MappingNode):
        return None
    ref = mapping_entry(item, "ref")
    if ref is not None:
        value = ref[1]
        if isinstance(value, yaml.ScalarNode) and value.tag.endswith(":str"):
            return value.value, False
        return None
    name = mapping_entry(item, "name")
    if not by_name or name is None or not isinstance(name[1], yaml.ScalarNode):
        return None
    keys = {k.value for k, _ in item.value if isinstance(k, yaml.ScalarNode)}
    return (name[1].value, True) if keys <= _NAME_ONLY_KEYS else None


def _holders(root: yaml.Node) -> Iterator[yaml.Node]:
    """The root and every inline weave or thread below it (they share its chain)."""
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        for key in ("weaves", "threads"):
            entry = mapping_entry(node, key)
            if entry is None or not isinstance(entry[1], yaml.SequenceNode):
                continue
            for item in entry[1].value:
                if isinstance(item, yaml.MappingNode) and mapping_entry(item, "ref") is None:
                    stack.append(item)
