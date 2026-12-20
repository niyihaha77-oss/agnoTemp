from shutil import copytree

import pytest
from pydantic import ValidationError

from app.core.config import APP_DIR, load_settings


def test_default_config_is_relative_to_code(tmp_path, monkeypatch, config_root):
    monkeypatch.chdir(tmp_path)
    assert APP_DIR.is_absolute()
    settings = load_settings(config_root, {})
    assert settings.profile == "dev"
    assert settings.model_provider == "local"
    assert settings.port == 7777
    assert settings.api_key is None


def test_selected_file_only_and_process_overrides(tmp_path):
    copytree(APP_DIR / "resources", tmp_path / "resources")
    config = tmp_path / "config"
    config.mkdir()
    (config / "dev.env").write_text("AGENT_PORT=8001\nAGENT_API_KEY=dev-only\n")
    (config / "test.env").write_text("AGENT_PORT=8100\n")
    dev = load_settings(tmp_path, {})
    test = load_settings(tmp_path, {"SPRING_PROFILES_ACTIVE": "test"})
    override = load_settings(tmp_path, {"SPRING_PROFILES_ACTIVE": "test", "AGENT_PORT": "8200"})
    assert (dev.port, test.port, override.port) == (8001, 8100, 8200)
    assert test.api_key is None
    assert test.model_max_retries == 0
    assert "dev-only" not in repr(dev)
    assert "dev-only" not in dev.model_dump_json()


@pytest.mark.parametrize(
    "profile", ["staging", "../prod", "test,prod", "", "development", "testing", "production"]
)
def test_profile_must_be_allowlisted(profile):
    with pytest.raises(ValueError, match="dev、test、prod"):
        load_settings(environ={"SPRING_PROFILES_ACTIVE": profile})


def test_conflicting_selectors_fail():
    with pytest.raises(ValueError, match="冲突"):
        load_settings(environ={"SPRING_PROFILES_ACTIVE": "dev", "APP_ENV": "prod"})


@pytest.mark.parametrize("profile", ["test", "production", "prod"])
def test_obsolete_selector_requires_migration(config_root, profile):
    with pytest.raises(ValueError, match="APP_ENV.*SPRING_PROFILES_ACTIVE"):
        load_settings(config_root, {"APP_ENV": profile})


def test_invalid_file_and_missing_file(tmp_path):
    copytree(APP_DIR / "resources", tmp_path / "resources")
    (tmp_path / "config").mkdir()
    (tmp_path / "config/dev.env").write_text("AGENT_PRT=8050\n")
    with pytest.raises(ValueError, match="AGENT_PRT"):
        load_settings(tmp_path, {})
    (tmp_path / "resources/application-test.yml").write_text("api_key: never-in-yaml\n")
    with pytest.raises(ValueError, match="非敏感"):
        load_settings(tmp_path, {"SPRING_PROFILES_ACTIVE": "test"})
    with pytest.raises(FileNotFoundError):
        load_settings(tmp_path / "missing", {})


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"AGENT_PORT": "65536"}, "port"),
        ({"MODEL_MAX_RETRIES": "-1"}, "retries"),
        ({"MODEL_TIMEOUT_SECONDS": "0"}, "timeout"),
        ({"MODEL_PROVIDER": "azure"}, "AZURE_OPENAI_ENDPOINT"),
        ({"SPRING_PROFILES_ACTIVE": "prod", "MODEL_PROVIDER": "local"}, "azure"),
        ({"SPRING_PROFILES_ACTIVE": "prod"}, "AGENT_API_KEY"),
    ],
)
def test_invalid_settings_fail_closed(env, message, config_root):
    with pytest.raises(ValidationError, match=message):
        load_settings(config_root, env)
