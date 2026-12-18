"""Params that have no value when validating outside a run.

A run supplies param values; ``validate`` has none. weevr-core stops a load at
the first required param with no value (``P101``) or the first ``${param.x}``
nothing declares or supplies (``P110``), which would hide every other problem
in the file, and for a required project param in the whole project. The CLI
reports each such param once and loads again with a placeholder value in its
place, the way it already does for ``${fabric.*}`` references.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml
from weevr.config import param_manifest
from weevr.config.manifest_types import ParamManifest
from weevr.diagnostics import Diagnostic
from weevr.diagnostics import diagnostic as make_diagnostic

from weevr_cli.validation.failures import LOAD_FAILURES
from weevr_cli.validation.results import ValidationIssue

logger = logging.getLogger(__name__)

# The failures a placeholder retry can get past.
MISSING_VALUE_CODES = frozenset({"P101", "P110"})

# Placeholder values by declared type. Strings follow the Fabric placeholders'
# style; the other types need a value of the right type to load.
_TYPED_PLACEHOLDERS: dict[str, Any] = {
    "int": 0,
    "float": 0.0,
    "bool": False,
    "date": "2000-01-01",
    "timestamp": "2000-01-01T00:00:00",
    "list[string]": [],
}

_PARAM_REFERENCE = re.compile(r"\$\{param\.([A-Za-z_][A-Za-z0-9_]*)")


def placeholder(type_: str | None, name: str) -> Any:
    """The value that stands in for param ``name`` of declared type ``type_``.

    Args:
        type_: The declared type; ``None`` for a param nothing declares.
        name: The param's name.

    Returns:
        A value of the declared type; ``"<param.NAME>"`` for strings and
        undeclared params.
    """
    if type_ in _TYPED_PLACEHOLDERS:
        return _TYPED_PLACEHOLDERS[type_]
    return f"<param.{name}>"


def _tokens(pointer: str) -> list[str]:
    """Split a JSON pointer into its reference tokens (RFC 6901)."""
    if not pointer:
        return []
    return [t.replace("~1", "/").replace("~0", "~") for t in pointer.split("/")[1:]]


def _node_at(root: yaml.Node | None, pointer: str) -> tuple[yaml.Node, yaml.Node] | None:
    """Find the node a JSON pointer names, with the node to report its position from.

    For a mapping entry that is the key, so the position is the start of the
    line the entry is on; for a sequence item it is the item itself.
    """
    if root is None:
        return None
    node = marker = root
    for token in _tokens(pointer):
        if isinstance(node, yaml.MappingNode):
            entry = next(
                (
                    (key, value)
                    for key, value in node.value
                    if isinstance(key, yaml.ScalarNode) and key.value == token
                ),
                None,
            )
            if entry is None:
                return None
            marker, node = entry
        elif isinstance(node, yaml.SequenceNode):
            if not token.isdigit() or int(token) >= len(node.value):
                return None
            node = marker = node.value[int(token)]
        else:
            return None
    return node, marker


# Files parsed during one check_file call (see parsed_yaml); None outside one.
_PARSED: ContextVar[dict[Path, yaml.Node | None] | None] = ContextVar("_PARSED", default=None)


@contextmanager
def parsed_yaml() -> Iterator[None]:
    """Parse each file at most once inside the block.

    The parsed files are dropped when the block exits, so nothing is held
    between checks and no file can be stale.
    """
    token = _PARSED.set({})
    try:
        yield
    finally:
        _PARSED.reset(token)


def _compose(file: Path) -> yaml.Node | None:
    cache = _PARSED.get()
    if cache is not None and file in cache:
        return cache[file]
    try:
        root = yaml.compose(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        root = None
    if cache is not None:
        cache[file] = root
    return root


def pointer_position(file: Path, pointer: str) -> tuple[int, int] | None:
    """The 1-based line and column a JSON pointer names in a YAML file.

    Args:
        file: The YAML file.
        pointer: A JSON pointer such as ``/params/region``.

    Returns:
        ``(line, column)``, or ``None`` when the file can't be read or the
        pointer names nothing in it.
    """
    found = _node_at(_compose(file), pointer)
    if found is None:
        return None
    mark = found[1].start_mark
    return mark.line + 1, mark.column + 1


def _referenced_params(file: Path, pointer: str) -> set[str]:
    """The ``${param.NAME}`` names written in the value a pointer names."""
    found = _node_at(_compose(file), pointer)
    if found is None:
        return set()
    names: set[str] = set()
    pending = [found[0]]
    while pending:
        node = pending.pop()
        if isinstance(node, yaml.ScalarNode):
            names.update(_PARAM_REFERENCE.findall(str(node.value)))
        elif isinstance(node, yaml.SequenceNode):
            pending.extend(node.value)
        elif isinstance(node, yaml.MappingNode):
            pending.extend(value for _, value in node.value)
    return names


def _param_name(diagnostic: Diagnostic) -> str | None:
    """The param a ``P101`` names, read from its pointer (``/params/<name>``)."""
    pointer = diagnostic.pointer or ""
    parts = pointer.strip("/").split("/")
    if len(parts) == 2 and parts[0] == "params":
        return parts[1]
    return None


VALUE_MASK = "<value>"
# Shorter values are left as they are: replacing "7" or "eu" would mangle
# unrelated text, and a value that short isn't a secret worth hiding.
_MIN_MASKED_LENGTH = 3


def _forms(value: str) -> set[str]:
    """``value`` as written and as ``repr`` and JSON would escape it, unquoted."""
    return {
        value,
        repr(value)[1:-1],
        json.dumps(value)[1:-1],
        json.dumps(value, ensure_ascii=False)[1:-1],
    }


def mask_values(issues: list[ValidationIssue], params: dict[str, str]) -> list[ValidationIssue]:
    """Replace every ``--param`` value in issue messages and hints.

    weevr-core quotes a bad value in some messages (``P103``, with ``repr``),
    and a plan check can name an alias built from one. Each value is masked
    as written and in its escaped forms. Longer text is replaced first, so a
    value that contains another is masked whole.
    """
    values = sorted(
        {form for v in params.values() if len(v) >= _MIN_MASKED_LENGTH for form in _forms(v)},
        key=len,
        reverse=True,
    )
    if not values:
        return issues

    def mask(text: str | None) -> str | None:
        if text is None:
            return None
        for value in values:
            text = text.replace(value, VALUE_MASK)
        return text

    masked: list[ValidationIssue] = []
    for issue in issues:
        message, hint = mask(issue.message), mask(issue.hint)
        if message == issue.message and hint == issue.hint:
            masked.append(issue)
        else:
            masked.append(replace(issue, message=message or "", hint=hint))
    return masked


def parse_param_args(args: list[str]) -> dict[str, str]:
    """Turn ``NAME=VALUE`` arguments into a dict; the last value of a name wins.

    Raises:
        ValueError: For an argument without ``=`` or with an empty name.
    """
    values: dict[str, str] = {}
    for arg in args:
        name, sep, value = arg.partition("=")
        if not sep or not name.strip():
            raise ValueError(f"expected NAME=VALUE, got '{arg}'")
        values[name.strip()] = value
    return values


def param_names(path: Path, manifest: ParamManifest | None) -> set[str]:
    """Every param a file declares, needs from its invoker, or uses undeclared.

    A project document has an empty manifest, so its own ``params:`` block is
    read instead.
    """
    names: set[str] = set()
    if manifest is not None:
        names.update(p.name for p in manifest.declared)
        names.update(manifest.invoker_required)
        names.update(manifest.undeclared_used)
    found = _node_at(_compose(path), "/params")
    if found is not None and isinstance(found[0], yaml.MappingNode):
        names.update(str(key.value) for key, _ in found[0].value)
    return names


def manifest_for(path: Path, project_root: Path | None) -> ParamManifest | None:
    """The file's param manifest, or ``None`` when weevr-core can't build one."""
    try:
        return param_manifest(path, project_root=project_root)
    except LOAD_FAILURES:
        # The load reports the problem itself; without a manifest there is
        # just no retry.
        logger.debug("No param manifest for %s", path, exc_info=True)
        return None


@dataclass
class MissingValues:
    """Placeholders filled in so far for one file, and the diagnostics behind them.

    Attributes:
        values: Runtime params to load with: given values plus placeholders.
        diagnostics: One ``P101`` / ``P110`` per param that got a placeholder.
    """

    values: dict[str, Any]
    diagnostics: list[Diagnostic] = field(default_factory=list)
    _filled: set[str] = field(default_factory=set)

    def fill(self, failure: list[Diagnostic], manifest: ParamManifest) -> bool:
        """Add placeholders for the params a failed load reported.

        Args:
            failure: The failed load's diagnostics, all ``P101`` / ``P110``.
            manifest: The file's param manifest.

        Returns:
            Whether any placeholder was added; ``False`` means a retry would
            fail the same way.
        """
        before = len(self._filled)
        for diag in failure:
            if diag.code == "P101":
                self._fill_required(diag, manifest)
            else:
                self._fill_undeclared(diag, manifest)
        return len(self._filled) > before

    def _add(self, name: str, value: Any, diag: Diagnostic | None) -> None:
        if name in self._filled or name in self.values:
            return
        self._filled.add(name)
        self.values[name] = value
        if diag is not None:
            self.diagnostics.append(diag)

    def _fill_required(self, failure: Diagnostic, manifest: ParamManifest) -> None:
        # weevr-core names only the first required param with no value; the
        # manifest lists them all. Keep weevr-core's diagnostic for its param
        # and report the others the same way, at their declarations.
        first = _param_name(failure)
        declared = {p.name: p for p in manifest.declared}
        for name in manifest.invoker_required:
            param = declared.get(name)
            type_ = param.type if param is not None else None
            if name == first:
                self._add(name, placeholder(type_, name), _with_position(failure))
                continue
            self._add(name, placeholder(type_, name), _missing_required(name, param))
        if first is not None and first not in self._filled:
            # Not in the manifest (a project document has none): read the
            # declared type where weevr-core says the param is declared.
            self._add(first, placeholder(_declared_type(failure), first), _with_position(failure))

    def _fill_undeclared(self, failure: Diagnostic, manifest: ParamManifest) -> None:
        remaining = [n for n in manifest.undeclared_used if n not in self._filled]
        named: set[str] = set()
        if failure.file and failure.pointer:
            named = _referenced_params(Path(failure.file), failure.pointer) & set(remaining)
        if named:
            # One reference can name several params; weevr-core reports it once.
            for name in sorted(named):
                diag = failure if len(named) == 1 else _unresolved(name, failure.file, failure)
                self._add(name, placeholder(None, name), diag)
            return
        # The reference couldn't be read back; fill every remaining name so the
        # retry ends, and report them on the failing file without a position.
        for name in remaining:
            self._add(name, placeholder(None, name), _unresolved(name, failure.file))


def _declared_type(diag: Diagnostic) -> str | None:
    """The ``type`` written in the param declaration a ``P101`` points at."""
    if not diag.file or not diag.pointer:
        return None
    found = _node_at(_compose(Path(diag.file)), f"{diag.pointer}/type")
    if found is None or not isinstance(found[0], yaml.ScalarNode):
        return None
    return str(found[0].value)


def _with_position(diag: Diagnostic) -> Diagnostic:
    """``diag`` with a line and column read from its pointer when it has none."""
    if diag.line is not None or not diag.file or not diag.pointer:
        return diag
    position = pointer_position(Path(diag.file), diag.pointer)
    if position is None:
        return diag
    return replace(diag, line=position[0], column=position[1])


def _missing_required(name: str, param: Any) -> Diagnostic:
    file = getattr(param, "file", None)
    pointer = getattr(param, "pointer", None) or f"/params/{name}"
    position = pointer_position(Path(file), pointer) if file else None
    return make_diagnostic(
        "P101",
        f"Required parameter '{name}' is missing (no runtime value and no default)",
        file=file,
        pointer=pointer,
        line=position[0] if position else None,
        column=position[1] if position else None,
        hint=f"Pass a value for '{name}' at run time, or give it a default.",
    )


def _unresolved(name: str, file: str | None, like: Diagnostic | None = None) -> Diagnostic:
    return make_diagnostic(
        "P110",
        f"Unresolved variable '${{param.{name}}}' with no default value",
        file=file,
        pointer=like.pointer if like is not None else None,
        line=like.line if like is not None else None,
        column=like.column if like is not None else None,
        hint=f"Declare '{name}' in params, or pass it at run time.",
    )
