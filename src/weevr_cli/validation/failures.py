"""Exceptions that mean a weevr file couldn't be loaded, as opposed to a CLI bug."""

from __future__ import annotations

from weevr.errors import WeevError

# weevr-core raises WeevError for config problems, but some malformed input
# escapes as a plain exception: a file that is not UTF-8 (UnicodeDecodeError,
# a ValueError), or a non-string ref such as ``ref: 7`` (TypeError from
# pathlib). Treat these as a problem with the file rather than a crash.
LOAD_FAILURES: tuple[type[Exception], ...] = (WeevError, OSError, TypeError, ValueError)
