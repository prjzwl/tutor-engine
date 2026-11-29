"""Piper TTS adapter (local ONNX voice via piper-tts)."""
from __future__ import annotations

import gc
import logging
import time
import wave
from pathlib import Path
from typing import Any

from app.config_loader import PiperConfig
from app.speech.errors import SpeechError, SpeechUnavailable
from app.speech.model_manager import package_installed, resolve_project_path
from app.speech.tts.base import TTSProvider, TTSResult

log = logging.getLogger("speech.tts.piper")


class PiperProvider(TTSProvider):
    name = "piper"
    mode = "audio"

    def __init__(self, cfg: PiperConfig) -> None:
        self._cfg = cfg
        self._model_path = resolve_project_path(cfg.model)
        self._config_path = resolve_project_path(cfg.config)
        self.voice_label = self._model_path.stem
        self._voice: Any = None

    @property
    def is_loaded(self) -> bool:
        return self._voice is not None

    def check_availability(self) -> tuple[bool, bool, str | None]:
        dep_ok = package_installed("piper")
        model_ok = self._model_path.is_file() and self._config_path.is_file()
        if not dep_ok:
            return False, model_ok, "The 'piper-tts' Python package is not installed."
        if not model_ok:
            return (
                True,
                False,
                f"Configured Piper voice '{self.voice_label}' is missing. "
                "Run `python -m app.speech.setup_models --tts piper`.",
            )
        return True, True, None

    def load(self) -> None:
        if self._voice is not None:
            return
        dep_ok, model_ok, err = self.check_availability()
        if not dep_ok or not model_ok:
            raise SpeechUnavailable(
                f"Piper not ready (model={self._model_path}, config={self._config_path}): {err}",
                err,
            )

        try:
            from piper import PiperVoice
        except ImportError as exc:
            raise SpeechUnavailable(
                f"Failed to import piper: {exc}",
                "The 'piper-tts' package could not be imported.",
            ) from exc

        try:
            self._voice = PiperVoice.load(str(self._model_path), config_path=str(self._config_path))
            log.info("Loaded Piper voice '%s'", self.voice_label)
        except Exception as exc:
            self._voice = None
            raise SpeechUnavailable(
                f"Failed to load Piper voice '{self.voice_label}': {exc}",
                f"Failed to load Piper voice '{self.voice_label}'.",
            ) from exc

    def synthesize(
        self,
        text: str,
        output_path: Path | None,
        speed: float | None = None,
    ) -> TTSResult:
        if output_path is None:
            raise ValueError("PiperProvider requires an output_path")
        if self._voice is None:
            self.load()

        from piper import SynthesisConfig

        effective_speed = float(speed if speed is not None else self._cfg.speed)
        length_scale = round(max(0.5, min(2.0, 1.0 / effective_speed)), 3)
        syn_config = SynthesisConfig(length_scale=length_scale)

        started = time.perf_counter()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = output_path.with_suffix(".tmp.wav")
        try:
            with wave.open(str(tmp_path), "wb") as wf:
                self._voice.synthesize_wav(text, wf, syn_config=syn_config)
            tmp_path.replace(output_path)
        except Exception as exc:
            raise SpeechError(
                f"Piper synthesis failed: {exc}",
                "Failed to synthesize audio with Piper.",
            ) from exc
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

        elapsed_ms = int(round((time.perf_counter() - started) * 1000))
        return TTSResult(
            mode="audio",
            provider=self.name,
            voice=self.voice_label,
            audio_path=output_path,
            language="en-US",
            rate=effective_speed,
            cached=False,
            processing_time_ms=elapsed_ms,
        )

    def unload(self) -> None:
        if self._voice is not None:
            self._voice = None
            gc.collect()
            log.info("Unloaded Piper voice '%s'", self.voice_label)
