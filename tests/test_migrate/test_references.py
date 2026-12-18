"""Tests for migration rules 6, 7, 9 and 10: bare references get a namespace."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from weevr_cli.migrate.detect import Parsed
from weevr_cli.migrate.document import DocumentResult, migrate_document
from weevr_cli.migrate.lines import Text
from weevr_cli.migrate.project import plan_migration
from weevr_cli.migrate.references import Classifier, rewrite_string
from weevr_cli.migrate.report import report_json
from weevr_cli.migrate.scope import ProjectContext, build_context

FIXTURES = Path(__file__).parent.parent / "fixtures" / "migration"
_HEAD = 'config_version: "1.0"\n'
_KIND = 'kind: thread\nconfig_version: "2.0"\n'


def _context(files: dict[str, str]) -> ProjectContext:
    return build_context({path: Parsed.of(Text.parse(raw)) for path, raw in files.items()})


def _migrate(body: str, context: ProjectContext | None = None) -> DocumentResult:
    return migrate_document("t.thread", _HEAD + body, context)


def _out(body: str, context: ProjectContext | None = None) -> str:
    result = _migrate(body, context)
    assert result.status == "migrated", result.issues
    assert result.output is not None
    return result.output[len(_KIND) :]


# --- classifying one string ---


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("${x}", "${param.x}"),
        ("${region}", "${param.region}"),
        ("${workspace_id}", "${fabric.workspace_id}"),
        ("${lakehouse_id}-${workspace_name}", "${fabric.lakehouse_id}-${fabric.workspace_name}"),
        ("${workspace_id.a}", "${param.workspace_id.a}"),
        ("${env:-dev}", "${param.env:-dev}"),
        ("${env:- a b }", "${param.env:- a b }"),
        ("${x:-${y}}", "${param.x:-${y}}"),
        ("${a.b.c}", "${param.a.b.c}"),
        ("${param.x} ${fabric.y} ${var.z} ${run.id}", "${param.x} ${fabric.y} ${var.z} ${run.id}"),
        ("${thread.name}/${weave.name}/${loom.name}", "${thread.name}/${weave.name}/${loom.name}"),
        ("$x ${} ${a:b} {x}", "$x ${} ${a:b} {x}"),
    ],
)
def test_rewrite_string(before: str, after: str) -> None:
    classifier = Classifier(params=frozenset({"region"}))
    assert rewrite_string(before, classifier)[0] == after


def test_rewrite_string_reports_rules() -> None:
    classifier = Classifier(params=frozenset({"region"}))
    _, found = rewrite_string("${region}${workspace_id}${x.y}", classifier)
    assert [(r.old, r.new, r.rule, r.dotted, r.fallback) for r in found] == [
        ("${region}", "${param.region}", 7, False, False),
        ("${workspace_id}", "${fabric.workspace_id}", 9, False, False),
        ("${x.y}", "${param.x.y}", 10, True, True),
    ]


def test_a_declared_fabric_key_is_a_param() -> None:
    classifier = Classifier(params=frozenset({"workspace_id"}))
    assert rewrite_string("${workspace_id}", classifier)[0] == "${param.workspace_id}"


def test_dotted_names_classify_by_first_segment() -> None:
    classifier = Classifier(params=frozenset({"storage"}))
    _, (found,) = rewrite_string("${storage.container}", classifier)
    assert (found.new, found.rule, found.dotted, found.fallback) == (
        "${param.storage.container}",
        7,
        True,
        False,
    )


# --- editing a document ---


def test_every_scalar_style_is_rewritten() -> None:
    body = (
        "plain: a_${x}\n"
        'double: "b_${x}"\n'
        "single: 'c_${x}'\n"
        "block: |\n"
        "  line ${x}\n"
        "  # not a comment: ${x}\n"
        "folded: >-\n"
        "  ${x}\n"
        "list:\n"
        "  - ${x:-d}\n"
        "flow: {a: '${x}', b: \"${y}\"}\n"
    )
    assert _out(body) == body.replace("${x", "${param.x").replace("${y", "${param.y")


def test_comments_are_never_edited() -> None:
    body = "# ${x} in a comment\na: ${x}  # and ${x} here\n"
    assert _out(body) == "# ${x} in a comment\na: ${param.x}  # and ${x} here\n"


def test_multiline_plain_scalar_is_rewritten_on_each_line() -> None:
    body = "sql: select ${a}\n  from ${b}\n"
    assert _out(body) == "sql: select ${param.a}\n  from ${param.b}\n"


def test_reference_split_across_lines_leaves_the_document() -> None:
    result = _migrate('a: "${x:-one\n  two}"\n')
    assert result.status == "left_v1"
    assert "split" in result.issues[0].message


def test_reference_in_a_key_leaves_the_document() -> None:
    result = _migrate("columns:\n  ${x}: 1\n")
    assert result.status == "left_v1"
    assert [i.code for i in result.issues] == ["CLI201"]
    assert "mapping key" in result.issues[0].message
    assert result.issues[0].line == 3


def test_namespaced_reference_in_a_key_is_fine() -> None:
    assert _out("columns:\n  ${param.x}: 1\n") == "columns:\n  ${param.x}: 1\n"


def test_rewrites_are_listed_with_lines() -> None:
    result = _migrate("a: ${workspace_id}\nb:\n  - x${y}${y}\n")
    assert [(r.file, r.line, r.old, r.new, r.rule) for r in result.rewrites] == [
        ("t.thread", 2, "${workspace_id}", "${fabric.workspace_id}", 9),
        ("t.thread", 4, "${y}", "${param.y}", 10),
        ("t.thread", 4, "${y}", "${param.y}", 10),
    ]
    assert result.rules == (1, 2, 9, 10)
    assert [(i.code, i.line) for i in result.issues] == [("CLI202", 4), ("CLI202", 4)]


def test_aliases_are_rewritten_once_in_the_text() -> None:
    body = "a: &v ${x}\nb: *v\n"
    assert _out(body) == "a: &v ${param.x}\nb: *v\n"


def test_own_and_inline_params_are_declared() -> None:
    raw = (
        'config_version: "1.0"\n'
        "params:\n  a: {name: a}\n"
        "weaves:\n"
        "  - name: w\n"
        "    params:\n      b: {name: b}\n"
        "    threads:\n"
        "      - name: t\n"
        "        params:\n          c: {name: c}\n"
        "        target: {alias: '${a}${b}${c}${d}'}\n"
    )
    result = migrate_document("l.loom", raw)
    assert [(r.old, r.rule) for r in result.rewrites] == [
        ("${a}", 7),
        ("${b}", 7),
        ("${c}", 7),
        ("${d}", 10),
    ]


# --- the scope chain ---


_LOOM = 'config_version: "1.0"\nweaves:\n  - a\n  - ref: b.weave\n'


def test_chain_follows_refs_and_names_level_by_level() -> None:
    context = _context(
        {
            "l.loom": _LOOM,
            "z.loom": 'config_version: "1.0"\nweaves:\n  - {ref: a.weave}\n',
            "a.weave": 'config_version: "1.0"\nthreads:\n  - ref: t/x.thread\n',
            "b.weave": 'config_version: "1.0"\nthreads:\n  - ref: ./t/x.thread\n',
            "t/x.thread": 'config_version: "1.0"\n',
        }
    )
    assert context.chain("t/x.thread") == ["t/x.thread", "a.weave", "b.weave", "l.loom", "z.loom"]
    assert context.chain("l.loom") == ["l.loom"]


def test_inline_weave_threads_have_the_loom_as_parent() -> None:
    loom = 'config_version: "1.0"\nweaves:\n  - name: w\n    threads:\n      - ref: x.thread\n'
    context = _context({"l.loom": loom, "x.thread": 'config_version: "1.0"\n'})
    assert context.chain("x.thread") == ["x.thread", "l.loom"]


def test_a_cycle_ends_at_the_first_revisit() -> None:
    context = _context(
        {
            "a.weave": 'config_version: "1.0"\nthreads:\n  - ref: b.weave\n',
            "b.weave": 'config_version: "1.0"\nthreads:\n  - ref: a.weave\n',
        }
    )
    assert context.chain("a.weave") == ["a.weave", "b.weave"]


def test_params_come_from_any_document_in_the_chain() -> None:
    files = {
        "l.loom": 'config_version: "1.0"\nparams:\n  env: {name: env}\nweaves:\n  - w\n',
        "w.weave": 'config_version: "1.0"\nthreads:\n  - ref: x.thread\n',
        "other.weave": 'config_version: "1.0"\nparams:\n  tier: {name: tier}\n',
        "x.thread": 'config_version: "1.0"\nalias: ${env}_${tier}\n',
    }
    context = _context(files)
    result = migrate_document("x.thread", files["x.thread"], context)
    assert [(r.old, r.rule) for r in result.rewrites] == [("${env}", 7), ("${tier}", 10)]


def test_project_report_lists_rewrites(tmp_path: Path) -> None:
    root = tmp_path / "vars.weevr"
    shutil.copytree(FIXTURES / "v1" / "vars.weevr", root)
    migration = plan_migration(root, project_id="7c1e5a52-3b8f-4d2a-9e61-0f4b8d2c9a17")
    golden = FIXTURES / "v2" / "vars.weevr" / "threads" / "orders.thread"
    assert migration.outputs["threads/orders.thread"] == golden.read_bytes()
    data = json.loads(json.dumps(report_json(migration, written=False)))
    orders = [r for r in data["rewrites"] if r["file"] == "threads/orders.thread"]
    assert orders[0] == {
        "file": "threads/orders.thread",
        "line": 8,
        "from": "${env}",
        "to": "${param.env}",
        "rule": 10,
        "dotted": False,
        "fallback": True,
    }
    by_name = {(r["from"], r["rule"]) for r in orders}
    assert ("${region}", 7) in by_name
    assert ("${workspace_name}", 9) in by_name
    assert ("${storage.container}", 10) in by_name
    assert all(r["from"] != "${thread.name}" for r in orders)
