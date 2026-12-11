from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml

from weevr_cli import config as config_module
from weevr_cli.config import (
    ConfigError,
    TargetConfig,
    WeevrConfig,
    load_config,
)


def test_parse_valid_config(tmp_path: Path) -> None:
    config_dir = tmp_path / ".weevr"
    config_dir.mkdir()
    config_file = config_dir / "cli.yaml"
    config_file.write_text(
        yaml.dump(
            {
                "targets": {
                    "dev": {
                        "workspace_id": "ws-111",
                        "lakehouse_id": "lh-222",
                        "path_prefix": "weevr/proj",
                    },
                    "prod": {
                        "workspace_id": "ws-333",
                        "lakehouse_id": "lh-444",
                    },
                },
                "default_target": "dev",
                "schema": {"version": "1.16"},
            }
        )
    )

    config = load_config(config_file)

    assert isinstance(config, WeevrConfig)
    assert len(config.targets) == 2
    assert config.targets["dev"] == TargetConfig(
        workspace_id="ws-111", lakehouse_id="lh-222", path_prefix="weevr/proj"
    )
    assert config.targets["prod"].path_prefix is None
    assert config.default_target == "dev"


def test_parse_minimal_config(tmp_path: Path) -> None:
    config_dir = tmp_path / ".weevr"
    config_dir.mkdir()
    config_file = config_dir / "cli.yaml"
    config_file.write_text(
        yaml.dump(
            {
                "targets": {
                    "dev": {
                        "workspace_id": "ws-111",
                        "lakehouse_id": "lh-222",
                    },
                },
            }
        )
    )

    config = load_config(config_file)
    assert config is not None

    assert config.default_target is None
    assert config.targets["dev"].path_prefix is None


def test_parse_target_with_lakehouse_name(tmp_path: Path) -> None:
    config_dir = tmp_path / ".weevr"
    config_dir.mkdir()
    config_file = config_dir / "cli.yaml"
    config_file.write_text(
        yaml.dump(
            {
                "targets": {
                    "dev": {
                        "workspace_id": "ws-111",
                        "lakehouse_name": "MyLake",
                    },
                },
            }
        )
    )

    config = load_config(config_file)
    assert config is not None
    assert config.targets["dev"].lakehouse_name == "MyLake"
    assert config.targets["dev"].lakehouse_id is None


def test_parse_target_with_both_lakehouse_id_and_name(tmp_path: Path) -> None:
    config_dir = tmp_path / ".weevr"
    config_dir.mkdir()
    config_file = config_dir / "cli.yaml"
    config_file.write_text(
        yaml.dump(
            {
                "targets": {
                    "dev": {
                        "workspace_id": "ws-111",
                        "lakehouse_id": "lh-222",
                        "lakehouse_name": "MyLake",
                    },
                },
            }
        )
    )

    with pytest.raises(ConfigError) as exc_info:
        load_config(config_file)
    assert exc_info.value.code == "config_invalid"
    assert "lakehouse_id" in str(exc_info.value)
    assert "lakehouse_name" in str(exc_info.value)


def test_parse_target_missing_lakehouse(tmp_path: Path) -> None:
    config_dir = tmp_path / ".weevr"
    config_dir.mkdir()
    config_file = config_dir / "cli.yaml"
    config_file.write_text(
        yaml.dump(
            {
                "targets": {
                    "dev": {
                        "workspace_id": "ws-111",
                    },
                },
            }
        )
    )

    with pytest.raises(ConfigError) as exc_info:
        load_config(config_file)
    assert exc_info.value.code == "config_invalid"
    assert "lakehouse_id" in str(exc_info.value) or "lakehouse_name" in str(exc_info.value)


def test_parse_missing_targets(tmp_path: Path) -> None:
    config_dir = tmp_path / ".weevr"
    config_dir.mkdir()
    config_file = config_dir / "cli.yaml"
    config_file.write_text(yaml.dump({"default_target": "dev"}))

    with pytest.raises(ConfigError) as exc_info:
        load_config(config_file)

    assert exc_info.value.code == "config_invalid"
    assert "targets" in str(exc_info.value).lower()


def test_parse_malformed_yaml(tmp_path: Path) -> None:
    config_dir = tmp_path / ".weevr"
    config_dir.mkdir()
    config_file = config_dir / "cli.yaml"
    config_file.write_text(":{bad yaml")

    with pytest.raises(ConfigError) as exc_info:
        load_config(config_file)

    assert exc_info.value.code == "config_invalid"


_TARGETS = {"dev": {"workspace_id": "ws-111", "lakehouse_id": "lh-222"}}


@pytest.fixture()
def fresh_deprecation() -> Iterator[None]:
    config_module._warn_schema_deprecated.cache_clear()
    yield
    config_module._warn_schema_deprecated.cache_clear()


@pytest.mark.usefixtures("fresh_deprecation")
def test_schema_section_warns_once(capsys: pytest.CaptureFixture[str]) -> None:
    data = {"targets": _TARGETS, "schema": {"version": "1.16"}}
    WeevrConfig.from_dict(data)
    WeevrConfig.from_dict(data)
    err = capsys.readouterr().err
    assert err.count("schema.version in cli.yaml is deprecated") == 1
    assert "weevr-core" in err


@pytest.mark.usefixtures("fresh_deprecation")
def test_no_schema_section_no_warning(capsys: pytest.CaptureFixture[str]) -> None:
    WeevrConfig.from_dict({"targets": _TARGETS})
    assert capsys.readouterr().err == ""


def test_schema_version_is_not_a_config_field() -> None:
    config = WeevrConfig.from_dict({"targets": _TARGETS})
    assert not hasattr(config, "schema_version")


@pytest.mark.parametrize("text", ["", "# only comments\n# targets:\n"])
def test_load_config_without_settings_is_none(tmp_path: Path, text: str) -> None:
    path = tmp_path / "cli.yaml"
    path.write_text(text)
    assert load_config(path) is None
