"""STT Manager: loads only the configured STT provider and reuses it across requests."""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from app.config_loader import SpeechSettings
from app.speech.errors import SpeechError, SpeechUnavailable
from app.speech.model_manager import ProviderHealth
from app.speech.stt.base import STTProvider, STTResult
from app.speech.stt.faster_whisper import FasterWhisperProvider
from app.speech.stt.whisper_cpp import WhisperCppProvider

log = logging.getLogger("speech.stt")


def _build_provider(cfg: SpeechSettings) -> STTProvider:
    selected = cfg.stt.provider
    if selected == "faster_whisper":
        return FasterWhisperProvider(cfg.stt.providers.faster_whisper)
    if selected == "whisper_cpp":
        return WhisperCppProvider(cfg.stt.providers.whisper_cpp)
    raise ValueError(f"Unsupported STT provider: {selected}")


class STTManager:
    def __init__(self, cfg: SpeechSettings) -> None:
        self._cfg = cfg
        self._provider: STTProvider = _build_provider(cfg)
        self._lock = threading.Lock()
        self._last_error: str | None = None

    @property
    def provider_name(self) -> str:
        return self._provider.name

    @property
    def model_label(self) -> str:
        return self._provider.model_label

    @staticmethod
    def supported_providers() -> list[str]:
        return ["faster_whisper", "whisper_cpp"]

    def try_startup_load(self) -> bool:
        """Load the selected STT provider if local files exist; never crash startup."""
        with self._lock:
            try:
                self._provider.load()
                self._last_error = None
                return True
            except SpeechError as exc:
                self._last_error = exc.public_message
                log.warning("STT startup load deferred (%s): %s", self._provider.name, exc)
                return False
            except Exception as exc:
                self._last_error = "Configured STT provider failed to initialize."
                log.exception("Unexpected error loading STT provider '%s': %s", self._provider.name, exc)
                return False

    def transcribe(self, audio_path: Path) -> STTResult:
        with self._lock:
            try:
                if not self._provider.is_loaded:
                    self._provider.load()
                result = self._provider.transcribe(audio_path)
                self._last_error = None
                return result
            except SpeechError as exc:
                if isinstance(exc, SpeechUnavailable):
                    self._last_error = exc.public_message
                raise

    def health(self) -> ProviderHealth:
        dep_ok, model_ok, check_err = self._provider.check_availability()
        err = check_err or self._last_error
        return ProviderHealth(
            provider=self._provider.name,
            model_or_voice=self._provider.model_label,
            dependency_available=dep_ok,
            model_available=model_ok,
            loaded=self._provider.is_loaded,
            error=err,
        )

    def unload(self) -> None:
        with self._lock:
            self._provider.unload()
