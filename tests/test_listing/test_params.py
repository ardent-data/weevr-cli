"""Tests for the params view of ``weevr list``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.helpers import write_doc, write_weevr_yaml
from weevr_cli.cli import app
from weevr_cli.listing.params import build_param_rows

runner = CliRunner()


def _project(root: Path) -> Path:
    write_weevr_yaml(root)
    with (root / "weevr.yaml").open("a", encoding="utf-8") as f:
        f.write(
            "params:\n"
            "  env: {name: env, type: string, default: dev}\n"
            "  region: {name: region, type: string, required: true}\n"
        )
    write_doc(
        root / "s" / "t.thread",
        'config_version: "2.0"\n'
        "params:\n  run_date: {name: run_date, type: date, default: '2024-01-01'}\n"
        'sources: {main: {type: delta, alias: "silver.${param.env}_${param.nope}"}}\n'
        "target: {alias: silver.t}\n",
    )
    write_doc(
        root / "w.weave",
        'config_version: "2.0"\nthreads:\n  - ref: s/t.thread\n    params: {nope: x}\n',
    )
    return root


def test_rows_cover_every_executable_with_tier_and_file(tmp_path: Path) -> None:
    root = _project(tmp_path)
    rows = build_param_rows(root, [("s/t.thread", "thread"), ("w.weave", "weave")])
    assert [(r.file, r.kind) for r in rows] == [("s/t.thread", "thread"), ("w.weave", "weave")]
    thread = rows[0]
    declared = {p["name"]: (p["tier"], p["declared_in"]) for p in thread.params}
    assert declared["env"] == ("project", "weevr.yaml")
    assert declared["run_date"] == ("thread", "s/t.thread")
    assert "region" in thread.invoker_required
    assert "nope" in thread.undeclared_used
    assert thread.error is None


def test_list_params_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _project(tmp_path)
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["--json", "list", "--format", "params"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    files = [e["file"] for e in data["executables"]]
    assert files == sorted(files)
    thread = next(e for e in data["executables"] if e["file"] == "s/t.thread")
    assert set(thread) == {
        "name",
        "kind",
        "file",
        "params",
        "invoker_required",
        "undeclared_used",
        "error",
    }
    env = next(p for p in thread["params"] if p["name"] == "env")
    assert set(env) == {
        "name",
        "type",
        "required",
        "default",
        "description",
        "tier",
        "declared_in",
    }
    assert (env["type"], env["default"], env["tier"], env["declared_in"]) == (
        "string",
        "dev",
        "project",
        "weevr.yaml",
    )
    assert thread["error"] is None


def test_list_params_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _project(tmp_path)
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["list", "--format", "params"], terminal_width=200)
    assert result.exit_code == 0
    for text in ("Executable", "Declared in", "s/t.thread", "run_date", "weevr.yaml", "nope"):
        assert text in result.output
    assert "undeclared" in result.output


def test_unloadable_document_is_listed_with_its_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path)
    write_doc(root / "bad.weave", 'config_version: "2.0"\nthreads:\n  - ref: missing.thread\n')
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["--json", "list", "--format", "params"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    bad = next(e for e in data["executables"] if e["file"] == "bad.weave")
    assert bad["error"]["code"] == "C301"
    assert bad["params"] == []
    assert any(e["file"] == "s/t.thread" for e in data["executables"])


def test_format_help_lists_params() -> None:
    assert "params" in runner.invoke(app, ["list", "--help"]).output


def test_unloadable_document_shows_its_error_in_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path)
    write_doc(root / "bad.weave", 'config_version: "2.0"\nthreads:\n  - ref: missing.thread\n')
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["list", "--format", "params"], terminal_width=200)
    assert result.exit_code == 0
    assert "C301" in result.output


def test_date_default_is_written_as_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_weevr_yaml(tmp_path)
    write_doc(
        tmp_path / "t.thread",
        'config_version: "2.0"\n'
        "params:\n  day: {name: day, type: date, default: 2024-01-01}\n"
        "sources: {main: {type: delta, alias: silver.raw}}\n"
        "target: {alias: silver.t}\n",
    )
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["--json", "list", "--format", "params"])
    assert result.exit_code == 0
    (entry,) = json.loads(result.output)["executables"]
    assert entry["params"][0]["default"] == "2024-01-01"
