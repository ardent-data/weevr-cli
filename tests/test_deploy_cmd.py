"""Integration tests for the deploy command (mocked OneLake)."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from tests.helpers import write_weevr_yaml
from weevr_cli.cli import app
from weevr_cli.deploy.models import RemoteFile

runner = CliRunner()

VALID_UUID_1 = "11111111-1111-1111-1111-111111111111"
VALID_UUID_2 = "22222222-2222-2222-2222-222222222222"


def _setup_project(
    tmp_path: Path,
    *,
    deploy_ignore: str | None = None,
    folder: str = "test-project.weevr",
) -> Path:
    """Create a minimal weevr project with config and chdir into it."""
    proj = tmp_path / folder
    write_weevr_yaml(proj)
    weevr_dir = proj / ".weevr"
    weevr_dir.mkdir()
    (weevr_dir / "cli.yaml").write_text(
        f"targets:\n"
        f"  dev:\n"
        f"    workspace_id: '{VALID_UUID_1}'\n"
        f"    lakehouse_id: '{VALID_UUID_2}'\n"
        f"    path_prefix: weevr/test\n"
        f"default_target: dev\n"
        f"schema:\n"
        f"  version: '1.16'\n"
    )
    if deploy_ignore:
        (weevr_dir / "deploy-ignore").write_text(deploy_ignore)

    threads = proj / "threads"
    threads.mkdir()
    (threads / "orders.thread").write_text(
        "name: orders\nversion: '1.0'\nsource:\n  type: table\n  ref: dbo.orders\n"
    )
    weaves = proj / "weaves"
    weaves.mkdir()
    (weaves / "customer.weave").write_text(
        "name: customer_dim\nversion: '1.0'\nsource:\n  thread: threads/orders\n"
    )
    return proj


@pytest.fixture()
def mock_azure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[MagicMock, None, None]:
    """Patch Azure credential and OneLake client; chdir into a test project."""
    proj = _setup_project(tmp_path)
    monkeypatch.chdir(proj)
    with (
        patch(
            "weevr_cli.state.AppState.credential",
            new_callable=lambda: property(lambda self: MagicMock()),
        ),
        patch("weevr_cli.commands.deploy.OneLakeClient") as mock_cls,
    ):
        mock_client = MagicMock()
        mock_client.list_files.return_value = []
        mock_cls.return_value = mock_client
        yield mock_client


@pytest.fixture()
def mock_azure_with_ignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[MagicMock, None, None]:
    """A project with a leftover .weevr/deploy-ignore; yields the patched client class."""
    proj = _setup_project(tmp_path, deploy_ignore="weaves/\n")
    monkeypatch.chdir(proj)
    with (
        patch(
            "weevr_cli.state.AppState.credential",
            new_callable=lambda: property(lambda self: MagicMock()),
        ),
        patch("weevr_cli.commands.deploy.OneLakeClient") as mock_cls,
    ):
        yield mock_cls


class TestDeployProjectFolder:
    def test_project_folder_in_upload_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Remote paths must include the project folder name."""
        proj = _setup_project(tmp_path)
        monkeypatch.chdir(proj)
        with (
            patch(
                "weevr_cli.state.AppState.credential",
                new_callable=lambda: property(lambda self: MagicMock()),
            ),
            patch("weevr_cli.commands.deploy.OneLakeClient") as mock_cls,
        ):
            mock_client = MagicMock()
            mock_client.list_files.return_value = []
            mock_cls.return_value = mock_client
            result = runner.invoke(app, ["deploy", "--skip-validation"], catch_exceptions=False)
            assert result.exit_code == 0, result.output
            # The target passed to OneLakeClient must have project_folder set
            target_arg = mock_cls.call_args[0][0]
            assert target_arg.project_folder == "test-project.weevr"
            assert "test-project.weevr" in target_arg.base_directory


class TestDeploySmartSync:
    def test_smart_sync_uploads_new_files(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(app, ["deploy", "--skip-validation"], catch_exceptions=False)
        assert result.exit_code == 0, result.output
        assert mock_azure.upload_file.call_count >= 1

    def test_smart_sync_skips_unchanged(self, mock_azure: MagicMock) -> None:
        from weevr_cli.deploy.collector import compute_md5

        thread_path = Path("threads/orders.thread")
        md5 = compute_md5(thread_path)
        mock_azure.list_files.return_value = [
            RemoteFile(
                path="threads/orders.thread",
                size=thread_path.stat().st_size,
                content_md5=md5,
            )
        ]
        result = runner.invoke(app, ["deploy", "--skip-validation"], catch_exceptions=False)
        assert result.exit_code == 0, result.output
        # Should still upload weaves/customer.weave (new) but not orders.thread


class TestDeployFull:
    def test_full_overwrite(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["deploy", "--full", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        assert mock_azure.upload_file.call_count >= 2


class TestDeployDryRun:
    def test_dry_run_shows_plan(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["deploy", "--dry-run", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        assert "Dry run" in result.output
        mock_azure.upload_file.assert_not_called()

    def test_dry_run_json(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["--json", "deploy", "--dry-run", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        data = json.loads(result.output)
        assert data["dry_run"] is True
        assert "planned_uploads" in data


class TestDeployClean:
    def test_clean_removes_orphaned_weevr_files(self, mock_azure: MagicMock) -> None:
        mock_azure.list_files.return_value = [
            RemoteFile(path="orphan.yaml", size=100, content_md5=None),
        ]
        result = runner.invoke(
            app, ["deploy", "--clean", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        mock_azure.delete_file.assert_called_once_with("orphan.yaml")

    def test_clean_all_requires_force_noninteractive(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["deploy", "--clean", "--all", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 1

    def test_clean_all_with_force(self, mock_azure: MagicMock) -> None:
        mock_azure.list_files.return_value = [
            RemoteFile(path="orphan.txt", size=100, content_md5=None),
        ]
        result = runner.invoke(
            app,
            ["deploy", "--clean", "--all", "--force", "--skip-validation"],
            catch_exceptions=False,
        )
        assert result.exit_code == 0, result.output
        mock_azure.delete_file.assert_called_once_with("orphan.txt")


class TestDeployTarget:
    def test_named_target(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["deploy", "--target", "dev", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output

    def test_unknown_target(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["deploy", "--target", "staging", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 1

    def test_invalid_uuid_flags(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app,
            [
                "deploy",
                "--workspace-id",
                "bad-uuid",
                "--lakehouse-id",
                VALID_UUID_2,
                "--skip-validation",
            ],
            catch_exceptions=False,
        )
        assert result.exit_code == 1


class TestDeploySelective:
    def test_selective_deploys_single_file(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app,
            ["deploy", "threads/orders.thread", "--skip-validation"],
            catch_exceptions=False,
        )
        assert result.exit_code == 0, result.output
        mock_azure.upload_file.assert_called_once()
        call_args = mock_azure.upload_file.call_args
        assert "orders.thread" in str(call_args)

    def test_selective_deploys_directory(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["deploy", "threads", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        assert mock_azure.upload_file.call_count == 1

    def test_selective_nonexistent_path(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["deploy", "nonexistent.yaml", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 1


class TestDeployIgnore:
    @pytest.mark.parametrize(
        "args",
        [
            ["deploy"],
            ["deploy", "--dry-run", "--skip-validation"],
            ["deploy", "--clean", "--skip-validation"],
            ["deploy", "--target", "missing"],
        ],
    )
    def test_deploy_refuses_while_the_file_exists(
        self, mock_azure_with_ignore: MagicMock, args: list[str]
    ) -> None:
        result = runner.invoke(app, ["--json", *args])
        assert result.exit_code == 1
        assert json.loads(result.stderr)["code"] == "deploy_ignore_removed"
        mock_azure_with_ignore.assert_not_called()

    def test_refusal_in_text_mode(self, mock_azure_with_ignore: MagicMock) -> None:
        result = runner.invoke(app, ["deploy", "--dry-run"])
        assert result.exit_code == 1
        assert ".weevrignore" in result.output
        mock_azure_with_ignore.assert_not_called()

    def test_an_empty_file_is_refused_too(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        proj = _setup_project(tmp_path)
        (proj / ".weevr" / "deploy-ignore").write_text("")
        monkeypatch.chdir(proj)
        with patch("weevr_cli.commands.deploy.OneLakeClient") as mock_cls:
            result = runner.invoke(app, ["--json", "deploy", "--dry-run"])
        assert json.loads(result.stderr)["code"] == "deploy_ignore_removed"
        mock_cls.assert_not_called()


class TestDeployPartialFailure:
    def test_partial_failure_exits_with_code_1(self, mock_azure: MagicMock) -> None:
        mock_azure.upload_file.side_effect = [None, Exception("403 Forbidden")]
        result = runner.invoke(app, ["deploy", "--skip-validation"], catch_exceptions=False)
        assert result.exit_code == 1

    def test_partial_failure_json(self, mock_azure: MagicMock) -> None:
        mock_azure.upload_file.side_effect = [None, Exception("403 Forbidden")]
        result = runner.invoke(
            app, ["--json", "deploy", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 1
        data = json.loads(result.output)
        assert data["failed"] >= 1


class TestDeployTargetHeader:
    def test_target_header_displayed(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["deploy", "--dry-run", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        assert "Deploy target:" in result.output
        assert "dev" in result.output
        assert "Context(spark," not in result.output

    def test_plain_folder_gets_load_note(
        self, mock_azure: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(_setup_project(tmp_path, folder="test_project"))
        result = runner.invoke(
            app, ["deploy", "--dry-run", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        assert "Context(spark," in result.output
        assert "/lakehouse/default/Files/weevr/test/test_project" in result.output
        assert "test_project.weevr" in result.output

    def test_load_note_prints_bracketed_folder_literally(
        self, mock_azure: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(_setup_project(tmp_path, folder="proj[bold]"))
        result = runner.invoke(
            app, ["deploy", "--dry-run", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        assert "/lakehouse/default/Files/weevr/test/proj[bold]" in result.output
        assert "proj[bold].weevr" in result.output

    def test_json_has_no_load_note(
        self, mock_azure: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(_setup_project(tmp_path, folder="test_project"))
        result = runner.invoke(
            app, ["--json", "deploy", "--dry-run", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        json.loads(result.output)
        assert "Context(spark," not in result.output


class TestDeployJsonOutput:
    def test_json_deploy_result_includes_target(self, mock_azure: MagicMock) -> None:
        result = runner.invoke(
            app, ["--json", "deploy", "--skip-validation"], catch_exceptions=False
        )
        assert result.exit_code == 0, result.output
        data = json.loads(result.output)
        assert "uploaded" in data
        assert "failed" in data
        assert "target" in data
        assert data["target"]["workspace_id"] == VALID_UUID_1
        assert data["target"]["lakehouse_id"] == VALID_UUID_2


class TestDeployAuthError:
    def test_auth_failure_exits_with_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        proj = _setup_project(tmp_path)
        monkeypatch.chdir(proj)
        from weevr_cli.state import AuthError

        with patch(
            "weevr_cli.state.AppState.credential",
            new_callable=lambda: property(
                lambda self: (_ for _ in ()).throw(AuthError("No Azure credentials found."))
            ),
        ):
            result = runner.invoke(app, ["deploy", "--skip-validation"], catch_exceptions=False)
        assert result.exit_code == 1


_SET_THREAD = (
    'kind: thread\nconfig_version: "2.0"\n'
    "sources: {fact: {type: csv, path: data/fact.csv}}\n"
    "steps:\n"
    "  - rename: {column_set: std}\n"
    "target: {path: Tables/fact}\n"
)


def _use_warning_only_project() -> None:
    """Replace the fixture's files with a valid project whose only issue is a warning.

    The loom supplies the column set the weave's thread uses, so validating the
    weave on its own gives a warning, not an error.
    """
    for path in [*Path("threads").iterdir(), *Path("weaves").iterdir()]:
        path.unlink()
    Path("threads/fact.thread").write_text(_SET_THREAD)
    Path("weaves/sales.weave").write_text(
        'kind: weave\nconfig_version: "2.0"\nthreads: [{ref: threads/fact.thread}]\n'
    )
    Path("main.loom").write_text(
        'kind: loom\nconfig_version: "2.0"\n'
        "column_sets:\n"
        "  std: {source: {type: yaml, path: mappings/std.yaml}}\n"
        "weaves: [{ref: weaves/sales.weave}]\n"
    )


class TestDeployValidationGate:
    def test_validation_error_blocks_deploy(self, mock_azure: MagicMock) -> None:
        # The fixture's files don't load in weevr-core, so validation fails.
        result = runner.invoke(app, ["--json", "deploy"], catch_exceptions=False)
        assert result.exit_code == 1
        assert "validation_failed" in result.output
        mock_azure.upload_file.assert_not_called()

    def test_validation_warning_does_not_block_deploy(self, mock_azure: MagicMock) -> None:
        _use_warning_only_project()
        result = runner.invoke(app, ["deploy"], catch_exceptions=False)
        assert result.exit_code == 0, result.output
        assert "warning" in result.output
        assert mock_azure.upload_file.call_count >= 1

    def test_strict_validation_blocks_deploy_on_warning(self, mock_azure: MagicMock) -> None:
        _use_warning_only_project()
        result = runner.invoke(
            app, ["--json", "deploy", "--strict-validation"], catch_exceptions=False
        )
        assert result.exit_code == 1
        assert "validation_failed" in result.output
        mock_azure.upload_file.assert_not_called()


def _bare_project(tmp_path: Path, folder: str = "bare_project") -> Path:
    """A project root with weevr.yaml and no .weevr/cli.yaml."""
    proj = tmp_path / folder
    write_weevr_yaml(proj)
    (proj / "threads").mkdir()
    (proj / "threads" / "orders.thread").write_text(
        "name: orders\nversion: '1.0'\nsource:\n  type: table\n  ref: dbo.orders\n"
    )
    return proj


class TestDeployWithoutCliYaml:
    def _run(self, args: list[str]) -> tuple[object, MagicMock]:
        with (
            patch(
                "weevr_cli.state.AppState.credential",
                new_callable=lambda: property(lambda self: MagicMock()),
            ),
            patch("weevr_cli.commands.deploy.OneLakeClient") as mock_cls,
        ):
            mock_client = MagicMock()
            mock_client.list_files.return_value = []
            mock_cls.return_value = mock_client
            result = runner.invoke(app, ["--json", *args], catch_exceptions=False)
        return result, mock_cls

    @pytest.mark.parametrize("lakehouse", ["--lakehouse-id", "--lakehouse-name"])
    def test_flags_give_the_target(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lakehouse: str
    ) -> None:
        monkeypatch.chdir(_bare_project(tmp_path))
        value = VALID_UUID_2 if lakehouse == "--lakehouse-id" else "lake"
        result, mock_cls = self._run(
            [
                "deploy",
                "--skip-validation",
                "--force",
                "--workspace-id",
                VALID_UUID_1,
                lakehouse,
                value,
            ]
        )
        assert result.exit_code == 0, result.output  # type: ignore[attr-defined]
        target = mock_cls.call_args.args[0]
        assert target.project_folder == "bare_project"

    def test_no_target(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(_bare_project(tmp_path))
        result, _ = self._run(["deploy", "--skip-validation", "--force"])
        assert result.exit_code == 1  # type: ignore[attr-defined]
        assert json.loads(result.output)["code"] == "no_target"  # type: ignore[attr-defined]

    @pytest.mark.parametrize(
        "flags", [[], ["--workspace-id", VALID_UUID_1, "--lakehouse-id", VALID_UUID_2]]
    )
    def test_malformed_cli_yaml(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str]
    ) -> None:
        proj = _bare_project(tmp_path)
        (proj / ".weevr").mkdir()
        (proj / ".weevr" / "cli.yaml").write_text("targets: [unclosed\n")
        monkeypatch.chdir(proj)
        result, _ = self._run(["deploy", "--skip-validation", "--force", *flags])
        assert result.exit_code == 1  # type: ignore[attr-defined]
        assert json.loads(result.output)["code"] == "config_invalid"  # type: ignore[attr-defined]
