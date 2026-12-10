"""Shared pytest configuration."""

from __future__ import annotations

import pytest

# Tests that fail on weevr-core 2.x until weevr-cli is adapted to its API (#70):
# v1 documents are rejected, results gained a document envelope, and errors
# carry diagnostic codes. They are strict xfails, so a test that starts
# passing fails the run: remove it from this list in the change that fixes it.
WEEVR_CORE_2_PENDING: frozenset[str] = frozenset(
    {
        "tests/test_cli.py::test_validate_end_to_end",
        "tests/test_deploy_cmd.py::TestDeployValidationGate::test_validation_warning_does_not_block_deploy",
        "tests/test_listing/test_dag.py::test_build_weave_plans_groups_and_dependencies",
        "tests/test_listing/test_dag.py::test_dot_slash_loom_ref_does_not_duplicate_weave",
        "tests/test_listing/test_dag.py::test_list_dag_command",
        "tests/test_listing/test_dag.py::test_loom_inline_weave_is_listed_under_loom",
        "tests/test_listing/test_dag.py::test_render_dag_json",
        "tests/test_listing/test_dag.py::test_render_dag_rich",
        "tests/test_listing/test_dag.py::test_unloadable_loom_raises_dag_error",
        "tests/test_templates.py::test_example_files_load_with_weevr_core",
        "tests/test_templates.py::test_template_loads_with_weevr_core[loom]",
        "tests/test_templates.py::test_template_loads_with_weevr_core[thread]",
        "tests/test_templates.py::test_template_loads_with_weevr_core[warp]",
        "tests/test_templates.py::test_template_loads_with_weevr_core[weave]",
        "tests/test_validate.py::test_validate_broken_child_reported_once_on_thread",
        "tests/test_validate.py::test_validate_broken_ref_reported_on_weave",
        "tests/test_validate.py::test_validate_continues_past_unloadable_files",
        "tests/test_validate.py::test_validate_directory_path",
        "tests/test_validate.py::test_validate_json_mode_suppresses_deprecation_warning",
        "tests/test_validate.py::test_validate_json_output",
        "tests/test_validate.py::test_validate_load_warnings_become_issues_not_log_lines",
        "tests/test_validate.py::test_validate_loom_supplied_column_set_warns_on_weave[project-scan]",
        "tests/test_validate.py::test_validate_loom_supplied_column_set_warns_on_weave[weave]",
        "tests/test_validate.py::test_validate_looms_not_orphans",
        "tests/test_validate.py::test_validate_missing_param_is_warning",
        "tests/test_validate.py::test_validate_names_every_supplying_loom",
        "tests/test_validate.py::test_validate_orphan_warning",
        "tests/test_validate.py::test_validate_rejects_stricter_load_rules[cdc-dedup]",
        "tests/test_validate.py::test_validate_rejects_stricter_load_rules[cdc-dimension]",
        "tests/test_validate.py::test_validate_rejects_stricter_load_rules[dimension-write-mode]",
        "tests/test_validate.py::test_validate_rejects_stricter_load_rules[foreach-in-with]",
        "tests/test_validate.py::test_validate_rejects_stricter_load_rules[target-warp-not-found]",
        "tests/test_validate.py::test_validate_rejects_stricter_load_rules[watermark-dedup-order]",
        "tests/test_validate.py::test_validate_reports_plan_errors_once",
        "tests/test_validate.py::test_validate_schema_error_has_location",
        "tests/test_validate.py::test_validate_single_file",
        "tests/test_validate.py::test_validate_single_file_no_orphans",
        "tests/test_validate.py::test_validate_skips_files_in_root_weevrignore",
        "tests/test_validate.py::test_validate_skips_files_in_weevr_ignore",
        "tests/test_validate.py::test_validate_skips_plan_checks_when_load_fails",
        "tests/test_validate.py::test_validate_targeted_weave_reports_child_errors",
        "tests/test_validate.py::test_validate_undefined_column_set_outside_project_is_error",
        "tests/test_validate.py::test_validate_undefined_column_set_without_supplying_loom_is_error[no-set]",
        "tests/test_validate.py::test_validate_undefined_column_set_without_supplying_loom_is_error[other-set]",
        "tests/test_validate.py::test_validate_undefined_column_set_without_supplying_loom_is_error[other-weave]",
        "tests/test_validate.py::test_validate_undefined_source_lookup_in_weave_is_error_on_thread",
        "tests/test_validate.py::test_validate_valid_project",
        "tests/test_validate.py::test_validate_value_error_has_no_pydantic_prefix",
        "tests/test_validate.py::test_validate_warns_on_deprecated_deploy_ignore",
        "tests/test_validate.py::test_validate_weave_scoped_column_set_passes_strict[project-scan]",
        "tests/test_validate.py::test_validate_weave_scoped_column_set_passes_strict[single-file]",
        "tests/test_validate.py::test_validate_weave_scoped_lookup_passes_strict[project-scan]",
        "tests/test_validate.py::test_validate_weave_scoped_lookup_passes_strict[single-file]",
        "tests/test_validation/test_engine.py::test_broken_ref_outside_project_adds_hint",
        "tests/test_validation/test_engine.py::test_child_thread_error_is_attributed_to_child",
        "tests/test_validation/test_engine.py::test_dimension_thread_with_write_mode_is_error_on_thread",
        "tests/test_validation/test_engine.py::test_duplicate_weave_names_in_loom_are_error_on_loom",
        "tests/test_validation/test_engine.py::test_fabric_placeholders_do_not_hide_later_errors",
        "tests/test_validation/test_engine.py::test_fabric_references_resolve_to_placeholders",
        "tests/test_validation/test_engine.py::test_hierarchy_variables_in_export_path_are_deferred",
        "tests/test_validation/test_engine.py::test_missing_declared_param_is_warning",
        "tests/test_validation/test_engine.py::test_missing_ref_is_reported_on_the_referencing_file",
        "tests/test_validation/test_engine.py::test_missing_required_field_is_error_with_location",
        "tests/test_validation/test_engine.py::test_non_utf8_file_is_an_error_not_a_crash",
        'tests/test_validation/test_engine.py::test_other_config_errors_are_errors[named.thread-config_version: "1.0"\\nname: other\\nsources: {main: {type: delta, alias: a}}\\ntarget: {alias: b}\\n-does not match filename stem]',  # noqa: E501
        'tests/test_validation/test_engine.py::test_other_config_errors_are_errors[ver.thread-config_version: "9.0"\\nsources: {main: {type: delta, alias: a}}\\ntarget: {alias: b}\\n-Unsupported thread config version]',  # noqa: E501
        "tests/test_validation/test_engine.py::test_pydantic_errors_expand_to_one_issue_each",
        "tests/test_validation/test_engine.py::test_resolve_with_undefined_lookup_is_error_on_thread",
        "tests/test_validation/test_engine.py::test_undefined_column_set_error_names_the_set",
        "tests/test_validation/test_engine.py::test_unresolved_variable_is_warning",
        "tests/test_validation/test_engine.py::test_valid_thread_has_no_issues",
        "tests/test_validation/test_engine.py::test_value_error_prefix_is_dropped",
        "tests/test_validation/test_resolved.py::test_load_resolved_returns_typed_threads_with_fabric_placeholders",
        "tests/test_validation/test_semantic.py::test_dependency_cycle_is_error",
        "tests/test_validation/test_semantic.py::test_inline_thread_issue_goes_on_weave_file",
        "tests/test_validation/test_semantic.py::test_loom_attributes_plan_issue_to_weave_file",
        "tests/test_validation/test_semantic.py::test_same_target_writers_without_order_is_error",
        "tests/test_validation/test_semantic.py::test_thread_scoped_execution_is_warning",
        "tests/test_validation/test_semantic.py::test_watermark_with_overwrite_is_error_on_thread_file",
    }
)


def _is_full_run(config: pytest.Config) -> bool:
    """Whether this run collects the whole suite, unfiltered."""
    option = config.option
    return (
        config.args == config.getini("testpaths")
        and not option.keyword
        and not option.markexpr
        and not option.deselect
        and not option.lf
        and not option.ignore
        and not option.ignore_glob
        and not option.stepwise
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Mark the tests in WEEVR_CORE_2_PENDING as strict expected failures.

    On a full run, an entry that matches no collected test (renamed or
    deleted) is an error, so the list can't silently go stale.
    """
    marker = pytest.mark.xfail(strict=True, reason="weevr-core 2.x API (#70)")
    collected = set()
    for item in items:
        collected.add(item.nodeid)
        if item.nodeid in WEEVR_CORE_2_PENDING:
            item.add_marker(marker)
    if _is_full_run(config):
        stale = sorted(WEEVR_CORE_2_PENDING - collected)
        if stale:
            raise pytest.UsageError(
                "WEEVR_CORE_2_PENDING names tests that don't exist: " + ", ".join(stale)
            )
