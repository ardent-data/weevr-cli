"""Rules 6, 7, 9 and 10: a bare ``${x}`` is given a namespace.

weevr 2 reads only namespaced references (``${param.x}``, ``${fabric.x}``,
...). Each bare one is rewritten by the first rule that matches its name in
the document's scope chain: a declared param (7), a Fabric key (9), or
anything else, which becomes a param and is reported as a fallback (10).

The ``${name}`` / ``${name:-default}`` pattern is the engine's own, so it ends
at the first ``}``: in ``${x:-${y}}`` only the outer reference is rewritten.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import yaml

from weevr_cli.migrate.document import Draft, Problem, Rewrite
from weevr_cli.migrate.scope import declared_params
from weevr_cli.validation.codes import cli_issue

REFERENCE = re.compile(r"\$\{([^}:]+?)(?::-(.*?))?\}")
NAMESPACES = frozenset({"param", "fabric", "var", "run", "thread", "weave", "loom"})
FABRIC_KEYS = frozenset({"workspace_id", "lakehouse_id", "workspace_name"})
_STR_TAG = "tag:yaml.org,2002:str"


@dataclass(frozen=True)
class Found:
    """One reference rewritten in a string, before it has a line."""

    old: str
    new: str
    rule: int
    dotted: bool
    fallback: bool


@dataclass(frozen=True)
class Classifier:
    """What a document's scope chain declares, for rules 7 to 10.

    Attributes:
        params: Param names declared anywhere in the chain.
    """

    params: frozenset[str] = frozenset()

    def classify(self, name: str) -> tuple[str, int] | None:
        """``(namespace, rule)`` for a bare name; None when it already has a namespace."""
        first = name.split(".", 1)[0]
        if first in NAMESPACES:
            return None
        if first in self.params:
            return "param", 7
        if "." not in name and name in FABRIC_KEYS:
            return "fabric", 9
        return "param", 10

    def is_bare(self, match: re.Match[str]) -> bool:
        """Whether a matched reference needs a namespace."""
        return self.classify(match[1]) is not None


def rewrite_string(value: str, classifier: Classifier) -> tuple[str, list[Found]]:
    """Give every bare reference in ``value`` its namespace.

    Returns:
        The new string, and each reference rewritten, in order.
    """
    found: list[Found] = []

    def sub(match: re.Match[str]) -> str:
        decided = classifier.classify(match[1])
        if decided is None:
            return match[0]
        namespace, rule = decided
        new = f"${{{namespace}.{match[0][2:]}"
        found.append(Found(match[0], new, rule, "." in match[1], rule == 10))
        return new

    return REFERENCE.sub(sub, value), found


def classifier_for(draft: Draft) -> Classifier:
    """The classifier of the draft's scope chain (the document's own params included)."""
    params = set(declared_params(draft.parsed.root))
    for path in draft.context.chain(draft.path)[1:]:
        params.update(draft.context.params.get(path, frozenset()))
    return Classifier(frozenset(params))


def apply(draft: Draft) -> None:
    """Rewrite the draft's bare references, in its text and its expected data."""
    classifier = classifier_for(draft)
    inserts: dict[int, list[tuple[int, Found]]] = {}
    for node in _nodes(draft.parsed.root):
        if isinstance(node, yaml.MappingNode):
            for key, _ in node.value:
                if isinstance(key, yaml.ScalarNode) and any(
                    classifier.is_bare(m) for m in REFERENCE.finditer(key.value)
                ):
                    draft.leave("a reference in a mapping key can't be rewritten", key)
        elif isinstance(node, yaml.ScalarNode) and node.tag == _STR_TAG:
            _locate(draft, node, classifier, inserts)
    if draft.problems or not inserts:
        return
    for line in sorted(inserts):
        body = draft.text.lines[line].body
        for column, found in sorted(inserts[line], key=lambda item: item[0], reverse=True):
            body = body[:column] + found.new + body[column + len(found.old) :]
        try:
            draft.edits.replace(line, body)
        except ValueError:
            draft.problems.append(Problem("two rules edit the same line", line + 1))
            return
        for _, found in sorted(inserts[line], key=lambda item: item[0]):
            _record(draft, line + 1, found)
    draft.expected = _rewrite_data(draft.expected, lambda s: rewrite_string(s, classifier)[0])


def _locate(
    draft: Draft,
    node: yaml.ScalarNode,
    classifier: Classifier,
    inserts: dict[int, list[tuple[int, Found]]],
) -> None:
    """Find the value's bare references in its source lines, or leave the document."""
    wanted = [m[0] for m in REFERENCE.finditer(node.value) if classifier.is_bare(m)]
    if not wanted:
        return
    start, end = node.start_mark, node.end_mark
    located: list[tuple[int, int, str]] = []
    for line in range(start.line, end.line + 1):
        body = draft.text.lines[line].body if line < len(draft.text.lines) else ""
        first = start.column if line == start.line else 0
        last = end.column if line == end.line else len(body)
        for match in REFERENCE.finditer(body[first:last]):
            if classifier.is_bare(match):
                located.append((line, first + match.start(), match[0]))
    if [text for _, _, text in located] != wanted:
        draft.leave("a reference in this value is split across lines or written with escapes", node)
        return
    for line, column, text in located:
        new, (found,) = rewrite_string(text, classifier)
        assert new == found.new
        inserts.setdefault(line, []).append((column, found))


def _record(draft: Draft, line: int, found: Found) -> None:
    draft.rewrites.append(
        Rewrite(draft.path, line, found.old, found.new, found.rule, found.dotted, found.fallback)
    )
    draft.rules.add(found.rule)
    if found.fallback:
        draft.issues.append(
            cli_issue(
                "CLI202",
                f"{found.old} became {found.new}, but no params: block in its scope chain "
                "declares it, so only a run that supplies it can fill it",
                draft.path,
                line=line,
                hint="Declare it in a params: block of this file or of a weave or loom above "
                "it, or the load warns P120.",
            )
        )


def _nodes(root: yaml.Node) -> list[yaml.Node]:
    """Every node once, aliases included only at their anchor."""
    seen: set[int] = set()
    out: list[yaml.Node] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        out.append(node)
        if isinstance(node, yaml.MappingNode):
            for key, value in reversed(node.value):
                stack.extend((value, key))
        elif isinstance(node, yaml.SequenceNode):
            stack.extend(reversed(node.value))
    return out


def _rewrite_data(data: Any, rewrite: Callable[[str], str]) -> Any:
    """Apply ``rewrite`` to every string value (never a key) in parsed data."""
    seen: set[int] = set()

    def walk(value: Any) -> Any:
        if isinstance(value, str):
            return rewrite(value)
        if isinstance(value, dict | list):
            if id(value) in seen:
                return value
            seen.add(id(value))
            items = value.items() if isinstance(value, dict) else enumerate(value)
            for key, item in list(items):
                value[key] = walk(item)
        return value

    return walk(data)
