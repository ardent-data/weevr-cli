"""Tests for the line model migrate edits documents through."""

from __future__ import annotations

import pytest

from weevr_cli.migrate.lines import Edits, Text


@pytest.mark.parametrize(
    "raw",
    [
        "a: 1\nb: 2\n",
        "a: 1\r\nb: 2\r\n",
        "a: 1\rb: 2\r",
        "a: 1\nb: 2",
        "\ufeffa: 1\n",
        "a: 1\r\nb: 2\nc: 3\r",
        "",
    ],
)
def test_text_round_trips(raw: str) -> None:
    assert Text.parse(raw).render() == raw


def test_lines_keep_their_endings() -> None:
    text = Text.parse("\ufeffa: 1\r\nb: 2")
    assert text.bom
    assert [(line.body, line.eol) for line in text.lines] == [("a: 1", "\r\n"), ("b: 2", "")]


def test_edits_replace_delete_and_insert() -> None:
    text = Text.parse("a: 1\r\nb: 2\nc: 3")
    edits = Edits()
    edits.replace(0, "a: 9")
    edits.delete(1)
    edits.insert_before(2, ["x: 1", "y: 2"])
    edits.insert_after(2, ["z: 3"])
    # Inserted lines take the ending of the line they sit before; after the
    # last line (no ending) they take "\n" and the missing final newline stays.
    assert edits.apply(text).render() == "a: 9\r\nx: 1\ny: 2\nc: 3\nz: 3"


def test_insert_before_a_deleted_line_takes_its_ending() -> None:
    text = Text.parse("type: thread\r\nconfig_version: '1.0'\r\n")
    edits = Edits()
    edits.insert_before(0, ["kind: thread"])
    edits.delete(0)
    assert edits.apply(text).render() == "kind: thread\r\nconfig_version: '1.0'\r\n"


def test_overlapping_replacements_are_refused() -> None:
    edits = Edits()
    edits.replace(0, "a")
    with pytest.raises(ValueError, match="line 1"):
        edits.replace(0, "b")


def test_unusual_line_breaks_are_reported() -> None:
    assert Text.parse("a: 1\u2028b: 2\n").unusual_breaks
    assert not Text.parse("a: 1\nb: 2\n").unusual_breaks


def test_current_sees_earlier_replacements() -> None:
    text = Text.parse("a: ${x}\nb: 2\n")
    edits = Edits()
    edits.replace(0, "a: ${param.x}")
    assert edits.current(text, 0) == "a: ${param.x}"
    assert edits.current(text, 1) == "b: 2"


def test_carry_moves_a_replaced_line() -> None:
    text = Text.parse("a: ${x}\nb: 2\n")
    edits = Edits()
    edits.replace(0, "a: ${param.x}")
    body = edits.carry(text, 0)
    edits.insert_after(1, ["  " + body])
    assert edits.apply(text).render() == "b: 2\n  a: ${param.x}\n"


def test_update_builds_on_a_replacement() -> None:
    text = Text.parse("a: ${x}\n")
    edits = Edits()
    edits.replace(0, "a: ${param.x}")
    edits.update(0, "  " + edits.current(text, 0))
    assert edits.apply(text).render() == "  a: ${param.x}\n"


def test_a_deleted_line_cannot_be_carried_or_updated() -> None:
    text = Text.parse("a: 1\n")
    edits = Edits()
    edits.delete(0)
    with pytest.raises(ValueError, match="line 1"):
        edits.carry(text, 0)
    with pytest.raises(ValueError, match="line 1"):
        edits.update(0, "b")


def test_a_former_last_line_takes_the_ending_before_it() -> None:
    text = Text.parse("a: 1\r\nb: 2")
    edits = Edits()
    edits.insert_after(1, ["c: 3"], eol="\r\n")
    assert edits.apply(text).render() == "a: 1\r\nb: 2\r\nc: 3"
