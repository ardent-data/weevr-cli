"""Migrating one document: the rules that apply, the self-check, the result."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Literal

import yaml

from weevr_cli.migrate.detect import KIND_BY_SUFFIX, Parsed, block_root, detect_kind, nodes
from weevr_cli.migrate.lines import Edits, Text
from weevr_cli.migrate.scope import ProjectContext
from weevr_cli.migrate.verify import verify
from weevr_cli.validation.codes import cli_issue
from weevr_cli.validation.results import ValidationIssue

Status = Literal["migrated", "unchanged", "left_v1"]

LEFT_V1_HINT = (
    "Convert this file by hand (see weevr's migration rules), or rewrite the part named "
    "in block style and run weevr migrate again."
)


@dataclass(frozen=True)
class DocumentResult:
    """What migrating one file gave.

    Attributes:
        path: Project-relative path.
        status: ``migrated`` (``output`` holds the new text), ``unchanged``
            (not a v1 document, or one migrate can't place), or ``left_v1``
            (a v1 document the rules couldn't convert safely).
        output: The migrated text; None unless migrated.
        rules: The rule numbers that changed the document.
        issues: CLI issues about the file.
        rewrites: The references given a namespace, in document order.
    """

    path: str
    status: Status
    output: str | None
    rules: tuple[int, ...] = ()
    issues: list[ValidationIssue] = field(default_factory=list)
    rewrites: tuple[Rewrite, ...] = ()


@dataclass(frozen=True)
class Rewrite:
    """One bare reference given a namespace (rules 6 to 10).

    Attributes:
        file: Project-relative path.
        line: 1-based line of the reference.
        old: The reference as written, e.g. ``${env:-dev}``.
        new: Its rewrite, e.g. ``${param.env:-dev}``.
        rule: The rule that classified it (7 to 10).
        dotted: Whether the name was dotted (classified by its first segment).
        fallback: Whether rule 10 classified it, a review signal.
    """

    file: str
    line: int
    old: str
    new: str
    rule: int
    dotted: bool
    fallback: bool

    def to_dict(self) -> dict[str, Any]:
        """The JSON form, with ``from`` and ``to`` for the reference texts."""
        return {
            "file": self.file,
            "line": self.line,
            "from": self.old,
            "to": self.new,
            "rule": self.rule,
            "dotted": self.dotted,
            "fallback": self.fallback,
        }


@dataclass(frozen=True)
class Problem:
    """Why a document can't be converted, and where."""

    reason: str
    line: int | None = None


@dataclass
class Draft:
    """A v1 document while the rules run on it.

    Every rule reads the original (``text``, ``parsed``), records line edits,
    and applies its change to ``expected`` (the data the output must parse to).
    """

    path: str
    kind: str
    text: Text
    parsed: Parsed
    context: ProjectContext = field(default_factory=ProjectContext)
    edits: Edits = field(default_factory=Edits)
    expected: Any = None
    rules: set[int] = field(default_factory=set)
    issues: list[ValidationIssue] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    rewrites: list[Rewrite] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Start ``expected`` as a copy of the original data."""
        if self.expected is None:
            self.expected = copy.deepcopy(self.parsed.data)

    def leave(self, reason: str, node: yaml.Node | None = None) -> None:
        """Record why the document has to stay as it is."""
        self.problems.append(Problem(reason, node.start_mark.line + 1 if node else None))

    def last_content_line(self, mapping: yaml.MappingNode) -> int:
        """The last line holding content of a block mapping.

        Comment and blank lines after its last value don't count, so a block
        extended there stays above them.
        """
        last = mapping.start_mark.line
        for node, _ in nodes(mapping):
            if isinstance(node, yaml.ScalarNode) or getattr(node, "flow_style", False):
                end = node.end_mark
                line = end.line
                if end.column == 0 and end.line > node.start_mark.line:
                    line -= 1
                last = max(last, line)
        while last > mapping.start_mark.line and not self.text.lines[last].body.strip():
            last -= 1
        return last

    def replace_value(self, node: yaml.Node, new: str) -> bool:
        """Replace a one-line scalar's text in place; False (and a problem) otherwise."""
        return self.replace_spans([(node, new)])

    def replace_spans(self, spans: list[tuple[yaml.Node, str]]) -> bool:
        """Replace the text of nodes that sit on one line, all in one edit.

        False, with a problem recorded, when a node spans lines, the nodes sit
        on different lines, or another rule already edits that line.
        """
        first = spans[0][0]
        line = first.start_mark.line
        for node, _ in spans:
            if node.start_mark.line != line or node.end_mark.line != line:
                self.leave("a value the rules edit spans more than one line", first)
                return False
        body = self.text.lines[line].body
        for node, new in sorted(spans, key=lambda s: s[0].start_mark.column, reverse=True):
            body = body[: node.start_mark.column] + new + body[node.end_mark.column :]
        try:
            self.edits.replace(line, body)
        except ValueError:
            self.leave("two rules edit the same line", first)
            return False
        return True


def migrate_document(path: str, raw: str, context: ProjectContext | None = None) -> DocumentResult:
    """Apply the migration rules to one document.

    Args:
        path: Project-relative path (its extension can name the kind).
        raw: The file's text.
        context: What the rules need from the rest of the project; an empty
            project when None.

    Returns:
        The result; the caller writes ``output`` when the status is ``migrated``.
    """
    text = Text.parse(raw)
    parsed = Parsed.of(text)
    typed = PurePosixPath(path).suffix.lower() in KIND_BY_SUFFIX
    if parsed is None:
        if typed:
            return left_as_v1(path, [Problem("the file doesn't parse as YAML")])
        return DocumentResult(path, "unchanged", None)
    if not parsed.is_v1:
        return DocumentResult(path, "unchanged", None)
    kind = detect_kind(path, parsed)
    if kind is None:
        issue = cli_issue(
            "CLI207",
            "A weevr 1.x document whose kind can't be told from its root keys; left as it is",
            path,
            hint="Add a kind: line (thread, weave, loom, warp or params), or remove the file.",
        )
        return DocumentResult(path, "unchanged", None, issues=[issue])
    if text.unusual_breaks:
        return left_as_v1(path, [Problem("it holds a line break other than \\n, \\r\\n or \\r")])
    if not block_root(parsed):
        reason = "its root is not a block mapping at column 0 (flow style, JSON, or indented)"
        return left_as_v1(path, [Problem(reason)])
    if parsed.recursive:
        return left_as_v1(path, [Problem("it holds an alias that refers to itself")])
    try:
        return _apply_rules(path, kind, text, parsed, context or ProjectContext())
    except Exception as error:  # noqa: BLE001 - one odd document must not stop the project
        reason = f"the rules failed on it ({type(error).__name__}: {error})"
        return left_as_v1(path, [Problem(reason)])


def _apply_rules(
    path: str, kind: str, text: Text, parsed: Parsed, context: ProjectContext
) -> DocumentResult:
    from weevr_cli.migrate import blocks, defaults, envelope, looms, references

    draft = Draft(path, kind, text, parsed, context)
    envelope.apply(draft)
    looms.apply(draft)
    # Rules that move lines run after the in-place rewrites and carry them along.
    references.apply(draft)
    defaults.apply(draft)
    blocks.apply(draft)
    if draft.problems:
        return left_as_v1(path, draft.problems)
    output = draft.edits.apply(text)
    reason = verify(output, draft.expected)
    if reason is not None:
        return left_as_v1(path, [Problem(reason)])
    return DocumentResult(
        path,
        "migrated",
        output.render(),
        tuple(sorted(draft.rules)),
        draft.issues,
        tuple(draft.rewrites),
    )


def left_as_v1(path: str, problems: list[Problem]) -> DocumentResult:
    """The result for a v1 document that stays as it is, with its CLI201 issue."""
    first = next((p.line for p in problems if p.line is not None), None)
    reasons = "; ".join(dict.fromkeys(p.reason for p in problems))
    issue = cli_issue(
        "CLI201",
        f"Left as a weevr 1.x document: {reasons}",
        path,
        line=first,
        hint=LEFT_V1_HINT,
    )
    return DocumentResult(path, "left_v1", None, issues=[issue])
