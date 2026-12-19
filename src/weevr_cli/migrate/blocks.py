"""Rules 11 and 12: blocks whose keys moved in v2.

Rule 11 moves ``defaults.audit_columns`` under ``defaults.target``; rule 12
moves ``execution.log_level`` and ``execution.trace`` to ``telemetry.level``
and ``telemetry.spans``. Both read only a document's root blocks; inline
weaves and threads keep theirs.
Lines are moved with :meth:`Edits.carry`, so a reference rewritten on a
moved line (rule 6) travels with it.
"""

from __future__ import annotations

from typing import Any

import yaml

from weevr_cli.migrate.detect import mapping_entry
from weevr_cli.migrate.document import Draft

_AUDIT_SHAPE = (
    "defaults.audit_columns is not a block of one-line entries (with any target and "
    "target.audit_columns also block mappings)"
)


_TELEMETRY_KEYS = {"log_level": "level", "trace": "spans"}


def apply(draft: Draft) -> None:
    """Apply rules 11 and 12 to the draft."""
    _audit_columns(draft)
    _telemetry(draft)


def _audit_columns(draft: Draft) -> None:
    defaults = draft.parsed.root_value("defaults")
    entry = mapping_entry(defaults, "audit_columns") if defaults is not None else None
    if entry is None:
        return
    assert isinstance(defaults, yaml.MappingNode)
    header, block = entry
    target = mapping_entry(defaults, "target")
    existing = mapping_entry(target[1], "audit_columns") if target is not None else None
    if not (
        _is_block(defaults)
        and _is_block(block)
        and _one_line_entries(block)
        and (target is None or _is_block(target[1]))
        and (existing is None or _is_block(existing[1]))
    ):
        draft.leave(_AUDIT_SHAPE, header)
        return
    assert isinstance(block, yaml.MappingNode)
    first = header.start_mark.line
    last = draft.last_content_line(block)
    try:
        if target is None:
            _wrap_in_target(draft, first, last, header.start_mark.column)
        elif existing is None:
            assert isinstance(target[1], yaml.MappingNode)
            _move_to_end(draft, first, last, header.start_mark.column, target[1])
        else:
            assert isinstance(existing[1], yaml.MappingNode)
            _merge(draft, block, first, last, existing[1])
    except ValueError:
        draft.leave("two rules edit the same lines of defaults.audit_columns", header)
        return

    data: dict[str, Any] = draft.expected["defaults"]
    columns = data.pop("audit_columns")
    if target is None:
        data["target"] = {"audit_columns": columns}
    elif existing is None:
        data["target"]["audit_columns"] = columns
    else:
        merged = data["target"]["audit_columns"]
        for key, value in columns.items():
            merged.setdefault(key, value)
    draft.rules.add(11)


def _wrap_in_target(draft: Draft, first: int, last: int, indent: int) -> None:
    """No ``target:``: one takes the block's place and the block moves in under it."""
    draft.edits.insert_before(first, [" " * indent + "target:"])
    for index in range(first, last + 1):
        body = draft.edits.current(draft.text, index)
        if body.strip():
            draft.edits.update(index, _shift(body, indent))


def _move_to_end(
    draft: Draft, first: int, last: int, indent: int, target: yaml.MappingNode
) -> None:
    """``target:`` without ``audit_columns``: the block moves to its end."""
    delta = target.value[0][0].start_mark.column - indent
    after = draft.last_content_line(target)
    for index in range(first, last + 1):
        body = draft.edits.carry(draft.text, index)
        _insert_after(draft, after, index, _shift(body, delta) if body.strip() else body)


def _merge(
    draft: Draft, block: yaml.MappingNode, first: int, last: int, existing: yaml.MappingNode
) -> None:
    """Both exist: new keys join the end of the existing block, existing keys win.

    A comment line above an entry goes where the entry goes.
    """
    taken = {key.value for key, _ in existing.value if isinstance(key, yaml.ScalarNode)}
    keys = {key.start_mark.line: key for key, _ in block.value}
    delta = existing.value[0][0].start_mark.column - block.value[0][0].start_mark.column
    after = draft.last_content_line(existing)
    draft.edits.carry(draft.text, first)
    comments: list[tuple[int, str]] = []
    for index in range(first + 1, last + 1):
        body = draft.edits.carry(draft.text, index)
        if not body.strip():
            continue
        key = keys.get(index)
        if key is None:
            comments.append((index, body))
            continue
        if isinstance(key, yaml.ScalarNode) and key.value not in taken:
            for at, comment in comments:
                _insert_after(draft, after, at, _shift(comment, delta))
            _insert_after(draft, after, index, _shift(body, delta))
        comments = []


def _telemetry(draft: Draft) -> None:
    entry = draft.parsed.root_entry("execution")
    if entry is None:
        return
    header, block = entry
    if not isinstance(block, yaml.MappingNode):
        return
    moved = [
        (key, value)
        for key, value in block.value
        if isinstance(key, yaml.ScalarNode) and key.value in _TELEMETRY_KEYS
    ]
    if not moved:
        return
    if block.flow_style:
        draft.leave("execution is in flow style, so its logging keys can't move", header)
        return
    if draft.parsed.root_entry("telemetry") is not None:
        draft.leave("execution has logging keys and a root telemetry block already exists", header)
        return
    for key, value in moved:
        if key.style is not None or header.style is not None:
            draft.leave("a key rule 12 renames (execution, log_level, trace) is in quotes", key)
            return
        if not _one_line_entries_of([(key, value)]):
            draft.leave(f"execution.{key.value} is not a one-line entry", key)
            return

    try:
        if len(moved) == len(block.value):
            # Nothing else in execution: rename it and its lines in place.
            _rename(draft, header, "telemetry")
            for key, _ in moved:
                _rename(draft, key, _TELEMETRY_KEYS[key.value])
        else:
            after = draft.last_content_line(block)
            eol = draft.text.lines[header.start_mark.line].eol or "\n"
            bodies = ["telemetry:"]
            for key, _ in moved:
                body = draft.edits.carry(draft.text, key.start_mark.line)
                bodies.append(_renamed(body, key, _TELEMETRY_KEYS[key.value]))
            draft.edits.insert_after(after, bodies, eol=eol)
    except ValueError:
        draft.leave("two rules edit the same lines of execution", header)
        return

    data: dict[str, Any] = draft.expected["execution"]
    telemetry = {_TELEMETRY_KEYS[key.value]: data.pop(key.value) for key, _ in moved}
    if not data:
        del draft.expected["execution"]
    draft.expected["telemetry"] = telemetry
    draft.rules.add(12)


def _rename(draft: Draft, key: yaml.ScalarNode, new: str) -> None:
    index = key.start_mark.line
    draft.edits.update(index, _renamed(draft.edits.current(draft.text, index), key, new))


def _renamed(body: str, key: yaml.ScalarNode, new: str) -> str:
    return body[: key.start_mark.column] + new + body[key.end_mark.column :]


def _insert_after(draft: Draft, after: int, source: int, body: str) -> None:
    """Insert ``body`` after line ``after``, with the ending of line ``source``."""
    draft.edits.insert_after(after, [body], eol=draft.text.lines[source].eol or "\n")


def _shift(body: str, delta: int) -> str:
    if delta >= 0:
        return " " * delta + body
    if body[:-delta].strip():
        raise ValueError("A moved line is indented less than the block it leaves")
    return body[-delta:]


def _is_block(node: yaml.Node) -> bool:
    return isinstance(node, yaml.MappingNode) and not node.flow_style and bool(node.value)


def _one_line_entries(block: yaml.Node) -> bool:
    assert isinstance(block, yaml.MappingNode)
    return _one_line_entries_of(block.value)


def _one_line_entries_of(entries: list[tuple[yaml.Node, yaml.Node]]) -> bool:
    """Whether each ``key: value`` sits whole on the key's line (no block values)."""
    for key, value in entries:
        line = key.start_mark.line
        if key.end_mark.line != line or value.start_mark.line != line:
            return False
        if isinstance(value, yaml.ScalarNode):
            if value.style in ("|", ">") or value.end_mark.line != line:
                return False
        elif not getattr(value, "flow_style", False) or value.end_mark.line != line:
            return False
    return True
