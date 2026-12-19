"""Rules 1-3: add ``kind``, bump ``config_version``, drop the root ``type``."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import yaml

from weevr_cli.migrate.detect import KINDS, is_v1_version, mapping_entry
from weevr_cli.migrate.document import Draft
from weevr_cli.validation.codes import cli_issue

_V2_VERSION = "2.0"


def apply(draft: Draft) -> None:
    """Run rules 1, 2 and 3 on ``draft``."""
    add_kind(draft)
    bump_versions(draft)
    drop_type(draft)


def add_kind(draft: Draft) -> None:
    """Rule 1: a ``kind:`` line before the first root key, unless one exists."""
    root = draft.parsed.root
    assert isinstance(root, yaml.MappingNode)
    if mapping_entry(root, "kind") is not None or not root.value:
        return
    first_key = root.value[0][0]
    draft.edits.insert_before(first_key.start_mark.line, [f"kind: {draft.kind}"])
    draft.expected["kind"] = draft.kind
    draft.rules.add(1)


def bump_versions(draft: Draft) -> None:
    """Rule 2: 1.x ``config_version`` values become ``2.0``, in the named places only.

    The places are the root, inline threads under a weave's ``threads``, and
    inline weaves under a loom's ``weaves`` with their inline threads. A 1.x
    ``config_version`` anywhere else means the document can't be converted.
    """
    handled: set[int] = set()
    for node, expected in _version_places(draft):
        entry = mapping_entry(node, "config_version")
        if entry is None or not is_v1_version(entry[1]):
            continue
        key, value = entry
        handled.add(id(value))
        if key.style is not None:
            draft.leave("the key 'config_version' is written in quotes", key)
            continue
        assert isinstance(value, yaml.ScalarNode)  # is_v1_version checked it
        quote = "'" if value.style == "'" else '"'
        if draft.replace_value(value, f"{quote}{_V2_VERSION}{quote}"):
            expected["config_version"] = _V2_VERSION
            draft.rules.add(2)
    for pointer, value in _v1_versions(draft.parsed.root, ""):
        if id(value) not in handled:
            draft.leave(f"it has a config_version at {pointer} that the rules don't update", value)


def drop_type(draft: Draft) -> None:
    """Rule 3: remove a root ``type:`` naming a kind; report any other value."""
    entry = draft.parsed.root_entry("type")
    if entry is None:
        return
    key, value = entry
    if isinstance(value, yaml.ScalarNode) and value.value in KINDS and value.tag.endswith(":str"):
        if key.style is not None:
            draft.leave("the key 'type' is written in quotes", key)
            return
        if value.end_mark.line != key.start_mark.line:
            draft.leave("the root type: value is not on the key's line", key)
            return
        draft.edits.delete(key.start_mark.line)
        del draft.expected["type"]
        draft.rules.add(3)
        return
    draft.issues.append(
        cli_issue(
            "CLI206",
            "The root type: key is not a document kind, so it was kept; weevr 2 rejects it",
            draft.path,
            line=key.start_mark.line + 1,
            hint="Rename the key (and every reference to it).",
        )
    )


def _version_places(draft: Draft) -> Iterator[tuple[yaml.MappingNode, dict[Any, Any]]]:
    """Each mapping rule 2 updates, with its counterpart in ``expected``."""
    root = draft.parsed.root
    assert isinstance(root, yaml.MappingNode)
    yield root, draft.expected
    if draft.kind == "weave":
        yield from _items(root, draft.expected, "threads")
    elif draft.kind == "loom":
        for weave, expected in _items(root, draft.expected, "weaves"):
            yield weave, expected
            yield from _items(weave, expected, "threads")


def _items(
    node: yaml.MappingNode, expected: dict[Any, Any], key: str
) -> Iterator[tuple[yaml.MappingNode, dict[Any, Any]]]:
    entry = mapping_entry(node, key)
    items = expected.get(key)
    if entry is None or not isinstance(entry[1], yaml.SequenceNode) or not isinstance(items, list):
        return
    for item, data in zip(entry[1].value, items, strict=False):
        if isinstance(item, yaml.MappingNode) and isinstance(data, dict):
            yield item, data


def _v1_versions(
    node: yaml.Node, pointer: str, above: frozenset[int] = frozenset()
) -> Iterator[tuple[str, yaml.Node]]:
    """Every 1.x ``config_version`` value under ``node``, with its JSON pointer.

    A node shared through an alias is visited at each place it appears; one
    that contains itself is not entered again.
    """
    if id(node) in above:
        return
    above = above | {id(node)}
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            name = str(key.value)
            here = f"{pointer}/{name.replace('~', '~0').replace('/', '~1')}"
            if name == "config_version" and is_v1_version(value):
                yield here, value
            yield from _v1_versions(value, here, above)
    elif isinstance(node, yaml.SequenceNode):
        for index, item in enumerate(node.value):
            yield from _v1_versions(item, f"{pointer}/{index}", above)
