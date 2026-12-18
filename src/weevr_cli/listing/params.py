"""Params view: the params each thread, weave and loom takes.

Built from weevr-core's param manifest, which reads a document's declarations
and its scope chain (project, loom, weave, thread) without a full load.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markup import escape
from rich.table import Table
from weevr.config import param_manifest
from weevr.errors import WeevError

from weevr_cli.validation.engine import LOAD_FAILURES, display_path

_EXECUTABLE_KINDS = ("loom", "weave", "thread")


@dataclass
class ParamRow:
    """One executable and the params it takes.

    Attributes:
        name: The executable's name.
        kind: ``loom``, ``weave`` or ``thread``.
        file: The document, project-relative.
        params: Declared params as JSON-ready dicts.
        invoker_required: Required params with no value the caller must supply.
        undeclared_used: Params referenced that nothing declares.
        error: ``{"code", "message"}`` when the manifest couldn't be built.
    """

    name: str
    kind: str
    file: str
    params: list[dict[str, Any]] = field(default_factory=list)
    invoker_required: list[str] = field(default_factory=list)
    undeclared_used: list[str] = field(default_factory=list)
    error: dict[str, str] | None = None


def _json_value(value: Any) -> Any:
    """``value`` with dates and other YAML-only scalars written as text."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, list):
        return [_json_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_value(v) for k, v in value.items()}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _row(project_root: Path, rel: str, kind: str) -> ParamRow:
    path = project_root / rel
    try:
        manifest = param_manifest(path, project_root=project_root)
    except WeevError as exc:
        code = exc.diagnostics[0].code if exc.diagnostics else "CLI103"
        return ParamRow(path.stem, kind, rel, error={"code": code, "message": exc.message})
    except LOAD_FAILURES as exc:
        message = f"{type(exc).__name__}: {exc}"
        return ParamRow(path.stem, kind, rel, error={"code": "CLI103", "message": message})
    params = [
        {
            "name": p.name,
            "type": p.type,
            "required": p.required,
            "default": _json_value(p.default),
            "description": p.description,
            "tier": p.tier,
            "declared_in": display_path(Path(p.file), project_root) if p.file else None,
        }
        for p in manifest.declared
    ]
    return ParamRow(
        manifest.executable,
        kind,
        rel,
        params=params,
        invoker_required=list(manifest.invoker_required),
        undeclared_used=list(manifest.undeclared_used),
    )


def build_param_rows(project_root: Path, documents: list[tuple[str, str]]) -> list[ParamRow]:
    """Build the params of every executable among ``documents``.

    Args:
        project_root: The project root.
        documents: ``(project-relative path, kind)`` pairs; other kinds are skipped.

    Returns:
        One row per executable, sorted by file. A document whose manifest can't
        be built gets a row with ``error`` set instead of stopping the listing.
    """
    return [
        _row(project_root, rel, kind)
        for rel, kind in sorted(documents)
        if kind in _EXECUTABLE_KINDS
    ]


def _default(value: Any) -> str:
    return "" if value is None else str(value)


def render_params(rows: list[ParamRow], console: Console) -> None:
    """Render the params of every executable as one Rich table."""
    table = Table(title="Params")
    for column in ("Executable", "Param", "Type", "Required", "Default", "Declared in"):
        table.add_column(column)
    for row in rows:
        label = escape(f"{row.file} ({row.kind})")
        if row.error is not None:
            message = escape(f"{row.error['code']} {row.error['message']}")
            table.add_row(label, f"[red]{message}[/red]", "", "", "", "")
            continue
        if not row.params and not row.undeclared_used:
            table.add_row(label, "[dim]none[/dim]", "", "", "", "")
            continue
        for param in row.params:
            declared = f"{param['declared_in'] or ''} ({param['tier']})"
            # "yes" means the caller has to supply a value: required, no default.
            required = "yes" if param["name"] in row.invoker_required else "no"
            table.add_row(
                label,
                escape(param["name"]),
                escape(param["type"] or ""),
                required,
                escape(_default(param["default"])),
                escape(declared),
            )
            label = ""
        for name in row.undeclared_used:
            table.add_row(label, escape(name), "", "", "", "[yellow]undeclared[/yellow]")
            label = ""
    console.print(table)


def render_params_json(rows: list[ParamRow]) -> dict[str, Any]:
    """Build the JSON form of the params view.

    ``error`` appears only on executables whose params couldn't be read.
    """
    executables: list[dict[str, Any]] = []
    for row in rows:
        entry: dict[str, Any] = {
            "name": row.name,
            "kind": row.kind,
            "file": row.file,
            "params": row.params,
            "invoker_required": row.invoker_required,
            "undeclared_used": row.undeclared_used,
        }
        if row.error is not None:
            entry["error"] = row.error
        executables.append(entry)
    return {"executables": executables}
