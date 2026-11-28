"""Load and validate config/config.yaml (developer configuration, backend only)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

BASE_DIR = Path(__file__).resolve().parent.parent


class ConfigError(Exception):
    """Raised for any invalid or missing configuration. Message is developer-facing."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AppSection(_Strict):
    name: str = "AI Learning Platform"
    host: str = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    debug: bool = False


class ModelConfig(_Strict):
    name: str = Field(min_length=1)
    base_url: str = Field(min_length=1)
    context_length: int = Field(gt=0)
    temperature: float = Field(ge=0, le=2)
    num_predict: int = Field(gt=0)


class LLMSection(_Strict):
    provider: Literal["ollama"]
    default_model: str
    request_timeout: float = Field(180, gt=0)
    retry_attempts: int = Field(1, ge=0, le=5)
    models: dict[str, ModelConfig]

    @model_validator(mode="after")
    def _default_exists(self) -> "LLMSection":
        if self.default_model not in self.models:
            raise ValueError(
                f"default_model '{self.default_model}' is not defined under llm.models "
                f"(defined: {', '.join(self.models) or 'none'})"
            )
        return self


class SessionsSection(_Strict):
    storage: Literal["memory"] = "memory"
    reset_on_restart: bool = True
    history_limit: int = Field(12, ge=0, le=100)
    max_sessions: int = Field(200, ge=1)
    max_message_chars: int = Field(4000, ge=1)


class PoliciesSection(_Strict):
    global_directory: str = "policies/global"


class Settings(_Strict):
    app: AppSection = AppSection()
    llm: LLMSection
    sessions: SessionsSection = SessionsSection()
    policies: PoliciesSection = PoliciesSection()

    @property
    def model(self) -> ModelConfig:
        """The single resolved default model."""
        return self.llm.models[self.llm.default_model]


def read_yaml(path: Path) -> dict:
    """Read a YAML file that must contain a mapping."""
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except FileNotFoundError:
        raise ConfigError(f"Required file not found: {path}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a YAML mapping at the top level")
    return data


def load_settings() -> Settings:
    load_dotenv(BASE_DIR / ".env")
    cfg_path = Path(os.environ.get("CONFIG_PATH", "config/config.yaml"))
    if not cfg_path.is_absolute():
        cfg_path = BASE_DIR / cfg_path
    raw = read_yaml(cfg_path)

    # Environment overrides (apply to the default model / server only).
    try:
        default_key = raw["llm"]["default_model"]
        model_raw = raw["llm"]["models"][default_key]
        if os.environ.get("OLLAMA_MODEL"):
            model_raw["name"] = os.environ["OLLAMA_MODEL"]
        if os.environ.get("OLLAMA_BASE_URL"):
            model_raw["base_url"] = os.environ["OLLAMA_BASE_URL"]
    except (KeyError, TypeError):
        pass  # structure errors are reported by validation below
    if os.environ.get("APP_HOST"):
        raw.setdefault("app", {})["host"] = os.environ["APP_HOST"]
    if os.environ.get("APP_PORT"):
        raw.setdefault("app", {})["port"] = os.environ["APP_PORT"]

    try:
        return Settings.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"Invalid configuration in {cfg_path}:\n{exc}") from exc


def resolve_inside(base: Path, relative: str | Path) -> Path:
    """Resolve `relative` under `base`; refuse anything that escapes `base`."""
    base = base.resolve()
    target = (base / relative).resolve()
    if target != base and not target.is_relative_to(base):
        raise ConfigError(f"Path '{relative}' resolves outside of '{base}'")
    return target
