"""Rule 8: a ``defaults:`` key a reference names becomes a param at the same tier.

v1 read a bare name from ``defaults:`` when no runtime parameter supplied
it. In v2 only a declared param can fill ``${param.x}``, so each referenced
key moves out of ``defaults:`` into the same document's ``params:`` block, as
a spec whose ``default`` is the key's value, text and trailing comment kept.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator, Mapping

import yaml

from weevr_cli.migrate.detect import Parsed
from weevr_cli.migrate.document import Draft
from weevr_cli.migrate.references import REFERENCE, Classifier, classifier_of, value_scalars
from weevr_cli.migrate.scope import ProjectContext

_TYPES = {
    "tag:yaml.org,2002:bool": "bool",
    "tag:yaml.org,2002:int": "int",
    "tag:yaml.org,2002:float": "float",
    "tag:yaml.org,2002:str": "string",
    "tag:yaml.org,2002:timestamp": "string",
}
_TIMESTAMP = "tag:yaml.org,2002:timestamp"


def referenced_defaults(root: yaml.Node, classifier: Classifier) -> Iterator[tuple[str, str]]:
    """``(name, owner)`` for each reference in the document that rule 8 classifies."""
    for node in value_scalars(root):
        for match in REFERENCE.finditer(node.value):
            decided = classifier.classify(match[1])
            if decided is not None and decided[1] == 8:
                first = match[1].split(".", 1)[0]
                yield first, classifier.defaults[first]


def with_conversions(
    context: ProjectContext, documents: Mapping[str, Parsed | None]
) -> ProjectContext:
    """The context with ``converted`` filled from every v1 document's references."""
    converted: dict[str, set[str]] = {}
    for path, parsed in documents.items():
        if (
            parsed is None
            or parsed.recursive
            or not parsed.is_v1
            or not isinstance(parsed.root, yaml.MappingNode)
        ):
            continue
        classifier = classifier_of(path, parsed.root, context)
        for name, owner in referenced_defaults(parsed.root, classifier):
            converted.setdefault(owner, set()).add(name)
    return dataclasses.replace(
        context, converted={owner: frozenset(names) for owner, names in converted.items()}
    )


def apply(draft: Draft) -> None:
    """Move the draft's referenced ``defaults:`` keys into its ``params:`` block."""
    classifier = classifier_of(draft.path, draft.parsed.root, draft.context)
    names = set(draft.context.converted.get(draft.path, frozenset()))
    names.update(
        name
        for name, owner in referenced_defaults(draft.parsed.root, classifier)
        if owner == draft.path
    )
    if names:
        _convert(draft, names)


def _convert(draft: Draft, names: set[str]) -> None:
    entry = draft.parsed.root_entry("defaults")
    assert entry is not None and isinstance(entry[1], yaml.MappingNode)
    header, block = entry
    moved = [
        (key, value)
        for key, value in block.value
        if isinstance(key, yaml.ScalarNode) and key.value in names
    ]
    if not moved:
        return
    names_in_block = [key.value for key, _ in block.value if isinstance(key, yaml.ScalarNode)]
    for key, _ in moved:
        if names_in_block.count(key.value) > 1:
            draft.leave(f"the defaults: key '{key.value}' appears more than once", key)
            return
    kept = len(block.value) - len(moved)
    indent = block.value[0][0].start_mark.column
    lines = draft.text.lines
    params = draft.parsed.root_value("params")
    assert params is None or isinstance(params, yaml.MappingNode)  # checked by defaults_keys
    if params is None:
        name_at, at = indent, 2 * indent
    else:
        name_at = params.value[0][0].start_mark.column
        at = name_at + indent
    try:
        carried = [draft.edits.carry(draft.text, key.start_mark.line) for key, _ in moved]
        bodies: list[str] = []
        for (key, value), body in zip(moved, carried, strict=True):
            bodies += _spec(draft, body, key, value, name_at, at)
        if params is None:
            # A blank line separates the new block from the defaults: that stay.
            spacer = [""] if kept else []
            draft.edits.insert_before(header.start_mark.line, ["params:", *bodies, *spacer])
        else:
            last = draft.last_content_line(params)
            draft.edits.insert_after(last, bodies, eol=lines[last].eol or "\n")
        if not kept:
            draft.edits.delete(header.start_mark.line)
    except ValueError:
        draft.leave("two rules edit the same line", header)
        return

    expected = draft.expected
    declared = expected.get("params")
    if not isinstance(declared, dict):
        declared = expected["params"] = {}
    for key, value in moved:
        default = expected["defaults"].pop(key.value)
        if isinstance(value, yaml.ScalarNode) and value.tag == _TIMESTAMP:
            default = _value_text(draft, value)
        declared[key.value] = {"name": key.value, "type": _type(value), "default": default}
    if not kept:
        del expected["defaults"]
    draft.rules.add(8)


def _spec(
    draft: Draft, body: str, key: yaml.ScalarNode, value: yaml.Node, name_at: int, at: int
) -> list[str]:
    """The four lines of a param spec; ``body`` is the key's line as rewritten so far."""
    default = body[value.start_mark.column :]
    if isinstance(value, yaml.ScalarNode) and value.tag == _TIMESTAMP:
        # v1 substituted the date's text; quoted, it stays that text.
        default = f'"{_value_text(draft, value)}"{body[value.end_mark.column :]}'
    pad = " " * at
    return [
        f"{' ' * name_at}{key.value}:",
        f"{pad}name: {key.value}",
        f"{pad}type: {_type(value)}",
        f"{pad}default: {default}",
    ]


def _type(value: yaml.Node) -> str:
    if isinstance(value, yaml.SequenceNode):
        return "list[string]"
    return _TYPES[value.tag]


def _value_text(draft: Draft, value: yaml.Node) -> str:
    body = draft.text.lines[value.start_mark.line].body
    return body[value.start_mark.column : value.end_mark.column]
