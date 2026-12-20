"""按环境读取配置。没有导入副作用，也不向进程写入凭据。"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Self

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr, model_validator

APP_DIR = Path(__file__).resolve().parents[1]
_ENV_ALIASES = {"development": "dev", "testing": "test", "production": "prod"}
_OVERRIDES = {
    "AGENT_HOST": "host",
    "AGENT_PORT": "port",
    "AGENT_LOG_LEVEL": "log_level",
    "MODEL_PROVIDER": "model_provider",
    "MODEL_TIMEOUT_SECONDS": "model_timeout_seconds",
    "MODEL_MAX_RETRIES": "model_max_retries",
    "MODEL_TEMPERATURE": "temperature",
    "MODEL_MAX_TOKENS": "max_tokens",
    "AZURE_OPENAI_ENDPOINT": "azure_endpoint",
    "AZURE_OPENAI_DEPLOYMENT_NAME": "azure_deployment",
    "AZURE_OPENAI_API_VERSION": "azure_api_version",
    "AZURE_OPENAI_API_KEY": "azure_api_key",
    "AGENT_API_KEY": "api_key",
}


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    profile: Literal["dev", "test", "prod"]
    host: str = Field(min_length=1)
    port: int = Field(ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"]
    model_provider: Literal["local", "azure"]
    model_timeout_seconds: float = Field(gt=0, le=300)
    model_max_retries: int = Field(ge=0, le=5)
    temperature: float = Field(ge=0, le=2)
    max_tokens: int = Field(ge=1, le=32768)
    azure_endpoint: HttpUrl | None = None
    azure_deployment: str | None = None
    azure_api_version: str | None = None
    azure_api_key: SecretStr | None = Field(default=None, repr=False)
    api_key: SecretStr | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def check_model(self) -> Self:
        if self.profile == "prod":
            if self.model_provider != "azure":
                raise ValueError("生产环境必须使用 azure 模型")
            if not self.api_key or len(self.api_key.get_secret_value()) < 32:
                raise ValueError("生产环境需要至少 32 位的 AGENT_API_KEY")
        if self.model_provider == "azure":
            if not all(
                (
                    self.azure_endpoint,
                    self.azure_deployment,
                    self.azure_api_version,
                    self.azure_api_key,
                )
            ):
                raise ValueError(
                    "请补齐 AZURE_OPENAI_ENDPOINT、DEPLOYMENT_NAME、API_VERSION 和 API_KEY"
                )
            if self.azure_endpoint.scheme != "https":
                raise ValueError("AZURE_OPENAI_ENDPOINT 必须使用 HTTPS")
        return self


def _profile(env: Mapping[str, str]) -> str:
    values = {
        _ENV_ALIASES.get(env[k], env[k]) for k in ("SPRING_PROFILES_ACTIVE", "APP_ENV") if k in env
    }
    if len(values) > 1:
        raise ValueError("SPRING_PROFILES_ACTIVE 和 APP_ENV 冲突")
    profile = next(iter(values), "dev")
    if profile not in {"dev", "test", "prod"}:
        raise ValueError("环境只支持 dev、test、prod")
    return profile


def load_settings(app_dir: Path = APP_DIR, environ: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if environ is None else environ
    profile = _profile(env)
    data = {}
    for filename in ("application.yml", f"application-{profile}.yml"):
        path = app_dir / "resources" / filename
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(config, dict) or {"profile", "api_key", "azure_api_key"} & config.keys():
            raise ValueError(f"{filename} 必须是非敏感配置映射")
        data.update(config)

    env_file = app_dir / "config" / f"{profile}.env"
    if env_file.is_file():
        values = dotenv_values(env_file, interpolate=False, encoding="utf-8-sig")
        unknown = set(values) - _OVERRIDES.keys()
        if unknown:
            raise ValueError(f"{env_file.name} 存在未知配置项 {sorted(unknown)}")
    else:
        values = {}
    for key, field in _OVERRIDES.items():
        value = env.get(key, values.get(key))
        if value is not None and value.strip():
            data[field] = value.strip()
    return Settings(profile=profile, **data)
