"""A document's text as lines with their own endings, and edits to them.

Every rule changes whole lines: it replaces, deletes, or inserts lines around
an original line. Lines no edit names come back byte for byte, with their own
ending (LF, CRLF or CR), a UTF-8 byte order mark stays in front, and a missing
final newline stays missing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

BOM = "\ufeff"
_LINE = re.compile(r"([^\r\n]*)(\r\n|\n|\r|$)")
# Line breaks YAML also counts that the line model doesn't split on; a
# document holding one can't be edited by position safely.
_UNUSUAL_BREAKS = re.compile("[\x85\u2028\u2029]")


@dataclass(frozen=True)
class Line:
    """One line: its text without the ending, and the ending (empty for none)."""

    body: str
    eol: str


@dataclass(frozen=True)
class Text:
    """A document's text, split into lines."""

    lines: tuple[Line, ...]
    bom: bool = False

    @classmethod
    def parse(cls, raw: str) -> Text:
        """Split ``raw`` into lines, keeping each line's ending and any BOM."""
        bom = raw.startswith(BOM)
        if bom:
            raw = raw[1:]
        lines: list[Line] = []
        position = 0
        while position < len(raw):
            match = _LINE.match(raw, position)
            assert match is not None  # the pattern always matches
            lines.append(Line(match.group(1), match.group(2)))
            position = match.end()
        return cls(tuple(lines), bom)

    @property
    def body(self) -> str:
        """The text without the BOM, as YAML parses it."""
        return "".join(line.body + line.eol for line in self.lines)

    @property
    def unusual_breaks(self) -> bool:
        """Whether the text holds a line break YAML counts but lines don't."""
        return bool(_UNUSUAL_BREAKS.search(self.body))

    def render(self) -> str:
        """The text as it would be written, BOM included."""
        return (BOM if self.bom else "") + self.body


@dataclass
class Edits:
    """Line edits against one original text, applied together.

    Indexes are 0-based positions in the original text, so rules don't see
    each other's edits.
    """

    _replace: dict[int, str] = field(default_factory=dict)
    _delete: set[int] = field(default_factory=set)
    _before: dict[int, list[tuple[str, str | None]]] = field(default_factory=dict)
    _after: dict[int, list[tuple[str, str | None]]] = field(default_factory=dict)

    def replace(self, index: int, body: str) -> None:
        """Replace line ``index``'s text, keeping its ending."""
        self._claim(index)
        self._replace[index] = body

    def delete(self, index: int) -> None:
        """Remove line ``index``."""
        self._claim(index)
        self._delete.add(index)

    def insert_before(self, index: int, bodies: list[str], eol: str | None = None) -> None:
        """Insert lines before line ``index``.

        They take ``eol``, or the ending of line ``index``, or LF when it has
        none.
        """
        self._before.setdefault(index, []).extend((body, eol) for body in bodies)

    def insert_after(self, index: int, bodies: list[str], eol: str | None = None) -> None:
        """Insert lines after line ``index``; they take ``eol``, or LF."""
        self._after.setdefault(index, []).extend((body, eol) for body in bodies)

    def current(self, text: Text, index: int) -> str:
        """Line ``index``'s text with any replacement already made."""
        return self._replace.get(index, text.lines[index].body)

    def carry(self, text: Text, index: int) -> str:
        """Remove line ``index`` to move it elsewhere; returns its current text.

        A replacement made earlier travels with the returned text, so a rule
        that moves lines composes with one that rewrote them in place.
        """
        if index in self._delete:
            raise ValueError(f"Two edits change line {index + 1}")
        body = self.current(text, index)
        self._replace.pop(index, None)
        self._delete.add(index)
        return body

    def update(self, index: int, body: str) -> None:
        """Replace line ``index``'s text again, building on an earlier replacement.

        The caller derives ``body`` from :meth:`current`, so no edit is lost.
        """
        if index in self._delete:
            raise ValueError(f"Two edits change line {index + 1}")
        self._replace[index] = body

    def __bool__(self) -> bool:
        """Whether any edit was recorded."""
        return bool(self._replace or self._delete or self._before or self._after)

    def _claim(self, index: int) -> None:
        if index in self._replace or index in self._delete:
            raise ValueError(f"Two edits change line {index + 1}")

    def apply(self, text: Text) -> Text:
        """Return ``text`` with every edit applied."""
        out: list[Line] = []
        for index, line in enumerate(text.lines):
            fallback = line.eol or "\n"
            out.extend(Line(body, eol or fallback) for body, eol in self._before.get(index, []))
            if index not in self._delete:
                out.append(Line(self._replace.get(index, line.body), line.eol))
            out.extend(Line(body, eol or "\n") for body, eol in self._after.get(index, []))
        missing_final_newline = bool(text.lines) and text.lines[-1].eol == ""
        # A line that lost its place as the last one needs an ending now (the
        # one of the line before it, so a CRLF file stays CRLF), and the new
        # last line goes without one when the original did.
        ending = text.lines[-2].eol if len(text.lines) > 1 and text.lines[-2].eol else "\n"
        fixed = [
            Line(line.body, line.eol or ending) if position < len(out) - 1 else line
            for position, line in enumerate(out)
        ]
        if fixed and missing_final_newline:
            fixed[-1] = Line(fixed[-1].body, "")
        return Text(tuple(fixed), text.bom)
