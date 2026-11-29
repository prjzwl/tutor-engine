"""Explicit browser-side TTS descriptor provider (fallback / lightweight mode)."""
from __future__ import annotations

from pathlib import Path

from app.config_loader import BrowserTTSConfig
from app.speech.tts.base import TTSProvider, TTSResult


class BrowserTTSProvider(TTSProvider):
    name = "browser"
    voice_label = "speechSynthesis"
    mode = "browser"

    def __init__(self, cfg: BrowserTTSConfig) -> None:
        self._cfg = cfg

    @property
    def is_loaded(self) -> bool:
        return True

    def check_availability(self) -> tuple[bool, bool, str | None]:
        return True, True, None

    def load(self) -> None:
        return None

    def synthesize(
        self,
        text: str,
        output_path: Path | None,
        speed: float | None = None,
    ) -> TTSResult:
        rate = float(speed if speed is not None else self._cfg.rate)
        return TTSResult(
            mode="browser",
            provider=self.name,
            voice=self.voice_label,
            text=text,
            language=self._cfg.language,
            rate=rate,
            cached=False,
            processing_time_ms=0,
        )

    def unload(self) -> None:
        return None
