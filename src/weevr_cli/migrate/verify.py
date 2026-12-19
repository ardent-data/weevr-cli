"""The self-check every migrated document passes (migration § Scope).

The rules edit lines of text. Before an edited document is kept, its output is
parsed and compared with the original data plus the changes the rules meant
to make. Anything else (a key written in quotes the line edits didn't match,
a shape the rules don't expect) means the edits did not have exactly the
effect the rules describe, and the document is left as it was.
"""

from __future__ import annotations

from typing import Any

from weevr_cli.migrate.detect import Parsed
from weevr_cli.migrate.lines import Text


def verify(output: Text, expected: Any) -> str | None:
    """Return why ``output`` doesn't mean ``expected``, or None when it does."""
    parsed = Parsed.of(output)
    if parsed is None:
        return "the edited text would not parse as YAML"
    if parsed.data != expected:
        return "the edited text would not mean what the rules say"
    return None
