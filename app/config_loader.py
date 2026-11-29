"""Load and validate config/config.yaml (developer configuration, backend only)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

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


def _validate_base_path(value: str) -> str:
    try:
        resolve_inside(BASE_DIR, value)
    except ConfigError as exc:
        raise ValueError(str(exc)) from exc
    return value


class FasterWhisperConfig(_Strict):
    model: str = Field("small.en", min_length=1)
    model_dir: str = Field("models/stt/faster-whisper", min_length=1)
    device: Literal["cpu", "cuda", "auto"] = "cpu"
    compute_type: str = Field("int8", min_length=1)
    language: str = Field("en", min_length=1)
    beam_size: int = Field(5, ge=1, le=20)
    local_files_only: bool = True

    @field_validator("model_dir")
    @classmethod
    def _valid_dir(cls, v: str) -> str:
        return _validate_base_path(v)


class WhisperCppConfig(_Strict):
    executable: str = Field("tools/whisper.cpp/build/bin/whisper-cli", min_length=1)
    model: str = Field("models/stt/whisper-cpp/ggml-medium-32-2.en.bin", min_length=1)
    language: str = Field("en", min_length=1)
    threads: int = Field(4, ge=1, le=64)
    timeout_seconds: float = Field(120, gt=0)

    @field_validator("executable", "model")
    @classmethod
    def _valid_paths(cls, v: str) -> str:
        return _validate_base_path(v)


class STTProvidersConfig(_Strict):
    faster_whisper: FasterWhisperConfig = FasterWhisperConfig()
    whisper_cpp: WhisperCppConfig = WhisperCppConfig()


class STTSection(_Strict):
    provider: Literal["faster_whisper", "whisper_cpp"] = "faster_whisper"
    providers: STTProvidersConfig = STTProvidersConfig()


class KokoroConfig(_Strict):
    model_dir: str = Field("models/tts/kokoro", min_length=1)
    voice: str = Field("af_heart", min_length=1)
    lang_code: str = Field("a", min_length=1)
    language: str = Field("en-US", min_length=1)
    speed: float = Field(1.0, ge=0.5, le=2.0)
    output_format: Literal["wav"] = "wav"
    device: Literal["cpu", "cuda", "auto"] = "cpu"

    @field_validator("model_dir")
    @classmethod
    def _valid_dir(cls, v: str) -> str:
        return _validate_base_path(v)


class PiperConfig(_Strict):
    model: str = Field("models/tts/piper/en_US-lessac-medium.onnx", min_length=1)
    config: str = Field("models/tts/piper/en_US-lessac-medium.onnx.json", min_length=1)
    speed: float = Field(1.0, ge=0.5, le=2.0)
    output_format: Literal["wav"] = "wav"

    @field_validator("model", "config")
    @classmethod
    def _valid_paths(cls, v: str) -> str:
        return _validate_base_path(v)


class BrowserTTSConfig(_Strict):
    language: str = Field("en-US", min_length=1)
    rate: float = Field(0.9, ge=0.5, le=2.0)


class TTSProvidersConfig(_Strict):
    kokoro: KokoroConfig = KokoroConfig()
    piper: PiperConfig = PiperConfig()
    browser: BrowserTTSConfig = BrowserTTSConfig()


class TTSSection(_Strict):
    provider: Literal["kokoro", "piper", "browser"] = "kokoro"
    providers: TTSProvidersConfig = TTSProvidersConfig()


class AudioConfig(_Strict):
    sample_rate: int = Field(16000, ge=8000, le=48000)
    channels: int = Field(1, ge=1, le=2)
    max_duration_seconds: int = Field(60, ge=1, le=600)
    max_upload_size_mb: int = Field(15, ge=1, le=100)
    temporary_directory: str = Field("data/temp_audio", min_length=1)
    tts_cache_directory: str = Field("data/tts_cache", min_length=1)
    delete_after_processing: bool = True

    @field_validator("temporary_directory", "tts_cache_directory")
    @classmethod
    def _valid_dirs(cls, v: str) -> str:
        return _validate_base_path(v)


class SpeechSettings(_Strict):
    stt: STTSection = STTSection()
    tts: TTSSection = TTSSection()
    audio: AudioConfig = AudioConfig()


def load_speech_settings() -> SpeechSettings:
    """Load and validate config/speech.yaml (backend only)."""
    load_dotenv(BASE_DIR / ".env")
    cfg_path = Path(os.environ.get("SPEECH_CONFIG_PATH", "config/speech.yaml"))
    if not cfg_path.is_absolute():
        cfg_path = BASE_DIR / cfg_path
    raw = read_yaml(cfg_path)
    try:
        return SpeechSettings.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"Invalid speech configuration in {cfg_path}:\n{exc}") from exc


class OllamaProviderConfig(_Strict):
    enabled: bool = True
    label: str = Field("Local AI — Ollama", min_length=1)
    base_url: str = Field("http://localhost:11434", min_length=1)
    model: str = Field("qwen2.5:3b", min_length=1)
    context_length: int = Field(8192, gt=0)
    temperature: float = Field(0.2, ge=0, le=2)
    max_output_tokens: int = Field(1024, gt=0)
    request_timeout: float = Field(300, gt=0)
    retry_attempts: int = Field(1, ge=0, le=5)


class GeminiProviderConfig(_Strict):
    enabled: bool = True
    label: str = Field("Google AI — Gemini", min_length=1)
    api_base_url: str = Field("https://generativelanguage.googleapis.com/v1beta", min_length=1)
    api_key_env: str = Field("GEMINI_API_KEY", min_length=1)
    model: str = Field("gemini-3.8-flash", min_length=1)
    temperature: float = Field(0.2, ge=0, le=2)
    max_output_tokens: int = Field(1024, gt=0)
    request_timeout: float = Field(60, gt=0)
    retry_attempts: int = Field(1, ge=0, le=5)


class AIProvidersSection(_Strict):
    ollama: OllamaProviderConfig = OllamaProviderConfig()
    gemini: GeminiProviderConfig = GeminiProviderConfig()


class AISessionSection(_Strict):
    allow_provider_selection: bool = True
    pin_provider_on_session_start: bool = True


class AISettings(_Strict):
    default_provider: Literal["ollama", "gemini"] = "ollama"
    providers: AIProvidersSection = AIProvidersSection()
    session: AISessionSection = AISessionSection()

    @model_validator(mode="after")
    def _default_provider_enabled(self) -> "AISettings":
        cfg = getattr(self.providers, self.default_provider)
        if not cfg.enabled:
            raise ValueError(f"default_provider '{self.default_provider}' is disabled in config/ai.yaml")
        return self


def load_ai_settings() -> AISettings:
    """Load and validate config/ai.yaml (backend only)."""
    load_dotenv(BASE_DIR / ".env")
    cfg_path = Path(os.environ.get("AI_CONFIG_PATH", "config/ai.yaml"))
    if not cfg_path.is_absolute():
        cfg_path = BASE_DIR / cfg_path
    raw = read_yaml(cfg_path)

    try:
        providers = raw.setdefault("providers", {})
        if isinstance(providers.get("ollama"), dict):
            if os.environ.get("OLLAMA_MODEL"):
                providers["ollama"]["model"] = os.environ["OLLAMA_MODEL"]
            if os.environ.get("OLLAMA_BASE_URL"):
                providers["ollama"]["base_url"] = os.environ["OLLAMA_BASE_URL"]
        if isinstance(providers.get("gemini"), dict) and os.environ.get("GEMINI_MODEL"):
            providers["gemini"]["model"] = os.environ["GEMINI_MODEL"]
    except TypeError:
        pass

    try:
        return AISettings.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"Invalid AI configuration in {cfg_path}:\n{exc}") from exc
