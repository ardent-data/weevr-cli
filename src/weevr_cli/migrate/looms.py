"""Rule 4: a loom names each weave kept in its own file by ``ref:``."""

from __future__ import annotations

import re
from typing import Any

import yaml

from weevr_cli.migrate.detect import mapping_entry
from weevr_cli.migrate.document import Draft
from weevr_cli.validation.codes import cli_issue

_PLAIN_PATH = re.compile(r"[A-Za-z0-9_./-]+")
_NAME_ONLY_KEYS = frozenset({"name", "condition"})


def ref_text(path: str) -> str:
    """The ``ref:`` value as written: bare when it is a plain path, else double-quoted."""
    if _PLAIN_PATH.fullmatch(path):
        return path
    return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'


def apply(draft: Draft) -> None:
    """Turn a loom's name-only weave entries into ``ref:`` entries."""
    if draft.kind != "loom":
        return
    entry = draft.parsed.root_entry("weaves")
    expected = draft.expected.get("weaves")
    if (
        entry is None
        or not isinstance(entry[1], yaml.SequenceNode)
        or not isinstance(expected, list)
    ):
        return
    sequence = entry[1]
    for index, item in enumerate(sequence.value):
        if isinstance(item, yaml.ScalarNode):
            _string_entry(draft, sequence, item, expected, index)
        elif isinstance(item, yaml.MappingNode):
            _mapping_entry(draft, sequence, item, expected, index)


def _string_entry(
    draft: Draft,
    sequence: yaml.SequenceNode,
    item: yaml.ScalarNode,
    expected: list[Any],
    index: int,
) -> None:
    if not item.tag.endswith(":str"):
        return
    name = item.value
    if sequence.flow_style:
        _flow(draft, item, name)
        return
    path = draft.context.weave_file(name)
    if path is None:
        _not_found(draft, item, name)
        return
    if draft.replace_value(item, f"ref: {ref_text(path)}"):
        expected[index] = {"ref": path}
        draft.rules.add(4)


def _mapping_entry(
    draft: Draft,
    sequence: yaml.SequenceNode,
    item: yaml.MappingNode,
    expected: list[Any],
    index: int,
) -> None:
    keys = {key.value for key, _ in item.value if isinstance(key, yaml.ScalarNode)}
    named = mapping_entry(item, "name")
    if "ref" in keys or named is None:
        return
    key, value = named
    if not isinstance(value, yaml.ScalarNode) or not value.tag.endswith(":str"):
        return
    name = value.value
    if not keys <= _NAME_ONLY_KEYS:
        # An inline weave. v1 loaded a same-named weave file instead of this
        # body; v2 never does.
        if draft.context.weave_file(name) is not None:
            draft.issues.append(
                cli_issue(
                    "CLI205",
                    f"Inline weave '{name}' has the same name as {name}.weave; weevr 1.x loaded "
                    "the file instead of this body, weevr 2 uses this body",
                    draft.path,
                    line=key.start_mark.line + 1,
                    hint=f"Keep one: remove the inline body and use 'ref: {name}.weave', "
                    "or rename one of them.",
                )
            )
        return
    if sequence.flow_style or item.flow_style:
        _flow(draft, item, name)
        return
    path = draft.context.weave_file(name)
    if path is None:
        _not_found(draft, key, name)
        return
    if key.style is not None:
        draft.leave("the key 'name' of a loom weave entry is written in quotes", key)
        return
    if draft.replace_spans([(key, "ref"), (value, ref_text(path))]):
        entry = expected[index]
        del entry["name"]
        entry["ref"] = path
        draft.rules.add(4)


def _flow(draft: Draft, node: yaml.Node, name: str) -> None:
    draft.issues.append(
        cli_issue(
            "CLI204",
            f"Loom weave entry '{name}' is in flow style, so migrate left it as it is",
            draft.path,
            line=node.start_mark.line + 1,
            hint=f"Write the weaves list in block style and run migrate again, or use "
            f"'ref: {name}.weave'.",
        )
    )


def _not_found(draft: Draft, node: yaml.Node, name: str) -> None:
    draft.issues.append(
        cli_issue(
            "CLI203",
            f"Loom names weave '{name}', but there is no {name}.weave at the project root",
            draft.path,
            line=node.start_mark.line + 1,
            hint="Fix the name, or write 'ref:' with the weave file's path.",
        )
    )
