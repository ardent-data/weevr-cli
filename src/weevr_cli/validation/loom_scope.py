"""Find the looms that supply column sets to a weave.

weevr-core loads each weave on its own during validation, so a weave whose
threads use a column set defined on an enclosing loom fails to load. This
module answers which looms in the project reference the weave and define the
set, from the raw YAML, so validation can say where the set comes from.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pathspec
import yaml

from weevr_cli.validation.orphans import extract_refs, normalize_ref


@dataclass(frozen=True)
class _Loom:
    path: str
    column_sets: frozenset[str]
    weaves: frozenset[str]


class LoomScope:
    """The project's looms, scanned once on first use."""

    def __init__(self, project_root: Path, *, ignore_spec: pathspec.PathSpec | None = None) -> None:
        """Create a scope over a project's looms.

        Args:
            project_root: The ``.weevr`` project directory.
            ignore_spec: Project ignore patterns; a loom they match is not
                deployed, so it can't supply anything.
        """
        self._root = project_root
        self._ignore_spec = ignore_spec
        self._looms: list[_Loom] | None = None

    def looms_defining(self, weave: str, column_set: str) -> list[str]:
        """Return the looms that reference ``weave`` and define ``column_set``.

        Args:
            weave: The weave's project-relative POSIX path.
            column_set: The column set's name.

        Returns:
            Project-relative loom paths, sorted; empty when none supplies it.
        """
        return [
            loom.path
            for loom in self._scan()
            if column_set in loom.column_sets and weave in loom.weaves
        ]

    def _scan(self) -> list[_Loom]:
        if self._looms is None:
            looms: list[_Loom] = []
            for path in sorted(self._root.rglob("*.loom")):
                rel = path.relative_to(self._root).as_posix()
                if self._ignore_spec is not None and self._ignore_spec.match_file(rel):
                    continue
                loom = _read_loom(path, rel)
                if loom is not None:
                    looms.append(loom)
            self._looms = looms
        return self._looms


def _read_loom(path: Path, rel: str) -> _Loom | None:
    """Parse a loom's column set names and weave refs; None if it can't be read.

    A loom that can't be parsed is reported by its own validation.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    sets = data.get("column_sets")
    names = frozenset(str(name) for name in sets) if isinstance(sets, dict) else frozenset()
    weaves = frozenset(
        normalize_ref(ref)
        for ref, _, location in extract_refs(data, rel)
        if location.startswith("weaves")
    )
    return _Loom(rel, names, weaves)
