"""Tests for the validate command."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.helpers import write_doc, write_weevr_yaml
from weevr_cli.cli import app
from weevr_cli.commands import validate as validate_cmd
from weevr_cli.validation import engine as validate_engine
from weevr_cli.validation.engine import FileCheck
from weevr_cli.validation.results import ValidationIssue

runner = CliRunner()

# Minimal valid file content
_THREAD = (
    'config_version: "2.0"\n'
    "sources:\n  raw:\n    type: csv\n    path: Files/raw.csv\n"
    "target:\n  path: Tables/raw\n"
)
_WEAVE = 'config_version: "2.0"\nthreads:\n  - ref: staging/stg_customers.thread\n'
_LOOM = 'config_version: "2.0"\nweaves:\n  - ref: staging.weave\n'


def _make_project(tmp_path: Path, files: dict[str, str] | None = None) -> Path:
    """Create a project with optional files, declaring each document's kind from its extension."""
    project = tmp_path / "test.weevr"
    write_weevr_yaml(project)
    weevr_dir = project / ".weevr"
    weevr_dir.mkdir()
    if files:
        for rel, content in files.items():
            write_doc(project / rel, content)
    return project


def test_validate_valid_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Project with valid files passes validation."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert "passed" in result.output.lower() or "0 errors" in result.output


def test_validate_schema_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Project with invalid file reports schema error."""
    bad_thread = "sources:\n  raw:\n    type: csv\n"
    project = _make_project(
        tmp_path,
        {
            "staging/bad.thread": bad_thread,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 1


def test_validate_broken_ref(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Broken ref is reported as error."""
    weave = 'config_version: "2.0"\nthreads:\n  - ref: staging/missing.thread\n'
    project = _make_project(tmp_path, {"staging.weave": weave})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 1


def test_validate_orphan_warning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Orphan file produces warning but still passes."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging/unused.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert "warning" in result.output.lower()
    data = _json_validate([])
    assert [(i["severity"], i["code"], i["file"]) for i in data["issues"]] == [
        ("warning", "CLI101", "staging/unused.thread")
    ]
    assert data["issues"][0]["docs_url"].endswith("/cli/diagnostics/#cli101")


def test_validate_strict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """--strict treats warnings as errors."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging/unused.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "--strict"])
    assert result.exit_code == 1


def test_validate_single_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Single file validation runs schema check."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "staging/stg_customers.thread"])
    assert result.exit_code == 0


def test_validate_single_file_no_orphans(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Single file mode does not report orphans."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "staging/stg_customers.thread"])
    assert result.exit_code == 0
    assert "orphan" not in result.output.lower()


def test_validate_directory_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Directory target validates schema + refs recursively."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "staging"])
    assert result.exit_code == 0


def test_validate_looms_not_orphans(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Looms are excluded from orphan detection."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert "orphan" not in result.output.lower()


def test_validate_json_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """--json returns structured JSON matching contract."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["valid"] is True
    assert "errors" in data
    assert "warnings" in data
    assert "files_checked" in data
    assert "issues" in data


def test_validate_path_traversal_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Weave with ref: ../outside.thread produces error."""
    weave = 'config_version: "2.0"\nthreads:\n  - ref: ../outside.thread\n'
    project = _make_project(tmp_path, {"staging.weave": weave})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 1


def test_validate_nonexistent_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-existent path argument produces error."""
    project = _make_project(tmp_path)
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "does_not_exist.thread"])
    assert result.exit_code == 1


def test_validate_single_file_broken_ref(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Single-file validation detects broken immediate ref."""
    weave = 'config_version: "2.0"\nthreads:\n  - ref: staging/missing.thread\n'
    project = _make_project(tmp_path, {"staging.weave": weave})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "staging.weave"])
    assert result.exit_code == 1


def test_validate_directory_broken_ref(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Directory validation detects broken ref."""
    weave = 'config_version: "2.0"\nthreads:\n  - ref: staging/missing.thread\n'
    project = _make_project(
        tmp_path,
        {
            "sub/staging.weave": weave,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "sub"])
    assert result.exit_code == 1


def test_validate_absolute_path_ref_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Weave with absolute path ref produces error."""
    weave = 'config_version: "2.0"\nthreads:\n  - ref: /etc/passwd\n'
    project = _make_project(tmp_path, {"staging.weave": weave})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 1


def test_validate_no_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A directory holding no documents returns no_files_found error."""
    project = _make_project(tmp_path)
    (project / "empty").mkdir()
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate", "empty"])
    assert result.exit_code == 1
    assert json.loads(result.output)["code"] == "no_files_found"


def test_validate_skips_files_in_weevr_ignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Files matching .weevr/ignore are not validated and not flagged as orphans."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
            # Scratch file would otherwise be flagged as orphan and (if broken)
            # would also fail schema validation.
            "scratch/wip.thread": "this is not valid yaml for a thread\n",
        },
    )
    (project / ".weevr" / "ignore").write_text("scratch/\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert "scratch/wip.thread" not in result.output


def test_validate_skips_files_in_root_weevrignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A .weevrignore at the project root is honored the same as .weevr/ignore."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
            "scratch/wip.thread": "broken\n",
        },
    )
    (project / ".weevrignore").write_text("scratch/\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert "scratch/wip.thread" not in result.output


def test_validate_explicit_path_bypasses_ignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An explicit path to an ignored file is still validated."""
    project = _make_project(
        tmp_path,
        {
            "scratch/wip.thread": "not valid\n",
        },
    )
    (project / ".weevr" / "ignore").write_text("scratch/\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "scratch/wip.thread"])
    # File is explicitly requested, so it must be checked. Schema is invalid,
    # so the command fails — but the important thing is the file was NOT skipped.
    assert result.exit_code == 1


def test_validate_explicit_directory_bypasses_ignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Passing a directory that is itself ignored still validates its files.

    Rationale: if the user ran `weevr validate scratch/`, they intentionally
    named the directory. The ignore filter applies only to the full-project
    scan; explicit targets — file or directory — always bypass it.
    """
    project = _make_project(
        tmp_path,
        {
            "scratch/wip.thread": "not valid\n",
        },
    )
    (project / ".weevr" / "ignore").write_text("scratch/\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "scratch"])
    # Directory explicitly targeted → scratch/wip.thread must be checked.
    # Its schema is invalid, so the command fails with exit 1.
    assert result.exit_code == 1


def test_validate_ignores_deploy_ignore_patterns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """validate must NOT honor .weevr/deploy-ignore (deploy-only scope)."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
            "scratch/orphan.thread": _THREAD,
        },
    )
    # deploy-ignore should NOT exclude scratch/ from validation.
    (project / ".weevr" / "deploy-ignore").write_text("scratch/\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    # scratch/orphan.thread is not referenced anywhere → orphan warning fires.
    assert "orphan.thread" in result.output.lower()


def test_validate_notes_a_leftover_deploy_ignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A leftover .weevr/deploy-ignore gets a notice; validate still passes."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    (project / ".weevr" / "deploy-ignore").write_text("# noop\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert ".weevr/deploy-ignore" in result.output
    assert "deploy" in result.output


def test_validate_json_mode_suppresses_deploy_ignore_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In --json mode, the deploy-ignore notice must not appear anywhere in output.

    The notice goes to a stderr-routed Rich Console that is ``quiet=True`` in
    JSON mode, so it should never reach the user. This pins that guarantee.
    """
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    (project / ".weevr" / "deploy-ignore").write_text("# noop\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    assert result.exit_code == 0
    # Merged stdout/stderr output must contain no warning text.
    assert ".weevr/deploy-ignore" not in result.output
    # And the JSON payload itself must parse cleanly.
    payload = json.loads(result.output)
    assert isinstance(payload, dict)


def _json_validate(args: list[str]) -> dict:
    result = runner.invoke(app, ["--json", "validate", *args])
    return {"exit_code": result.exit_code, **json.loads(result.output)}


def test_validate_schema_error_has_location(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A structural error comes back with its code, location and line."""
    project = _make_project(
        tmp_path, {"bad.thread": 'config_version: "2.0"\nsources:\n  raw: {type: csv}\n'}
    )
    monkeypatch.chdir(project)
    data = _json_validate(["bad.thread"])
    assert data["exit_code"] == 1
    [issue] = data["issues"]
    assert {k: issue[k] for k in ("severity", "file", "code", "name", "location", "pointer")} == {
        "severity": "error",
        "file": "bad.thread",
        "code": "C101",
        "name": "missing-field",
        "location": "target",
        "pointer": "/target",
    }
    assert isinstance(issue["line"], int)
    assert issue["docs_url"].endswith("#c101")


_PARAM_THREAD = (
    'config_version: "2.0"\n'
    "params: {run_date: {name: run_date, type: string}}\n"
    "sources:\n"
    '  raw: {type: csv, path: "Files/${param.run_date}.csv"}\n'
    "target: {path: Tables/raw}\n"
)


def test_validate_missing_param_is_warning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _make_project(tmp_path, {"p.thread": _PARAM_THREAD})
    monkeypatch.chdir(project)
    data = _json_validate(["p.thread"])
    assert data["exit_code"] == 0
    assert data["warnings"] == 1
    assert (data["issues"][0]["code"], data["issues"][0]["location"]) == ("P101", "params.run_date")


def test_validate_missing_param_strict_is_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"p.thread": _PARAM_THREAD})
    monkeypatch.chdir(project)
    data = _json_validate(["--strict", "p.thread"])
    assert data["exit_code"] == 1
    assert data["errors"] == 1


def test_validate_broken_ref_reported_on_weave(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    weave = 'config_version: "2.0"\nthreads:\n  - ref: staging/missing.thread\n'
    project = _make_project(tmp_path, {"staging.weave": weave})
    monkeypatch.chdir(project)
    data = _json_validate([])
    errors = [i for i in data["issues"] if i["severity"] == "error"]
    assert len(errors) == 1
    assert errors[0]["file"] == "staging.weave"
    assert "staging/missing.thread" in errors[0]["message"]


def test_validate_broken_child_reported_once_on_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A broken thread is validated directly and via its weave, but reported once."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": 'config_version: "2.0"\nsources: {}\n',
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate([])
    errors = [i for i in data["issues"] if i["severity"] == "error"]
    assert len(errors) == 1
    assert errors[0]["file"] == "staging/stg_customers.thread"


def test_validate_targeted_weave_reports_child_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": 'config_version: "2.0"\nsources: {}\n',
            "staging.weave": _WEAVE,
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate(["staging.weave"])
    assert data["exit_code"] == 1
    assert data["files_checked"] == 1
    assert {i["file"] for i in data["issues"]} == {"staging/stg_customers.thread"}


def test_validate_json_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _make_project(tmp_path, {"p.thread": _PARAM_THREAD})
    monkeypatch.chdir(project)
    data = _json_validate(["p.thread"])
    assert set(data) == {
        "exit_code", "valid", "errors", "warnings", "info", "files_checked", "issues",
    }  # fmt: skip
    assert set(data["issues"][0]) == {
        "severity", "file", "message", "location", "code", "name",
        "line", "column", "pointer", "hint", "docs_url",
    }  # fmt: skip


def test_validate_reports_orphans_when_other_files_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging/unused.thread": _THREAD,
            "staging/broken.thread": 'config_version: "2.0"\nsources: {}\n',
            "staging.weave": 'config_version: "2.0"\nthreads:\n'
            "  - ref: staging/stg_customers.thread\n  - ref: staging/broken.thread\n",
            "daily.loom": 'config_version: "2.0"\nweaves:\n  - staging\n',
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 1
    warnings = [i["file"] for i in data["issues"] if i["severity"] == "warning"]
    assert warnings == ["staging/unused.thread"]


def _delta_thread(source: str, target: str, extra: str = "") -> str:
    return (
        'config_version: "2.0"\n'
        f"sources: {{main: {{type: delta, alias: {source}}}}}\n"
        f"target: {{alias: {target}}}\n{extra}"
    )


_SAME_TARGET = {
    "staging/a.thread": _delta_thread("silver.one", "silver.same"),
    "staging/b.thread": _delta_thread("silver.two", "silver.same"),
    "staging.weave": 'config_version: "2.0"\nthreads:\n'
    "  - ref: staging/a.thread\n  - ref: staging/b.thread\n",
    "daily.loom": _LOOM,
}


def test_validate_reports_plan_errors_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The weave is checked directly and through the loom; the error appears once."""
    project = _make_project(tmp_path, _SAME_TARGET)
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 1
    assert [(i["severity"], i["file"]) for i in data["issues"]] == [("error", "staging.weave")]
    assert "silver.same" in data["issues"][0]["message"]


def test_validate_targeted_weave_runs_plan_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, _SAME_TARGET)
    monkeypatch.chdir(project)
    data = _json_validate(["staging.weave"])
    assert data["exit_code"] == 1
    assert data["errors"] == 1


def test_validate_skips_plan_checks_when_load_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = dict(_SAME_TARGET)
    files["staging/b.thread"] = 'config_version: "2.0"\nsources: {}\n'
    project = _make_project(tmp_path, files)
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert {i["file"] for i in data["issues"]} == {"staging/b.thread"}


def test_validate_load_warnings_become_issues_not_log_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD + "execution: {max_parallel_threads: 2}\n",
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    data = json.loads(result.output)
    assert result.exit_code == 0
    assert data["warnings"] >= 1
    assert all(not i["message"].startswith("WARN") for i in data["issues"])


def test_validate_continues_past_unloadable_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
            "num.loom": 'config_version: "2.0"\nweaves:\n  - ref: 7\n',
        },
    )
    (project / "bin.thread").write_bytes(b"\xff\xfe\x00bad")
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 1
    assert data["files_checked"] == 6  # weevr.yaml is a document too
    errors = sorted((i["file"], i["code"]) for i in data["issues"] if i["severity"] == "error")
    assert errors == [("bin.thread", "C003"), ("num.loom", "C304")]


def test_validate_silences_weevr_logging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Load warnings are reported as issues, so weevr's logger must not print them.

    pytest captures log records itself, so assert on the handler rather than
    on stderr.
    """
    import logging

    logger = logging.getLogger("weevr")
    monkeypatch.setattr(logger, "handlers", [])
    project = _make_project(tmp_path, {"staging/stg_customers.thread": _THREAD})
    monkeypatch.chdir(project)
    runner.invoke(app, ["validate"])
    assert any(isinstance(h, logging.NullHandler) for h in logger.handlers)


_SOURCE = "sources: {main: {type: delta, alias: silver.raw}}\n"
_WATERMARK = (
    "load: {mode: incremental_watermark, watermark_column: ts, watermark_type: timestamp}\n"
)
_CDC = "load: {mode: cdc, cdc: {preset: delta_cdf}}\n"
_DIMENSION = (
    "  dimension:\n    business_key: [id]\n    surrogate_key: {name: dim_sk, columns: [id]}\n"
)
_FOREACH = (
    "with:\n"
    "  sub:\n"
    "    from: main\n"
    "    steps:\n"
    "      - foreach:\n"
    "          values: [a]\n"
    "          as: x\n"
    "          steps:\n"
    "            - filter: {expr: \"id = '{x}'\"}\n"
)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        pytest.param(
            _SOURCE + "target: {alias: silver.t, warp: missing}\n",
            "missing",
            id="target-warp-not-found",
        ),
        pytest.param(
            "sources:\n"
            "  main:\n"
            "    type: delta\n"
            "    alias: silver.raw\n"
            "    dedup: {keys: [id], order_by: ts ASC}\n"
            "target: {alias: silver.t}\n" + _WATERMARK,
            "ts DESC",
            id="watermark-dedup-order",
        ),
        pytest.param(
            "sources:\n"
            "  main:\n"
            "    type: delta\n"
            "    alias: silver.raw\n"
            "    dedup: {keys: [id]}\n"
            "target: {alias: silver.t}\n" + _CDC,
            "sets dedup",
            id="cdc-dedup",
        ),
        pytest.param(
            _SOURCE + "target:\n  alias: gold.dim\n" + _DIMENSION + _CDC,
            "target.dimension is not supported with load.mode: cdc",
            id="cdc-dimension",
        ),
        pytest.param(
            _SOURCE + "target:\n  alias: gold.dim\n" + _DIMENSION + "write: {mode: merge}\n",
            "write.mode 'merge' cannot be set",
            id="dimension-write-mode",
        ),
        pytest.param(
            _SOURCE + "target: {alias: silver.t}\n" + _FOREACH,
            "foreach is not supported in with.sub.steps",
            id="foreach-in-with",
        ),
    ],
)
def test_validate_rejects_stricter_load_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str, expected: str
) -> None:
    """Configs weevr-core 1.20.4 stopped loading fail `weevr validate`."""
    project = _make_project(tmp_path, {"t.thread": 'config_version: "2.0"\n' + body})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate", "t.thread"])
    assert result.exit_code == 1, result.output
    issues = json.loads(result.output)["issues"]
    assert [i["severity"] for i in issues] == ["error"]
    assert expected in issues[0]["message"]


_LOOKUP_THREAD = (
    'config_version: "2.0"\n'
    "sources: {main: {type: delta, alias: silver.raw}, dim: {lookup: shared}}\n"
    "target: {alias: silver.t}\n"
)
_LOOM_ON_WEAVE = 'config_version: "2.0"\nweaves:\n  - ref: w.weave\n'


def test_validate_undefined_source_lookup_in_weave_is_error_on_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lookup no visible scope defines fails when the thread loads through a weave."""
    project = _make_project(
        tmp_path,
        {
            "t.thread": _LOOKUP_THREAD,
            "w.weave": 'config_version: "2.0"\nthreads:\n  - ref: t.thread\n',
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate", "w.weave"])
    assert result.exit_code == 1, result.output
    issues = json.loads(result.output)["issues"]
    assert [(i["severity"], i["file"]) for i in issues] == [("error", "t.thread")]
    assert "undefined lookup 'shared'" in issues[0]["message"]


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(["validate", "t.thread", "--strict"], id="single-file"),
        pytest.param(["validate", "--strict"], id="project-scan"),
    ],
)
def test_validate_weave_scoped_lookup_passes_strict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    """A thread relying on its weave's lookup stays clean.

    weevr-core warns when such a thread loads alone. The CLI doesn't show that
    warning: the project scan loads every thread alone, so it would fire on
    valid threads and `--strict` would then block their deploy.
    """
    project = _make_project(
        tmp_path,
        {
            "t.thread": _LOOKUP_THREAD,
            "w.weave": (
                'config_version: "2.0"\n'
                "lookups:\n"
                "  shared:\n"
                "    source: {type: delta, alias: silver.dim}\n"
                "threads:\n"
                "  - ref: t.thread\n"
            ),
            "daily.loom": _LOOM_ON_WEAVE,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output


def test_validate_value_error_has_no_pydantic_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    thread = (
        'config_version: "2.0"\n'
        "sources: {fact: {type: csv, path: data/fact.csv}}\n"
        "target: {path: Tables/fact}\n"
    )
    weave = (
        'config_version: "2.0"\n'
        "threads: [{ref: a/fact.thread}]\n"
        "pre_steps:\n"
        "  - {type: quality_gate, name: no_shrink, check: row_count_delta, target: fact,\n"
        "     max_decrease_pct: 10}\n"
    )
    project = _make_project(tmp_path, {"a/fact.thread": thread, "a/nightly.weave": weave})
    monkeypatch.chdir(project)
    data = _json_validate(["a/nightly.weave"])
    assert data["exit_code"] == 1
    [issue] = data["issues"]
    assert issue["location"] == "pre_steps"
    assert issue["message"].startswith("pre_steps[0] ('no_shrink'):")


# A thread using a column set it doesn't define itself.
_SET_THREAD = (
    'config_version: "2.0"\n'
    "sources: {fact: {type: csv, path: data/fact.csv}}\n"
    "steps:\n"
    "  - rename: {column_set: std}\n"
    "target: {path: Tables/fact_b}\n"
    "write: {mode: overwrite}\n"
)
_STD_SET = "column_sets:\n  std: {source: {type: yaml, path: mappings/std.yaml}}\n"


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(["validate", "b/fact.thread", "--strict"], id="single-file"),
        pytest.param(["validate", "--strict"], id="project-scan"),
    ],
)
def test_validate_weave_scoped_column_set_passes_strict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    """A thread relying on its weave's column set stays clean, as with lookups."""
    weave = 'config_version: "2.0"\n' + _STD_SET + "threads: [{ref: b/fact.thread}]\n"
    loom = 'config_version: "2.0"\nweaves: [{ref: b/sales.weave}]\n'
    project = _make_project(
        tmp_path, {"b/fact.thread": _SET_THREAD, "b/sales.weave": weave, "b/main.loom": loom}
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", *args])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["issues"] == []


_LOOM_WITH_SET = 'config_version: "2.0"\n' + _STD_SET + "weaves: [{ref: b/sales.weave}]\n"
_PLAIN_WEAVE = 'config_version: "2.0"\nthreads: [{ref: b/fact.thread}]\n'


@pytest.mark.parametrize(
    "args", [pytest.param(["b/sales.weave"], id="weave"), pytest.param([], id="project-scan")]
)
def test_validate_loom_supplied_column_set_warns_on_weave(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    project = _make_project(
        tmp_path,
        {
            "b/fact.thread": _SET_THREAD,
            "b/sales.weave": _PLAIN_WEAVE,
            "b/main.loom": _LOOM_WITH_SET,
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate(args)
    assert data["exit_code"] == 0, data
    [issue] = data["issues"]
    assert (issue["severity"], issue["code"], issue["file"], issue["location"]) == (
        "warning",
        "CLI102",
        "b/sales.weave",
        None,
    )
    assert "'std'" in issue["message"]
    assert "R124" in issue["message"]
    assert "b/main.loom" in issue["message"]


def test_validate_loom_supplied_column_set_fails_strict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "b/fact.thread": _SET_THREAD,
            "b/sales.weave": _PLAIN_WEAVE,
            "b/main.loom": _LOOM_WITH_SET,
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate(["--strict", "b/sales.weave"])
    assert data["exit_code"] == 1
    assert data["errors"] == 1


@pytest.mark.parametrize(
    "loom",
    [
        pytest.param('config_version: "2.0"\nweaves: [{ref: b/sales.weave}]\n', id="no-set"),
        pytest.param(_LOOM_WITH_SET.replace("std:", "other:"), id="other-set"),
        pytest.param(_LOOM_WITH_SET.replace("b/sales.weave", "b/x.weave"), id="other-weave"),
    ],
)
def test_validate_undefined_column_set_without_supplying_loom_is_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, loom: str
) -> None:
    project = _make_project(
        tmp_path, {"b/fact.thread": _SET_THREAD, "b/sales.weave": _PLAIN_WEAVE, "b/main.loom": loom}
    )
    monkeypatch.chdir(project)
    data = _json_validate(["b/sales.weave"])
    assert data["exit_code"] == 1
    [issue] = data["issues"]
    assert (issue["severity"], issue["file"]) == ("error", "b/fact.thread")
    assert "undefined column set 'std'" in issue["message"]


def test_validate_ignored_loom_does_not_supply_column_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "b/fact.thread": _SET_THREAD,
            "b/sales.weave": _PLAIN_WEAVE,
            "b/main.loom": _LOOM_WITH_SET,
            ".weevrignore": "b/main.loom\n",
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate(["b/sales.weave"])
    assert data["exit_code"] == 1
    assert data["issues"][0]["severity"] == "error"


def test_validate_undefined_column_set_in_loom_is_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loom = 'config_version: "2.0"\nweaves: [{ref: b/sales.weave}]\n'
    project = _make_project(
        tmp_path, {"b/fact.thread": _SET_THREAD, "b/sales.weave": _PLAIN_WEAVE, "b/main.loom": loom}
    )
    monkeypatch.chdir(project)
    data = _json_validate(["b/main.loom"])
    assert data["exit_code"] == 1
    assert [i["severity"] for i in data["issues"]] == ["error"]


def test_validate_names_every_supplying_loom(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "b/fact.thread": _SET_THREAD,
            "b/sales.weave": _PLAIN_WEAVE,
            "z.loom": _LOOM_WITH_SET,
            "a.loom": _LOOM_WITH_SET,
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate(["b/sales.weave"])
    assert data["exit_code"] == 0
    assert "a.loom, z.loom" in data["issues"][0]["message"]


def test_validate_undefined_column_set_outside_project_is_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a project root no loom is consulted, so the error stays."""
    (tmp_path / "fact.thread").write_text("kind: thread\n" + _SET_THREAD)
    (tmp_path / "sales.weave").write_text(
        'kind: weave\nconfig_version: "2.0"\nthreads: [{ref: fact.thread}]\n'
    )
    (tmp_path / "main.loom").write_text(
        'kind: loom\nconfig_version: "2.0"\n' + _STD_SET + "weaves: [{ref: sales.weave}]\n"
    )
    monkeypatch.chdir(tmp_path)
    data = _json_validate(["sales.weave"])
    assert data["exit_code"] == 1
    [issue] = data["issues"]
    assert (issue["severity"], issue["code"]) == ("error", "R124")


# weevr 2.0 documents: each declares its kind in the envelope.
_V2_THREAD = (
    'kind: thread\nconfig_version: "2.0"\n'
    "sources: {raw: {type: csv, path: Files/raw.csv}}\n"
    "target: {path: Tables/raw}\n"
)
_V2_BROKEN_THREAD = 'kind: thread\nconfig_version: "2.0"\nsources: {}\n'
_V2_WEAVE = 'kind: weave\nconfig_version: "2.0"\nthreads: [{ref: staging/stg.thread}]\n'
_V2_LOOM = 'kind: loom\nconfig_version: "2.0"\nweaves: [{ref: staging.weave}]\n'
_V2_CHAIN = {
    "staging/stg.thread": _V2_THREAD,
    "staging.weave": _V2_WEAVE,
    "daily.loom": _V2_LOOM,
}


def _issue_files(data: dict, severity: str | None = None) -> set[str]:
    return {i["file"] for i in data["issues"] if severity is None or i["severity"] == severity}


def test_validate_yaml_document_declaring_a_kind_is_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {**_V2_CHAIN, "staging/raw.yaml": _V2_BROKEN_THREAD})
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 1
    assert _issue_files(data, "error") == {"staging/raw.yaml"}


def test_validate_typed_file_without_a_kind_is_still_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {**_V2_CHAIN, "staging/odd.thread": "- not a mapping\n"})
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 1
    assert "staging/odd.thread" in _issue_files(data, "error")


def test_validate_skips_dot_directories_and_platform_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            **_V2_CHAIN,
            ".scratch/wip.thread": _V2_BROKEN_THREAD,
            ".scratch/wip.yaml": _V2_BROKEN_THREAD,
            ".platform": '{"metadata": {"type": "Lakehouse"}}\n',
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 0, data
    assert data["files_checked"] == 4
    assert not {f for f in _issue_files(data) if f.startswith(".")}


def test_validate_project_scan_includes_weevr_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path)
    (project / "weevr.yaml").write_text('kind: project\nconfig_version: "2.0"\nname: p\n')
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 1
    assert data["files_checked"] == 1
    assert _issue_files(data, "error") == {"weevr.yaml"}


def test_validate_project_with_only_weevr_yaml_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path)
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 0, data
    assert data["files_checked"] == 1


def test_validate_does_not_report_weevr_yaml_or_params_as_orphans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path, {**_V2_CHAIN, "params.yaml": 'kind: params\nconfig_version: "2.0"\n'}
    )
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 0, data
    assert data["files_checked"] == 5
    assert not _issue_files(data) & {"weevr.yaml", "params.yaml"}


_V2_SET_THREAD = (
    'kind: thread\nconfig_version: "2.0"\n'
    "sources: {fact: {type: csv, path: data/fact.csv}}\n"
    "steps:\n  - rename: {column_set: std}\n"
    "target: {path: Tables/fact_b}\n"
    "write: {mode: overwrite}\n"
)
_V2_SALES_WEAVE = 'kind: weave\nconfig_version: "2.0"\nthreads: [{ref: b/fact.thread}]\n'
_V2_LOOM_WITH_SET = (
    'kind: loom\nconfig_version: "2.0"\n'
    "column_sets:\n  std: {source: {type: yaml, path: mappings/std.yaml}}\n"
    "weaves: [{ref: b/sales.yaml}]\n"
)


@pytest.mark.parametrize(
    "args", [pytest.param(["b/sales.yaml"], id="weave"), pytest.param([], id="project-scan")]
)
def test_validate_yaml_weave_gets_loom_supplied_column_sets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    """A kind: weave document named .yaml is treated as a weave, by path or in a scan."""
    project = _make_project(
        tmp_path,
        {
            "b/fact.thread": _V2_SET_THREAD,
            "b/sales.yaml": _V2_SALES_WEAVE,
            "b/main.loom": _V2_LOOM_WITH_SET,
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate(args)
    weave_issues = [i for i in data["issues"] if i["file"] == "b/sales.yaml"]
    assert [i["severity"] for i in weave_issues] == ["warning"]
    assert "b/fact.thread" not in _issue_files(data, "error")


def test_validate_plan_checks_key_on_declared_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Plan checks run for documents declaring weave or loom, whatever their name."""
    project = _make_project(
        tmp_path,
        {
            "staging/stg.thread": _V2_THREAD,
            "flows/staging.yaml": _V2_WEAVE,
            "flows/daily.yaml": _V2_LOOM.replace("staging.weave", "flows/staging.yaml"),
        },
    )
    checked: list[str] = []

    def spy(
        path: Path, *, project_root: Path | None = None, params: object = None
    ) -> tuple[list[ValidationIssue], frozenset[str]]:
        checked.append(path.relative_to(project).as_posix())
        # The loom's tree holds the thread, so it isn't checked on its own.
        return [], frozenset({"staging/stg.thread"})

    monkeypatch.setattr("weevr_cli.commands.validate.check_resolved_tree", spy)
    monkeypatch.setattr("weevr_cli.commands.validate.check_file", lambda *a, **k: FileCheck([], {}))
    monkeypatch.chdir(project)
    _json_validate([])
    assert checked == ["flows/daily.yaml", "flows/staging.yaml"]
    checked.clear()
    _json_validate(["flows/staging.yaml"])
    assert checked == ["flows/staging.yaml"]


def test_validate_ignore_filters_yaml_documents_but_explicit_path_bypasses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            **_V2_CHAIN,
            "scratch/wip.yaml": _V2_BROKEN_THREAD,
            ".weevrignore": "scratch/\n",
        },
    )
    monkeypatch.chdir(project)
    scan = _json_validate([])
    assert scan["exit_code"] == 0, scan
    assert "scratch/wip.yaml" not in _issue_files(scan)
    explicit = _json_validate(["scratch/wip.yaml"])
    assert explicit["exit_code"] == 1
    assert _issue_files(explicit, "error") == {"scratch/wip.yaml"}


def test_validate_fresh_example_project_has_no_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert runner.invoke(app, ["init", "demo", "--examples"]).exit_code == 0
    monkeypatch.chdir(tmp_path / "demo.weevr")

    result = runner.invoke(app, ["--json", "validate"])

    data = json.loads(result.output)
    assert result.exit_code == 0
    assert (data["errors"], data["warnings"]) == (0, 0)
    assert data["issues"] == []


def test_validate_every_issue_has_a_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _make_project(
        tmp_path,
        {
            "b/fact.thread": _SET_THREAD,
            "b/sales.weave": _PLAIN_WEAVE,
            "b/main.loom": _LOOM_WITH_SET,
            "b/unused.thread": _SET_THREAD,
            "bad.thread": 'config_version: "2.0"\nsources: {}\n',
        },
    )
    (project / "bin.thread").write_bytes(b"\xff\xfe\x00bad")
    monkeypatch.chdir(project)
    data = _json_validate([])
    codes = {i["code"] for i in data["issues"]}
    assert all(i["code"] for i in data["issues"])
    assert {"CLI101", "CLI102", "C101", "C003"} <= codes


def test_validate_reports_every_broken_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two files broken in different ways: neither problem hides the other."""
    project = _make_project(
        tmp_path,
        {
            "a.thread": 'config_version: "2.0"\nsources: {}\n',
            "b.thread": _THREAD.replace("target:", "target: {mapping_mode: wrong}\nunused:"),
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate([])
    found = {(i["file"], i["code"]) for i in data["issues"] if i["severity"] == "error"}
    assert {("a.thread", "C101"), ("b.thread", "C103")} <= found


def test_validate_text_output_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _make_project(
        tmp_path,
        {
            "bad.thread": 'config_version: "2.0"\nsources:\n  raw: {type: csv}\n',
            "p.thread": _PARAM_THREAD,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 1
    lines = result.output.splitlines()
    assert "bad.thread" in lines
    assert any(re.fullmatch(r"\s+\d+:\d+\s+error\s+C101 missing-field\s+.+", ln) for ln in lines)
    assert any(
        re.fullmatch(r"\s+\d+:\d+\s+warning\s+P101 missing-required-parameter\s+.+", ln)
        for ln in lines
    )
    assert any(re.fullmatch(r"\s+hint: .+", ln) for ln in lines)
    assert "Severity" not in result.output  # no table header


def test_validate_text_output_unknown_position(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD,
            "staging/unused.thread": _THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert any(
        re.fullmatch(r"\s+-:-\s+warning\s+CLI101 orphaned-file\s+.+", ln)
        for ln in result.output.splitlines()
    )


def test_validate_text_output_prints_brackets_literally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"[bold]x.thread": 'config_version: "2.0"\nsources: {}\n'})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert "[bold]x.thread" in result.output


def test_validate_text_output_prints_message_and_hint_literally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"a.thread": _THREAD})
    monkeypatch.chdir(project)
    marked = ValidationIssue(
        "error", "bad [red]value[/red]", "a.thread", code="C103", name="invalid-value",
        hint="use [bold]auto[/bold]",
    )  # fmt: skip
    monkeypatch.setattr(validate_cmd, "check_file", lambda *a, **k: FileCheck([marked], None))
    result = runner.invoke(app, ["validate", "a.thread"])
    assert "bad [red]value[/red]" in result.output
    assert "hint: use [bold]auto[/bold]" in result.output


def test_thread_load_warning_reported_once_on_thread_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inclusive_append = (
        "load: {mode: incremental_watermark, watermark_column: ts, watermark_type: timestamp,"
        " watermark_inclusive: true}\n"
        "write: {mode: append}\n"
    )
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _THREAD + inclusive_append,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    issues = [(i["code"], i["file"]) for i in json.loads(result.output)["issues"]]
    assert issues == [("C484", "staging/stg_customers.thread")]


def _required_param(name: str, type_: str = "string") -> str:
    return f'  {name}: {{name: {name}, type: "{type_}", required: true}}\n'


def _project_with_required_params(tmp_path: Path) -> Path:
    """Two required project params, a bare reference, and a weave with unordered writers."""
    project = _make_project(
        tmp_path,
        {
            "s/bare.thread": 'config_version: "2.0"\n'
            'sources: {main: {type: delta, alias: "silver.${x}"}}\n'
            "target: {alias: silver.bare}\n",
            "s/a.thread": 'config_version: "2.0"\n'
            "sources: {main: {type: delta, alias: silver.one}}\n"
            "target: {alias: silver.same}\n",
            "s/b.thread": 'config_version: "2.0"\n'
            "sources: {main: {type: delta, alias: silver.two}}\n"
            "target: {alias: silver.same}\n",
            "w.weave": 'config_version: "2.0"\nthreads:\n  - ref: s/a.thread\n  - ref: s/b.thread\n'
            "  - ref: s/bare.thread\n",
            "daily.loom": 'config_version: "2.0"\nweaves:\n  - ref: w.weave\n',
        },
    )
    with (project / "weevr.yaml").open("a", encoding="utf-8") as f:
        f.write("params:\n" + _required_param("region") + _required_param("batch", "int"))
    return project


def test_required_project_params_do_not_hide_other_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project_with_required_params(tmp_path)
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    issues = json.loads(result.output)["issues"]
    found = sorted((i["severity"], i["code"], i["file"]) for i in issues)
    assert ("error", "P111", "s/bare.thread") in found
    p101 = [i for i in issues if i["code"] == "P101"]
    assert sorted((i["file"], i["location"]) for i in p101) == [
        ("weevr.yaml", "params.batch"),
        ("weevr.yaml", "params.region"),
    ]
    assert all(i["line"] is not None for i in p101)
    assert result.exit_code == 1


def test_required_project_params_alone_pass_unless_strict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project_with_required_params(tmp_path)
    (project / "s" / "bare.thread").unlink()
    (project / "s" / "b.thread").unlink()
    write_doc(project / "w.weave", 'config_version: "2.0"\nthreads:\n  - ref: s/a.thread\n')
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    codes = sorted(i["code"] for i in json.loads(result.output)["issues"])
    assert codes == ["P101", "P101"]
    assert result.exit_code == 0
    assert runner.invoke(app, ["validate", "--strict"]).exit_code == 1


def test_required_project_params_keep_plan_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project_with_required_params(tmp_path)
    write_doc(
        project / "w.weave",
        'config_version: "2.0"\nthreads:\n  - ref: s/a.thread\n  - ref: s/b.thread\n',
    )
    (project / "s" / "bare.thread").unlink()
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    found = {(i["code"], i["file"]) for i in json.loads(result.output)["issues"]}
    assert ("D102", "w.weave") in found


_TEMPLATE_THREAD = (
    'config_version: "2.0"\n'
    'sources: {main: {type: delta, alias: "silver.${param.src}"}}\n'
    "target: {alias: silver.same}\n"
)


def test_weave_with_template_thread_gets_load_warnings_and_plan_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "s/tpl.thread": _TEMPLATE_THREAD,
            "s/other.thread": 'config_version: "2.0"\n'
            "sources: {main: {type: delta, alias: silver.raw}}\n"
            "target: {alias: silver.same}\n",
            "w.weave": 'config_version: "2.0"\nthreads:\n'
            "  - ref: s/tpl.thread\n    params: {src: one, unused: x}\n"
            "  - ref: s/other.thread\n",
            "daily.loom": 'config_version: "2.0"\nweaves:\n  - ref: w.weave\n',
        },
    )
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    found = {(i["severity"], i["code"], i["file"]) for i in json.loads(result.output)["issues"]}
    assert ("warning", "P110", "s/tpl.thread") in found
    assert ("warning", "P120", "s/tpl.thread") in found
    assert ("warning", "P123", "w.weave") in found
    assert ("error", "D102", "w.weave") in found


def test_strict_makes_template_param_warnings_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"s/tpl.thread": _TEMPLATE_THREAD})
    monkeypatch.chdir(project)
    data = _json_validate(["s/tpl.thread", "--strict"])
    assert [(i["severity"], i["code"]) for i in data["issues"]] == [("error", "P110")]
    assert data["exit_code"] == 1


def test_param_values_replace_placeholders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project_with_required_params(tmp_path)
    (project / "s" / "bare.thread").unlink()
    (project / "s" / "b.thread").unlink()
    write_doc(project / "w.weave", 'config_version: "2.0"\nthreads:\n  - ref: s/a.thread\n')
    monkeypatch.chdir(project)
    result = runner.invoke(
        app, ["--json", "validate", "--param", "region=eu", "--param", "batch=7"]
    )
    assert json.loads(result.output)["issues"] == []
    assert result.exit_code == 0


def test_param_value_of_wrong_type_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project_with_required_params(tmp_path)
    monkeypatch.chdir(project)
    result = runner.invoke(
        app, ["--json", "validate", "--param", "region=eu", "--param", "batch=abc"]
    )
    codes = {(i["severity"], i["code"]) for i in json.loads(result.output)["issues"]}
    assert ("error", "P102") in codes
    assert result.exit_code == 1


def test_unused_param_is_reported_once_and_never_shows_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project_with_required_params(tmp_path)
    monkeypatch.chdir(project)
    args = ["validate", "--param", "region=eu", "--param", "batch=7"]
    args += ["--param", "typo=s3cr3t-value", "--param", "token=an0ther-s3cr3t"]
    text = runner.invoke(app, args)
    data = runner.invoke(app, ["--json", *args])
    issues = json.loads(data.output)["issues"]
    unused = sorted((i["code"], i["file"]) for i in issues if i["code"] == "CLI104")
    assert unused == [("CLI104", "weevr.yaml"), ("CLI104", "weevr.yaml")]
    assert not any(i["code"] == "P121" for i in issues)
    for output in (text.output, data.output):
        assert "s3cr3t-value" not in output
        assert "an0ther-s3cr3t" not in output
        assert "typo" in output


def test_param_without_equals_is_a_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"a.thread": _THREAD})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate", "--param", "novalue"])
    assert result.exit_code == 2


def test_unused_param_on_an_explicit_file_names_that_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"a.thread": _THREAD})
    monkeypatch.chdir(project)
    data = _json_validate(["a.thread", "--param", "nope=1"])
    assert [(i["code"], i["file"]) for i in data["issues"]] == [("CLI104", "a.thread")]


def test_deploy_has_no_param_option() -> None:
    result = runner.invoke(app, ["deploy", "--help"])
    assert "--param " not in result.output


def _issue_keys(result_output: str) -> set[tuple[str, str, str]]:
    issues = json.loads(result_output)["issues"]
    return {(i["severity"], i["code"], i["file"]) for i in issues}


@pytest.mark.parametrize(
    ("alias", "code"),
    [
        ("silver.${x}", "P111"),
        ("silver.${foo.x}", "P112"),
        ("abfss://${fabric.workspce_id}@x/Tables/t", "P112"),
    ],
)
def test_reference_namespace_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, alias: str, code: str
) -> None:
    project = _make_project(
        tmp_path,
        {
            "t.thread": 'config_version: "2.0"\n'
            f'sources: {{main: {{type: delta, alias: "{alias}"}}}}\n'
            "target: {alias: silver.t}\n"
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate(["t.thread"])
    assert [(i["severity"], i["code"], i["file"]) for i in data["issues"]] == [
        ("error", code, "t.thread")
    ]
    assert data["issues"][0]["line"] == 3


def test_fabric_reference_draws_no_unresolved_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "t.thread": 'config_version: "2.0"\n'
            "sources: {main: {type: delta, alias: silver.raw}}\n"
            'target: {path: "abfss://${fabric.workspace_id}@x/Tables/t"}\n'
        },
    )
    monkeypatch.chdir(project)
    assert _json_validate(["t.thread"])["issues"] == []


def test_strict_params_makes_undeclared_param_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "s/tpl.thread": _TEMPLATE_THREAD,
            "w.weave": 'config_version: "2.0"\nthreads:\n'
            "  - ref: s/tpl.thread\n    params: {src: one}\n",
        },
    )
    with (project / "weevr.yaml").open("a", encoding="utf-8") as f:
        f.write("strict_params: true\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate", "w.weave"])
    assert ("error", "P120", "s/tpl.thread") in _issue_keys(result.output)
    assert result.exit_code == 1


def test_renamed_project_default_is_reported_with_line_and_hint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"t.thread": _THREAD})
    with (project / "weevr.yaml").open("a", encoding="utf-8") as f:
        f.write("defaults:\n  audit_columns:\n    loaded_at: current_timestamp()\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate"])
    c112 = [i for i in json.loads(result.output)["issues"] if i["code"] == "C112"]
    assert [(i["severity"], i["file"]) for i in c112] == [("error", "weevr.yaml")]
    assert c112[0]["line"] is not None
    assert c112[0]["hint"]


def test_chained_thread_repeating_audit_columns_is_warned_on_its_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "s/a.thread": 'config_version: "2.0"\n'
            "sources: {main: {type: delta, alias: bronze.raw}}\n"
            "target: {alias: silver.a}\n",
            "s/b.thread": 'config_version: "2.0"\n'
            "sources: {main: {type: delta, alias: silver.a}}\n"
            "target: {alias: silver.b}\n",
            "w.weave": 'config_version: "2.0"\nthreads:\n'
            "  - ref: s/a.thread\n  - ref: s/b.thread\n",
        },
    )
    with (project / "weevr.yaml").open("a", encoding="utf-8") as f:
        f.write("defaults:\n  target:\n    audit_columns:\n      loaded_at: current_timestamp()\n")
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate", "w.weave"])
    assert ("warning", "R150", "s/b.thread") in _issue_keys(result.output)


def test_bad_param_value_is_masked_in_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "t.thread": 'config_version: "2.0"\n'
            "params:\n  d: {name: d, type: date, required: true}\n"
            'sources: {main: {type: delta, alias: "silver.t_${param.d}"}}\n'
            "target: {alias: silver.t}\n"
        },
    )
    monkeypatch.chdir(project)
    for value in ("SECRETDATE", "SEC\\RET", "SEC\tRET", "SEC\"it's"):
        args = ["validate", "t.thread", "--param", f"d={value}"]
        text = runner.invoke(app, args, terminal_width=200)
        data = runner.invoke(app, ["--json", *args])
        issues = json.loads(data.output)["issues"]
        assert [i["code"] for i in issues] == ["P103"]
        assert "<value>" in issues[0]["message"]
        for output in (text.output, data.output):
            assert "SEC" not in output


def test_param_is_not_called_unused_when_a_file_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {"w.weave": 'config_version: "2.0"\nthreads:\n  - ref: missing.thread\n'},
    )
    monkeypatch.chdir(project)
    data = _json_validate(["w.weave", "--param", "region=eu"])
    codes = [i["code"] for i in data["issues"]]
    assert "C301" in codes
    assert "CLI104" not in codes


# A thread-level execution block loads with weevr-core's C491 warning.
_EXECUTION_THREAD = _THREAD + "execution:\n  max_parallel_threads: 2\n"


def _load_warnings(args: list[str]) -> tuple[int, list[tuple[str, str]]]:
    """Exit code and (code, file) of each C4xx load issue from a --json validate run."""
    result = runner.invoke(app, ["--json", "validate", *args])
    data = json.loads(result.stdout)
    issues = [(i["code"], i["file"]) for i in data["issues"] if str(i["code"]).startswith("C4")]
    return result.exit_code, issues


def test_orphan_thread_reports_its_load_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "lone.thread": _EXECUTION_THREAD,
            "staging/stg_customers.thread": _EXECUTION_THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    code, issues = _load_warnings([])
    assert code == 0
    assert sorted(issues) == [("C491", "lone.thread"), ("C491", "staging/stg_customers.thread")]


def test_thread_validated_alone_reports_its_load_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"lone.thread": _EXECUTION_THREAD})
    monkeypatch.chdir(project)
    code, issues = _load_warnings(["lone.thread"])
    assert code == 0
    assert issues == [("C491", "lone.thread")]


def test_folder_run_reports_a_lone_thread_load_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"sub/lone.thread": _EXECUTION_THREAD})
    monkeypatch.chdir(project)
    _, issues = _load_warnings(["sub"])
    assert issues == [("C491", "sub/lone.thread")]


def test_thread_used_by_two_weaves_reports_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _EXECUTION_THREAD,
            "staging.weave": _WEAVE,
            "other.weave": _WEAVE,
            "daily.loom": _LOOM + "  - ref: other.weave\n",
        },
    )
    monkeypatch.chdir(project)
    _, issues = _load_warnings([])
    assert issues == [("C491", "staging/stg_customers.thread")]


def test_thread_under_a_failing_weave_reports_its_own_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = _WEAVE + "  - ref: staging/missing.thread\n"
    project = _make_project(
        tmp_path,
        {"staging/stg_customers.thread": _EXECUTION_THREAD, "staging.weave": broken},
    )
    monkeypatch.chdir(project)
    code, issues = _load_warnings([])
    assert code == 1
    assert ("C491", "staging/stg_customers.thread") in issues


def test_strict_fails_on_a_lone_thread_load_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"lone.thread": _EXECUTION_THREAD})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["--json", "validate", "--strict", "lone.thread"])
    assert result.exit_code == 1
    assert [i["code"] for i in json.loads(result.stdout)["issues"]] == ["C491"]


def test_thread_with_a_load_error_gets_no_second_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"bad.thread": _EXECUTION_THREAD + "write:\n  mode: bogus\n"})
    monkeypatch.chdir(project)
    calls: list[Path] = []
    real = validate_cmd.check_resolved

    def counting(path: Path, **kwargs: object) -> object:
        calls.append(path)
        return real(path, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(validate_cmd, "check_resolved", counting)
    code, _ = _load_warnings(["bad.thread"])
    assert code == 1
    assert calls == []


# A thread whose target writes to the session's mounted lakehouse (weevr-core R206).
_FUSE_THREAD = (
    'config_version: "2.0"\n'
    "sources:\n  raw:\n    type: csv\n    path: Files/raw.csv\n"
    "target:\n  path: /lakehouse/default/Tables/raw\n"
)


def _info_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project whose only issue is reported as info (R206, mapped to info for the test)."""
    monkeypatch.setitem(validate_engine.SEVERITY_OVERRIDES, "R206", "info")
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _FUSE_THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    return project


def test_info_issue_passes_and_is_counted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _info_project(tmp_path, monkeypatch)
    data = _json_validate([])
    assert data["exit_code"] == 0
    assert data["valid"] is True
    assert (data["errors"], data["warnings"], data["info"]) == (0, 0, 1)
    assert [(i["severity"], i["code"]) for i in data["issues"]] == [("info", "R206")]


def test_strict_does_not_fail_on_info(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _info_project(tmp_path, monkeypatch)
    result = runner.invoke(app, ["--json", "validate", "--strict"])
    data = json.loads(result.stdout)
    assert result.exit_code == 0
    assert [i["severity"] for i in data["issues"]] == ["info"]


def test_info_issue_text_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _info_project(tmp_path, monkeypatch)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert re.search(r"info\s+R206", result.output)
    assert result.output.rstrip().endswith("0 errors, 0 warnings, 1 info")


def test_summary_has_no_info_count_without_info(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"lone.thread": _THREAD})
    monkeypatch.chdir(project)
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert "info" not in result.output.rstrip().splitlines()[-1]


def _codes(args: list[str]) -> tuple[int, list[tuple[str, str, str]]]:
    """Exit code and (severity, code, file) of each R2xx issue from a --json validate run."""
    result = runner.invoke(app, ["--json", "validate", *args])
    data = json.loads(result.stdout)
    issues = [
        (i["severity"], i["code"], i["file"])
        for i in data["issues"]
        if str(i["code"]).startswith("R2")
    ]
    return result.exit_code, issues


def test_orphan_thread_reports_a_mount_path_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"lone.thread": _FUSE_THREAD})
    monkeypatch.chdir(project)
    assert _codes([]) == (0, [("warning", "R206", "lone.thread")])


def test_thread_validated_alone_reports_a_mount_path_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(tmp_path, {"lone.thread": _FUSE_THREAD})
    monkeypatch.chdir(project)
    assert _codes(["lone.thread"]) == (0, [("warning", "R206", "lone.thread")])


def test_thread_under_a_weave_reports_a_mount_path_write_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {"staging/stg_customers.thread": _FUSE_THREAD, "staging.weave": _WEAVE},
    )
    monkeypatch.chdir(project)
    _, issues = _codes([])
    assert issues == [("warning", "R206", "staging/stg_customers.thread")]


_CONNECTION_THREAD = (
    'config_version: "2.0"\n'
    "sources:\n  raw:\n    type: delta\n    connection: bronze\n    table: raw\n"
    "target:\n  table: out\n"
)
_CONNECTION_WEAVE = (
    'config_version: "2.0"\n'
    "connections:\n  bronze:\n    type: onelake\n    workspace: ws\n    lakehouse: lh\n"
    "threads:\n  - ref: staging/stg_customers.thread\n"
)


def test_lone_thread_does_not_report_a_connection_its_weave_declares(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {"staging/stg_customers.thread": _CONNECTION_THREAD, "staging.weave": _CONNECTION_WEAVE},
    )
    monkeypatch.chdir(project)
    assert _codes(["staging/stg_customers.thread"]) == (0, [])
    assert _codes([]) == (0, [])


_UNDECLARED_THREAD = _CONNECTION_THREAD.replace("connection: bronze", "connection: nope")
_MIXED_WEAVE = _CONNECTION_WEAVE.replace(
    "workspace: ws", "workspace: 11111111-1111-1111-1111-111111111111"
)


@pytest.mark.parametrize(
    "args", [pytest.param(["staging.weave"], id="weave"), pytest.param([], id="project-scan")]
)
def test_undeclared_connection_fails_on_the_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    project = _make_project(
        tmp_path,
        {"staging/stg_customers.thread": _UNDECLARED_THREAD, "staging.weave": _CONNECTION_WEAVE},
    )
    monkeypatch.chdir(project)
    code, issues = _codes(args)
    assert code == 1
    assert set(issues) == {("error", "R201", "staging/stg_customers.thread")}


def test_undeclared_connection_fails_under_a_loom(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _UNDECLARED_THREAD,
            "staging.weave": _CONNECTION_WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    code, issues = _codes(["daily.loom"])
    assert code == 1
    assert set(issues) == {("error", "R201", "staging/stg_customers.thread")}


def test_connection_mixing_a_guid_and_a_name_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {"staging/stg_customers.thread": _CONNECTION_THREAD, "staging.weave": _MIXED_WEAVE},
    )
    monkeypatch.chdir(project)
    code, issues = _codes(["staging.weave"])
    assert code == 1
    assert issues == [("error", "R207", "staging/stg_customers.thread")]


def test_weave_over_a_mount_path_write_passes_with_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {"staging/stg_customers.thread": _FUSE_THREAD, "staging.weave": _WEAVE},
    )
    monkeypatch.chdir(project)
    assert _codes(["staging.weave"]) == (0, [("warning", "R206", "staging/stg_customers.thread")])


_TABLE_THREAD = (
    'config_version: "2.0"\n'
    "sources:\n  raw:\n    type: delta\n    table: bronze_raw\n"
    "target:\n  table: silver_raw\n"
)


def test_table_only_project_validates_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "staging/stg_customers.thread": _TABLE_THREAD,
            "staging.weave": _WEAVE,
            "daily.loom": _LOOM,
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert (data["exit_code"], data["issues"]) == (0, [])


def _by_code(data: dict, *codes: str) -> list[tuple[str, str, str, bool]]:
    """(severity, code, file, has a line) of each issue with one of ``codes``, sorted."""
    return sorted(
        (i["severity"], i["code"], i["file"], i["line"] is not None)
        for i in data["issues"]
        if i["code"] in codes
    )


def _thread_with(name: str, extra: str) -> str:
    return _TABLE_THREAD.replace("silver_raw", name) + extra


_TWO_THREAD_WEAVE = 'config_version: "2.0"\nthreads:\n  - ref: s/a.thread\n  - ref: s/b.thread\n'


def test_telemetry_settings_below_the_run_root_warn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "s/a.thread": _thread_with("a", "telemetry:\n  level: debug\n"),
            "s/b.thread": _thread_with("b", "telemetry:\n  sinks:\n    out:\n      type: stdout\n"),
            "w.weave": _TWO_THREAD_WEAVE + "telemetry:\n  redact: false\n",
            "l.loom": 'config_version: "2.0"\nweaves:\n  - ref: w.weave\n',
        },
    )
    monkeypatch.chdir(project)
    data = _json_validate([])
    assert data["exit_code"] == 0
    assert _by_code(data, "C494") == [
        ("warning", "C494", "s/a.thread", False),
        ("warning", "C494", "s/b.thread", False),
        ("warning", "C494", "w.weave", False),
    ]


def test_telemetry_level_on_a_thread_run_alone_is_fine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _make_project(
        tmp_path,
        {
            "s/a.thread": _thread_with("a", "telemetry:\n  level: debug\n"),
            "s/b.thread": _thread_with("b", ""),
            "w.weave": _TWO_THREAD_WEAVE,
        },
    )
    monkeypatch.chdir(project)
    assert _by_code(_json_validate(["s/a.thread"]), "C494") == []


_SINK_LOOM = (
    'config_version: "2.0"\n'
    "telemetry:\n"
    "  sinks:\n"
    "    kusto:\n"
    "      type: eventhouse\n"
    "      uri: https://x.kusto.fabric.microsoft.com\n"
    "      database: logs\n"
    "    otel:\n"
    "      type: otlp\n"
    "      endpoint: https://otel.example:4318\n"
    "weaves:\n  - ref: staging.weave\n"
)


def _sink_project(tmp_path: Path, loom: str) -> Path:
    return _make_project(
        tmp_path,
        {"staging/stg_customers.thread": _TABLE_THREAD, "staging.weave": _WEAVE, "l.loom": loom},
    )


def test_eventhouse_and_otlp_sinks_validate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(_sink_project(tmp_path, _SINK_LOOM))
    data = _json_validate(["l.loom"])
    assert (data["exit_code"], data["issues"]) == (0, [])


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param("uri: https://", "uri: http://", id="http-uri"),
        pytest.param(
            "      database: logs\n",
            '      database: logs\n      records_table: "bad table!"\n',
            id="bad-table-name",
        ),
    ],
)
def test_bad_eventhouse_sink_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: str, new: str
) -> None:
    monkeypatch.chdir(_sink_project(tmp_path, _SINK_LOOM.replace(old, new)))
    data = _json_validate(["l.loom"])
    assert data["exit_code"] == 1
    assert _by_code(data, "C105") == [("error", "C105", "l.loom", True)]


def test_renamed_execution_keys_fail(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _make_project(
        tmp_path, {"t.thread": _thread_with("t", "execution:\n  log_level: debug\n  trace: true\n")}
    )
    monkeypatch.chdir(project)
    data = _json_validate(["t.thread"])
    assert data["exit_code"] == 1
    assert _by_code(data, "C112") == [
        ("error", "C112", "t.thread", True),
        ("error", "C112", "t.thread", True),
    ]


@pytest.mark.parametrize(
    "args", [pytest.param([], id="project-scan"), pytest.param(["s/a.thread"], id="thread")]
)
def test_inherited_default_error_is_reported_once_where_declared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    project = _make_project(
        tmp_path,
        {
            "s/a.thread": _thread_with("a", ""),
            "s/b.thread": _thread_with("b", ""),
            "w.weave": _TWO_THREAD_WEAVE,
        },
    )
    with (project / "weevr.yaml").open("a") as f:
        f.write("defaults:\n  target:\n    audit_columns:\n      loaded_at: 5\n")
    monkeypatch.chdir(project)
    data = _json_validate(args)
    assert data["exit_code"] == 1
    errors = [
        (i["code"], i["file"], i["line"] is not None)
        for i in data["issues"]
        if i["severity"] == "error"
    ]
    assert errors == [("C102", "weevr.yaml", True)]
