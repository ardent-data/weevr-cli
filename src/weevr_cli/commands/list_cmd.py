"""Implementation of the weevr list command."""

from __future__ import annotations

from pathlib import Path

from weevr_cli.ignore import (
    deploy_ignore_deprecation_message,
    has_deploy_ignore,
    load_combined_ignore,
)
from weevr_cli.listing.dag import DagError, build_weave_plans, render_dag, render_dag_json
from weevr_cli.listing.graph import build_dependency_graph
from weevr_cli.listing.params import build_param_rows, render_params, render_params_json
from weevr_cli.listing.table import render_table, render_table_json
from weevr_cli.listing.tree import render_tree, render_tree_json
from weevr_cli.output import print_error, print_json
from weevr_cli.state import AppState
from weevr_cli.validation.engine import silence_weevr_logging


def run_list(*, format: str, project_root: Path, state: AppState) -> None:
    """Execute the list command.

    Args:
        format: Output format — "tree", "table", "dag", or "params".
        project_root: The project root (the folder holding weevr.yaml).
        state: Application state.

    Raises:
        SystemExit: On errors.
    """
    if has_deploy_ignore(project_root) and not state.json_mode:
        state.console.print(f"[yellow]{deploy_ignore_deprecation_message()}[/yellow]")
    ignore_spec = load_combined_ignore(project_root, include_deploy=False)
    graph = build_dependency_graph(project_root, ignore_spec=ignore_spec)

    if len(graph.nodes) == 0:
        if state.json_mode:
            print_json({"error": "No weevr files found in project", "code": "no_files_found"})
        else:
            state.console.print("No weevr files found in project.")
        return

    if format == "tree":
        if state.json_mode:
            print_json(render_tree_json(graph))
        else:
            render_tree(graph, state.console)
    elif format == "table":
        if state.json_mode:
            print_json(render_table_json(graph))
        else:
            render_table(graph, state.console)
    elif format == "dag":
        silence_weevr_logging()
        try:
            plans = build_weave_plans(project_root, graph)
        except DagError as exc:
            print_error(
                f"Cannot build execution plan — {exc}",
                "plan_failed",
                json_mode=state.json_mode,
                console=state.console,
            )
            raise SystemExit(1) from exc
        if state.json_mode:
            print_json(render_dag_json(plans))
        else:
            render_dag(plans, state.console)
    elif format == "params":
        silence_weevr_logging()
        documents = [(node.path, node.file_type) for node in graph.nodes.values()]
        rows = build_param_rows(project_root, documents)
        if state.json_mode:
            print_json(render_params_json(rows))
        else:
            render_params(rows, state.console)
    else:
        print_error(
            f"Unknown format: {format}. Valid options are 'tree', 'table', 'dag', or 'params'.",
            "invalid_format",
            json_mode=state.json_mode,
            console=state.console,
        )
        raise SystemExit(1)
