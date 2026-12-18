"""Tests for params with no value at validate time: placeholders and the retry."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from weevr.diagnostics import diagnostic as make_diagnostic
from weevr.errors import ConfigError

from tests.helpers import write_doc, write_weevr_yaml
from weevr_cli.validation import engine, params
from weevr_cli.validation.engine import check_file
from weevr_cli.validation.params import mask_values, pointer_position
from weevr_cli.validation.results import ValidationIssue

_TYPES = {
    "string": "x",
    "int": "1",
    "float": "1.5",
    "bool": "true",
    "date": "2024-01-31",
    "timestamp": "2024-01-31T00:00:00",
    "list[string]": "[a]",
}


def _project(root: Path, params: str = "") -> Path:
    write_weevr_yaml(root)
    if params:
        with (root / "weevr.yaml").open("a", encoding="utf-8") as f:
            f.write("params:\n" + params)
    return root


def _required(name: str, type_: str = "string") -> str:
    return f'  {name}: {{name: {name}, type: "{type_}", required: true}}\n'


def _codes(issues: list[ValidationIssue]) -> list[tuple[str, str | None, str, str | None]]:
    return [(i.severity, i.code, i.file, i.location) for i in issues]


@pytest.mark.parametrize("type_", sorted(_TYPES))
def test_placeholder_loads_for_each_type(tmp_path: Path, type_: str) -> None:
    root = _project(tmp_path, _required("p", type_))
    path = write_doc(
        root / "t.thread",
        'config_version: "2.0"\n'
        'sources: {main: {type: delta, alias: "silver.t_${param.p}"}}\n'
        'target: {path: "abfss://ws@x/Tables/t_${param.p}"}\n'
        "steps:\n"
        "  - filter: {expr: \"col = '${param.p}'\"}\n",
    )
    check = check_file(path, project_root=root)
    assert _codes(check.issues) == [("warning", "P101", "weevr.yaml", "params.p")]
    assert check.values is not None


def test_every_missing_project_param_is_reported_with_a_line(tmp_path: Path) -> None:
    root = _project(tmp_path, _required("region") + _required("batch", "int"))
    path = write_doc(
        root / "t.thread",
        'config_version: "2.0"\nsources: {main: {type: delta, alias: silver.raw}}\n'
        "target: {alias: silver.t}\n",
    )
    issues = check_file(path, project_root=root).issues
    assert sorted(_codes(issues)) == [
        ("warning", "P101", "weevr.yaml", "params.batch"),
        ("warning", "P101", "weevr.yaml", "params.region"),
    ]
    assert all(i.line is not None for i in issues)


def test_retry_gets_past_a_missing_param_to_the_real_error(tmp_path: Path) -> None:
    root = _project(tmp_path, _required("region"))
    path = write_doc(
        root / "t.thread",
        'config_version: "2.0"\nsources: {main: {type: delta, alias: "silver.${x}"}}\n'
        "target: {alias: silver.t}\n",
    )
    check = check_file(path, project_root=root)
    assert _codes(check.issues) == [
        ("warning", "P101", "weevr.yaml", "params.region"),
        ("error", "P111", "t.thread", "sources.main.alias"),
    ]
    assert check.values is None


def test_failure_with_another_error_is_not_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path, _required("region"))
    path = write_doc(root / "t.thread", 'config_version: "2.0"\n')
    calls: list[object] = []

    def fail(*args: object, **kwargs: object) -> None:
        calls.append(kwargs.get("runtime_params"))
        raise ConfigError(
            "two problems",
            diagnostics=[
                make_diagnostic("P101", "missing", pointer="/params/region"),
                make_diagnostic("C101", "missing field"),
            ],
        )

    monkeypatch.setattr(engine, "load_config", fail)
    check = check_file(path, project_root=root)
    assert len(calls) == 1
    assert [i.code for i in check.issues] == ["P101", "C101"]
    assert check.values is None


def test_pointer_position(tmp_path: Path) -> None:
    path = tmp_path / "w.weave"
    path.write_text(
        "kind: weave\n"
        "params:\n"
        "  run: {type: string}\n"
        "threads:\n"
        "  - name: inline\n"
        "    sources:\n"
        "      main: {type: delta, alias: x}\n",
        encoding="utf-8",
    )
    assert pointer_position(path, "/params/run") == (3, 3)
    assert pointer_position(path, "/threads/0/sources/main/alias") == (7, 27)
    assert pointer_position(path, "/threads/0/name") == (5, 5)
    assert pointer_position(path, "/threads/3/name") is None
    assert pointer_position(path, "/nope") is None
    assert pointer_position(tmp_path / "missing.yaml", "/a") is None


_TEMPLATE = (
    'config_version: "2.0"\n'
    'sources: {main: {type: delta, alias: "silver.${param.aa}"}}\n'
    'target: {alias: "gold.${param.bb}"}\n'
)


def test_each_undeclared_param_is_reported_at_its_reference(tmp_path: Path) -> None:
    root = _project(tmp_path)
    path = write_doc(root / "t.thread", _TEMPLATE)
    check = check_file(path, project_root=root)
    assert _codes(check.issues) == [
        ("warning", "P110", "t.thread", "sources.main.alias"),
        ("warning", "P110", "t.thread", "target.alias"),
    ]
    assert [i.line for i in check.issues] == [3, 4]
    assert check.values is not None


def test_template_thread_other_errors_are_reported(tmp_path: Path) -> None:
    root = _project(tmp_path)
    path = write_doc(root / "t.thread", _TEMPLATE + "steps:\n  - filter: {expr: \"x = '${y}'\"}\n")
    # The retry gets past the first missing value; the bare reference is a
    # real error, so checking stops there, as for any file with an error.
    codes = [i.code for i in check_file(path, project_root=root).issues]
    assert codes == ["P110", "P111"]


def test_unreadable_reference_fills_every_remaining_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path)
    path = write_doc(root / "t.thread", _TEMPLATE)
    monkeypatch.setattr(params, "_referenced_params", lambda file, pointer: set())
    check = check_file(path, project_root=root)
    assert sorted((i.code, i.file) for i in check.issues) == [
        ("P110", "t.thread"),
        ("P110", "t.thread"),
    ]
    assert check.values is not None


def test_mask_values_replaces_every_supplied_value() -> None:
    issue = ValidationIssue(
        "error", "bad 'hunter2-long' and 'abc'", "f", hint="use hunter2-long elsewhere"
    )
    (masked,) = mask_values([issue], {"a": "hunter2-long", "b": "abc", "c": "7", "d": ""})
    assert masked.message == "bad '<value>' and '<value>'"
    assert masked.hint == "use <value> elsewhere"


def test_mask_values_prefers_the_longer_overlapping_value() -> None:
    issue = ValidationIssue("error", "got 'secret-extended'", "f")
    (masked,) = mask_values([issue], {"a": "secret", "b": "secret-extended"})
    assert masked.message == "got '<value>'"


def test_mask_values_leaves_short_values_alone() -> None:
    issue = ValidationIssue("warning", "Parameter 'eu' at line 7", "f")
    assert mask_values([issue], {"a": "eu", "b": "7"}) == [issue]


def test_manifest_failure_is_logged_and_returns_none(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    root = _project(tmp_path)
    path = write_doc(root / "w.weave", 'config_version: "2.0"\nthreads:\n  - ref: missing.thread\n')
    with caplog.at_level(logging.DEBUG, logger="weevr_cli"):
        assert params.manifest_for(path, root) is None
    assert any("param manifest" in r.getMessage().lower() for r in caplog.records)


def test_manifest_bug_is_not_swallowed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _project(tmp_path)
    path = write_doc(root / "t.thread", 'config_version: "2.0"\n')

    def broken(*args: object, **kwargs: object) -> None:
        raise KeyError("bug")

    monkeypatch.setattr(params, "param_manifest", broken)
    with pytest.raises(KeyError):
        params.manifest_for(path, root)


@pytest.mark.parametrize(
    ("pointer", "tokens"),
    [
        ("", []),
        ("/", [""]),
        ("/params/run", ["params", "run"]),
        ("/a~1b/c~0d", ["a/b", "c~d"]),
        ("/x~01", ["x~1"]),
    ],
)
def test_pointer_tokens(pointer: str, tokens: list[str]) -> None:
    assert params._tokens(pointer) == tokens


def test_pointer_position_with_escaped_keys(tmp_path: Path) -> None:
    path = tmp_path / "f.yaml"
    path.write_text("top:\n  a/b: 1\n  c~d:\n    - x\n    - y\n", encoding="utf-8")
    assert pointer_position(path, "/top/a~1b") == (2, 3)
    assert pointer_position(path, "/top/c~0d/1") == (5, 7)
    assert pointer_position(path, "/top/c~0d/x") is None
    assert pointer_position(path, "/top/c~0d/2") is None
    assert pointer_position(path, "") == (1, 1)


def test_each_file_is_parsed_once_per_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path, _required("region") + _required("batch", "int"))
    path = write_doc(root / "t.thread", _TEMPLATE)
    parsed: list[str] = []
    real = params.yaml.compose

    def counting(text: str) -> object:
        parsed.append(text)
        return real(text)

    monkeypatch.setattr(params.yaml, "compose", counting)
    check = check_file(path, project_root=root, params={"region": "eu-west"})
    assert [i.code for i in check.issues].count("P101") == 1
    assert len(parsed) == len(set(parsed))
    parsed.clear()
    check_file(path, project_root=root)
    assert len(parsed) == len(set(parsed))


def test_cache_is_dropped_after_the_check(tmp_path: Path) -> None:
    root = _project(tmp_path, _required("region"))
    path = write_doc(root / "t.thread", _TEMPLATE)
    check_file(path, project_root=root)
    assert params._PARSED.get() is None


@pytest.mark.parametrize(
    "value", ["SEC\\RET", "SEC\tRET", "SECRET\n", "abc\x01def", "SEC\"it's", "naïve-sêcret"]
)
def test_mask_values_hides_escaped_forms(value: str) -> None:
    issue = ValidationIssue("error", f"repr {value!r} json {json.dumps(value)} raw {value}", "f")
    (masked,) = mask_values([issue], {"d": value})
    assert masked.message == "repr '<value>' json \"<value>\" raw <value>"
