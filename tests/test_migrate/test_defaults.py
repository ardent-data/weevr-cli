"""Tests for migration rule 8: a referenced ``defaults:`` key becomes a param."""

from __future__ import annotations

import pytest

from weevr_cli.migrate.detect import Parsed
from weevr_cli.migrate.document import DocumentResult, migrate_document
from weevr_cli.migrate.lines import Text
from weevr_cli.migrate.scope import ProjectContext, build_context

_HEAD = 'config_version: "1.0"\n'
_KIND = 'kind: thread\nconfig_version: "2.0"\n'


def _context(files: dict[str, str]) -> ProjectContext:
    from weevr_cli.migrate.defaults import with_conversions

    documents = {path: Parsed.of(Text.parse(raw)) for path, raw in files.items()}
    return with_conversions(build_context(documents), documents)


def _migrate(body: str, path: str = "t.thread") -> DocumentResult:
    return migrate_document(path, _HEAD + body)


def _out(body: str) -> str:
    result = _migrate(body)
    assert result.status == "migrated", result.issues
    assert result.output is not None
    return result.output[len(_KIND) :]


def _spec(name: str, type_: str, default: str, indent: str = "  ", inner: str = "    ") -> str:
    return (
        f"{indent}{name}:\n{inner}name: {name}\n{inner}type: {type_}\n{inner}default: {default}\n"
    )


def test_new_params_block_takes_the_place_of_defaults() -> None:
    body = "defaults:\n  env: prod  # where\n  keep: 1\n\nalias: ${env}\n"
    assert _out(body) == (
        "params:\n"
        + _spec("env", "string", "prod  # where")
        + "\ndefaults:\n  keep: 1\n\nalias: ${param.env}\n"
    )


def test_emptied_defaults_block_is_removed() -> None:
    body = "defaults:\n  env: prod\nalias: ${env}\n"
    assert _out(body) == "params:\n" + _spec("env", "string", "prod") + "alias: ${param.env}\n"


def test_specs_follow_the_order_of_defaults() -> None:
    body = "defaults:\n  b: 1\n  a: 2\nalias: ${a}${b}\n"
    assert _out(body) == (
        "params:\n"
        + _spec("b", "int", "1")
        + _spec("a", "int", "2")
        + "alias: ${param.a}${param.b}\n"
    )


def test_existing_params_block_is_extended() -> None:
    body = (
        "params:\n"
        "    region:\n"
        "        name: region\n"
        "        # a comment inside\n"
        "        default: east\n"
        "\n"
        "defaults:\n"
        "  env: prod\n"
        "  keep: 1\n"
        "alias: ${env}-${region}\n"
    )
    assert _out(body) == (
        "params:\n"
        "    region:\n"
        "        name: region\n"
        "        # a comment inside\n"
        "        default: east\n"
        + _spec("env", "string", "prod", indent="    ", inner="      ")
        + "\n"
        "defaults:\n"
        "  keep: 1\n"
        "alias: ${param.env}-${param.region}\n"
    )


def test_indentation_follows_defaults() -> None:
    body = "defaults:\n    batch: 10\nalias: x_${batch}\n"
    assert _out(body) == (
        "params:\n"
        + _spec("batch", "int", "10", indent="    ", inner="        ")
        + "alias: x_${param.batch}\n"
    )


@pytest.mark.parametrize(
    ("value", "type_", "default"),
    [
        ("true", "bool", "true"),
        ("yes", "bool", "yes"),
        ("off", "bool", "off"),
        ("500", "int", "500"),
        ("0x1F", "int", "0x1F"),
        ("1_000", "int", "1_000"),
        ("1.5", "float", "1.5"),
        ("1.0e+3", "float", "1.0e+3"),
        ("1e3", "string", "1e3"),
        ("'quoted'", "string", "'quoted'"),
        ('"5"', "string", '"5"'),
        ("2024-01-01", "string", '"2024-01-01"'),
        ("2024-01-01 # day", "string", '"2024-01-01" # day'),
        ("[a, b]", "list[string]", "[a, b]"),
        ("[]", "list[string]", "[]"),
    ],
)
def test_type_follows_the_value(value: str, type_: str, default: str) -> None:
    body = f"defaults:\n  x: {value}\nalias: ${{x}}\n"
    assert _out(body) == "params:\n" + _spec("x", type_, default) + "alias: ${param.x}\n"


@pytest.mark.parametrize(
    "defaults",
    [
        "defaults:\n  x:\n",
        "defaults:\n  x: {a: 1}\n",
        "defaults:\n  x:\n    - a\n",
        "defaults:\n  x: [1, 2]\n",
        "defaults:\n  x: |\n    text\n",
        "defaults:\n  x: &a v\n",
        "defaults:\n  x: !!str v\n",
        "defaults: {x: v}\n",
        "params: {}\ndefaults:\n  x: v\n",
    ],
)
def test_other_keys_fall_to_rule_ten(defaults: str) -> None:
    result = _migrate(defaults + "alias: ${x}\n")
    assert result.status == "migrated", result.issues
    assert result.output is not None
    assert result.output.endswith(defaults + "alias: ${param.x}\n")
    assert [(r.rule, r.fallback) for r in result.rewrites] == [(10, True)]


def test_only_referenced_keys_convert() -> None:
    body = "defaults:\n  a: 1\n  b: 2\n"
    assert _out(body) == body


def test_a_declared_param_wins_over_defaults() -> None:
    body = "params:\n  x:\n    name: x\ndefaults:\n  x: 1\nalias: ${x}\n"
    result = _migrate(body)
    assert result.output is not None and result.output.endswith(body.replace("${x}", "${param.x}"))
    assert [r.rule for r in result.rewrites] == [7]


def test_inline_defaults_are_not_converted() -> None:
    raw = (
        'config_version: "1.0"\nthreads:\n'
        "  - name: t\n    defaults:\n      x: 1\n    target: {alias: '${x}'}\n"
    )
    result = migrate_document("w.weave", raw)
    assert result.output is not None
    assert "      x: 1\n" in result.output
    assert [r.rule for r in result.rewrites] == [10]


def test_line_endings_follow_the_defaults_line() -> None:
    result = migrate_document("t.thread", 'config_version: "1.0"\r\ndefaults:\r\n  x: 1\r\na: ${x}')
    assert result.output == (
        'kind: thread\r\nconfig_version: "2.0"\r\n'
        "params:\r\n  x:\r\n    name: x\r\n    type: int\r\n    default: 1\r\n"
        "a: ${param.x}"
    )


def test_extended_block_at_the_end_without_a_final_newline() -> None:
    raw = 'config_version: "1.0"\ndefaults:\n  x: 1\na: ${x}\nparams:\n  y:\n    name: y'
    result = migrate_document("t.thread", raw)
    assert result.output is not None
    assert result.output.endswith(
        "a: ${param.x}\nparams:\n  y:\n    name: y\n"
        "  x:\n    name: x\n    type: int\n    default: 1"
    )


def test_a_reference_lower_in_the_chain_converts_the_parent_key() -> None:
    files = {
        "l.loom": 'config_version: "1.0"\ndefaults:\n  env: prod\n  n: 1\nweaves:\n  - w\n',
        "w.weave": 'config_version: "1.0"\nthreads:\n  - ref: x.thread\n',
        "x.thread": 'config_version: "1.0"\nalias: ${env}\n',
    }
    context = _context(files)
    loom = migrate_document("l.loom", files["l.loom"], context)
    assert loom.output == (
        'kind: loom\nconfig_version: "2.0"\nparams:\n'
        + _spec("env", "string", "prod")
        + "\ndefaults:\n  n: 1\nweaves:\n  - ref: w.weave\n"
    )
    assert loom.rules == (1, 2, 4, 8)
    thread = migrate_document("x.thread", files["x.thread"], context)
    assert [(r.new, r.rule, r.fallback) for r in thread.rewrites] == [("${param.env}", 8, False)]


def test_the_nearest_defaults_key_wins() -> None:
    files = {
        "l.loom": 'config_version: "1.0"\ndefaults:\n  env: prod\nweaves:\n  - w\n',
        "w.weave": 'config_version: "1.0"\ndefaults:\n  env: dev\nthreads:\n  - ref: x.thread\n',
        "x.thread": 'config_version: "1.0"\nalias: ${env.lake}\n',
    }
    context = _context(files)
    assert context.converted == {"w.weave": frozenset({"env"})}
    loom = migrate_document("l.loom", files["l.loom"], context)
    assert loom.output is not None and "  env: prod\n" in loom.output


def test_a_nearer_unconvertible_key_shadows_a_farther_one() -> None:
    files = {
        "l.loom": 'config_version: "1.0"\ndefaults:\n  env: prod\nweaves:\n  - w\n',
        "w.weave": 'config_version: "1.0"\ndefaults:\n  env: {a: 1}\nthreads:\n  - ref: x.thread\n',
        "x.thread": 'config_version: "1.0"\nalias: ${env}\n',
    }
    context = _context(files)
    assert context.converted == {}
    thread = migrate_document("x.thread", files["x.thread"], context)
    assert [r.rule for r in thread.rewrites] == [10]


def test_a_converted_value_keeps_its_rewritten_reference() -> None:
    body = 'defaults:\n  path: "${root}/x"\n  root: r\nalias: ${path}\n'
    assert _out(body) == (
        "params:\n"
        + _spec("path", "string", '"${param.root}/x"')
        + _spec("root", "string", "r")
        + "alias: ${param.path}\n"
    )
