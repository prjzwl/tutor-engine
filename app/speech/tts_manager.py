"""TTS Manager: loads only the configured TTS provider and caches deterministic WAV outputs."""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from pathlib import Path

from app.config_loader import SpeechSettings
from app.speech.errors import AudioValidationError, SpeechError, SpeechUnavailable
from app.speech.model_manager import ProviderHealth, resolve_project_path
from app.speech.tts.base import TTSProvider, TTSResult
from app.speech.tts.browser import BrowserTTSProvider
from app.speech.tts.kokoro import KokoroProvider
from app.speech.tts.piper import PiperProvider

log = logging.getLogger("speech.tts")
_AUDIO_ID_RE = re.compile(r"^[a-f0-9]{24}\.wav$")


def _build_provider(cfg: SpeechSettings) -> TTSProvider:
    selected = cfg.tts.provider
    if selected == "kokoro":
        return KokoroProvider(cfg.tts.providers.kokoro)
    if selected == "piper":
        return PiperProvider(cfg.tts.providers.piper)
    if selected == "browser":
        return BrowserTTSProvider(cfg.tts.providers.browser)
    raise ValueError(f"Unsupported TTS provider: {selected}")


class TTSManager:
    def __init__(self, cfg: SpeechSettings) -> None:
        self._cfg = cfg
        self._provider: TTSProvider = _build_provider(cfg)
        self._cache_dir = resolve_project_path(cfg.audio.tts_cache_directory)
        self._lock = threading.Lock()
        self._last_error: str | None = None

    @property
    def provider_name(self) -> str:
        return self._provider.name

    @property
    def voice_label(self) -> str:
        return self._provider.voice_label

    @staticmethod
    def supported_providers() -> list[str]:
        return ["kokoro", "piper", "browser"]

    def _default_speed(self) -> float:
        selected = self._cfg.tts.provider
        if selected == "kokoro":
            return self._cfg.tts.providers.kokoro.speed
        if selected == "piper":
            return self._cfg.tts.providers.piper.speed
        return self._cfg.tts.providers.browser.rate

    def _cache_key(self, text: str, speed: float) -> str:
        raw = f"{self._provider.name}|{self._provider.voice_label}|{speed:.2f}|{text}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24] + ".wav"

    def try_startup_load(self) -> bool:
        """Load the selected TTS provider if local files exist; never crash startup."""
        with self._lock:
            try:
                self._provider.load()
                self._last_error = None
                return True
            except SpeechError as exc:
                self._last_error = exc.public_message
                log.warning("TTS startup load deferred (%s): %s", self._provider.name, exc)
                return False
            except Exception as exc:
                self._last_error = "Configured TTS provider failed to initialize."
                log.exception("Unexpected error loading TTS provider '%s': %s", self._provider.name, exc)
                return False

    def synthesize(self, text: str, speed: float | None = None) -> TTSResult:
        cleaned = text.strip()
        if not cleaned:
            raise AudioValidationError("Text for synthesis must not be empty.", "Text must not be empty.")

        effective_speed = float(speed if speed is not None else self._default_speed())
        if self._provider.mode == "browser":
            return self._provider.synthesize(cleaned, None, speed=effective_speed)

        audio_id = self._cache_key(cleaned, effective_speed)
        cache_path = self._cache_dir / audio_id
        audio_url = f"/api/speech/audio/{audio_id}"

        with self._lock:
            if cache_path.is_file() and cache_path.stat().st_size > 44:
                return TTSResult(
                    mode="audio",
                    provider=self._provider.name,
                    voice=self._provider.voice_label,
                    audio_path=cache_path,
                    audio_url=audio_url,
                    rate=effective_speed,
                    cached=True,
                    processing_time_ms=0,
                )
            try:
                if not self._provider.is_loaded:
                    self._provider.load()
                result = self._provider.synthesize(cleaned, cache_path, speed=effective_speed)
                self._last_error = None
                return TTSResult(
                    mode=result.mode,
                    provider=result.provider,
                    voice=result.voice,
                    audio_path=result.audio_path,
                    audio_url=audio_url,
                    language=result.language,
                    rate=result.rate,
                    cached=False,
                    processing_time_ms=result.processing_time_ms,
                )
            except SpeechError as exc:
                if isinstance(exc, SpeechUnavailable):
                    self._last_error = exc.public_message
                raise

    def resolve_audio_file(self, audio_id: str) -> Path | None:
        if not _AUDIO_ID_RE.match(audio_id):
            raise AudioValidationError(f"Invalid audio_id format: {audio_id}", "Invalid audio identifier.")
        target = (self._cache_dir / audio_id).resolve()
        cache_root = self._cache_dir.resolve()
        if target.parent != cache_root or not target.is_file():
            return None
        return target

    def health(self) -> ProviderHealth:
        dep_ok, model_ok, check_err = self._provider.check_availability()
        err = check_err or self._last_error
        return ProviderHealth(
            provider=self._provider.name,
            model_or_voice=self._provider.voice_label,
            dependency_available=dep_ok,
            model_available=model_ok,
            loaded=self._provider.is_loaded,
            error=err,
        )

    def unload(self) -> None:
        with self._lock:
            self._provider.unload()
