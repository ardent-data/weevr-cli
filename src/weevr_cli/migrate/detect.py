"""Which files are v1 documents, and what kind each one is (migration § Scope, rule 1)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath
from typing import Any

import yaml

from weevr_cli.migrate.lines import Text

KIND_BY_SUFFIX = {".thread": "thread", ".weave": "weave", ".loom": "loom", ".warp": "warp"}
YAML_SUFFIXES = frozenset({".yaml", ".yml"})
KINDS = frozenset({"thread", "weave", "loom", "warp", "params"})
_V1_VERSION = re.compile(r"1\.\d+")
_FLOAT_TAG = "tag:yaml.org,2002:float"
STR_TAG = "tag:yaml.org,2002:str"


@dataclass(frozen=True)
class Parsed:
    """A document parsed two ways: the node tree (for positions) and the data.

    Attributes:
        root: The root node, with marks for every key and value.
        data: The same document as plain Python values.
    """

    root: yaml.Node
    data: Any

    @classmethod
    def of(cls, text: Text) -> Parsed | None:
        """Parse ``text``; None when it isn't one YAML document."""
        try:
            root = yaml.compose(text.body, Loader=yaml.SafeLoader)
            data = yaml.safe_load(text.body)
        except yaml.YAMLError:
            return None
        if root is None:
            return None
        return cls(root, data)

    def root_value(self, key: str) -> yaml.Node | None:
        """The value node of a root mapping key, or None."""
        entry = self.root_entry(key)
        return entry[1] if entry else None

    def root_entry(self, key: str) -> tuple[yaml.ScalarNode, yaml.Node] | None:
        """The key and value nodes of a root mapping key, or None."""
        return mapping_entry(self.root, key)

    @cached_property
    def recursive(self) -> bool:
        """Whether an alias sits inside the node it refers to (``x: &a [*a]``)."""
        return _has_cycle(self.root)

    @property
    def is_v1(self) -> bool:
        """Whether the root is a mapping whose ``config_version`` is 1.x."""
        return is_v1_version(self.root_value("config_version"))


def nodes(root: yaml.Node) -> list[tuple[yaml.Node, bool]]:
    """Every node once, in document order, each with whether it is a mapping key.

    A node an alias reaches twice is listed once, so a recursive alias can't
    loop the walk.
    """
    seen: set[int] = set()
    out: list[tuple[yaml.Node, bool]] = []
    stack: list[tuple[yaml.Node, bool]] = [(root, False)]
    while stack:
        node, is_key = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        out.append((node, is_key))
        if isinstance(node, yaml.MappingNode):
            for key, value in reversed(node.value):
                stack.extend(((value, False), (key, True)))
        elif isinstance(node, yaml.SequenceNode):
            stack.extend((item, False) for item in reversed(node.value))
    return out


def _has_cycle(root: yaml.Node) -> bool:
    """Whether a node is reachable from itself; a shared alias alone isn't a cycle."""
    done: set[int] = set()
    on_path: set[int] = set()
    stack: list[tuple[yaml.Node, bool]] = [(root, False)]
    while stack:
        node, leaving = stack.pop()
        if leaving:
            on_path.discard(id(node))
            done.add(id(node))
            continue
        if id(node) in on_path:
            return True
        if id(node) in done:
            continue
        on_path.add(id(node))
        stack.append((node, True))
        if isinstance(node, yaml.MappingNode):
            for key, value in node.value:
                stack.extend(((key, False), (value, False)))
        elif isinstance(node, yaml.SequenceNode):
            stack.extend((item, False) for item in node.value)
    return False


def mapping_entry(node: yaml.Node, key: str) -> tuple[yaml.ScalarNode, yaml.Node] | None:
    """The key and value nodes of ``key`` in a mapping node, or None."""
    if not isinstance(node, yaml.MappingNode):
        return None
    for key_node, value in node.value:
        if isinstance(key_node, yaml.ScalarNode) and key_node.value == key:
            return key_node, value
    return None


def is_v1_version(node: yaml.Node | None) -> bool:
    """Whether a ``config_version`` value is 1.x: ``"1.<minor>"`` or bare ``1.<minor>``."""
    return (
        isinstance(node, yaml.ScalarNode)
        and node.tag in (STR_TAG, _FLOAT_TAG)
        and _V1_VERSION.fullmatch(node.value) is not None
    )


def block_root(parsed: Parsed) -> bool:
    """Whether the root is a block mapping starting at column 0."""
    root = parsed.root
    return (
        isinstance(root, yaml.MappingNode) and not root.flow_style and root.start_mark.column == 0
    )


def detect_kind(path: str, parsed: Parsed | None) -> str | None:
    """The document's kind: from its extension, or from its root keys for YAML.

    The root-key order is v1's: a kind-valued root ``type``, then ``weaves``,
    ``threads``, ``sources``/``target``, then ``config_version`` with any other
    key (params). None when nothing matches.
    """
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in KIND_BY_SUFFIX:
        return KIND_BY_SUFFIX[suffix]
    if parsed is None or not isinstance(parsed.data, dict):
        return None
    data: dict[Any, Any] = parsed.data
    declared = data.get("type")
    if isinstance(declared, str) and declared in KINDS:
        return declared
    if "weaves" in data:
        return "loom"
    if "threads" in data:
        return "weave"
    if "sources" in data or "target" in data:
        return "thread"
    if "config_version" in data and len(data) > 1:
        return "params"
    return None


def is_migratable_path(path: str) -> bool:
    """Whether a project-relative path may hold a document migrate edits.

    Files under a dot-folder and ``.platform`` files are copied as they are,
    and so is anything that isn't a typed or YAML file.
    """
    parts = PurePosixPath(path).parts
    if any(part.startswith(".") for part in parts[:-1]) or parts[-1] == ".platform":
        return False
    suffix = PurePosixPath(path).suffix.lower()
    return suffix in KIND_BY_SUFFIX or suffix in YAML_SUFFIXES
