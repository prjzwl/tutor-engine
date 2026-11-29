"""faster-whisper STT adapter."""
from __future__ import annotations

import gc
import logging
import time
from pathlib import Path
from typing import Any

from app.config_loader import FasterWhisperConfig
from app.speech.errors import SpeechError, SpeechUnavailable
from app.speech.model_manager import (
    find_faster_whisper_model_path,
    package_installed,
    resolve_project_path,
)
from app.speech.stt.base import STTProvider, STTResult

log = logging.getLogger("speech.stt.faster_whisper")


class FasterWhisperProvider(STTProvider):
    name = "faster_whisper"

    def __init__(self, cfg: FasterWhisperConfig) -> None:
        self._cfg = cfg
        self.model_label = cfg.model
        self._model_dir = resolve_project_path(cfg.model_dir)
        self._model: Any = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def check_availability(self) -> tuple[bool, bool, str | None]:
        dep_ok = package_installed("faster_whisper")
        model_path = find_faster_whisper_model_path(self._model_dir, self._cfg.model)
        model_ok = model_path is not None
        if not dep_ok:
            return False, model_ok, "The 'faster-whisper' Python package is not installed."
        if not model_ok and self._cfg.local_files_only:
            return (
                True,
                False,
                f"Configured faster-whisper model '{self._cfg.model}' is missing. "
                "Run `python -m app.speech.setup_models --stt faster_whisper`.",
            )
        return True, model_ok, None

    def load(self) -> None:
        if self._model is not None:
            return
        dep_ok, model_ok, err = self.check_availability()
        if not dep_ok or (not model_ok and self._cfg.local_files_only):
            raise SpeechUnavailable(f"faster-whisper not ready (dir={self._model_dir}): {err}", err)

        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise SpeechUnavailable(
                f"Failed to import faster_whisper: {exc}",
                "The 'faster-whisper' package could not be imported.",
            ) from exc

        model_path = find_faster_whisper_model_path(self._model_dir, self._cfg.model)
        target = str(model_path) if model_path is not None else self._cfg.model
        try:
            self._model = WhisperModel(
                target,
                device=self._cfg.device,
                compute_type=self._cfg.compute_type,
                download_root=str(self._model_dir),
                local_files_only=self._cfg.local_files_only,
            )
            log.info(
                "Loaded faster-whisper model '%s' (device=%s, compute_type=%s)",
                self._cfg.model,
                self._cfg.device,
                self._cfg.compute_type,
            )
        except Exception as exc:
            self._model = None
            raise SpeechUnavailable(
                f"Failed to initialize faster-whisper '{self._cfg.model}': {exc}",
                f"Failed to load faster-whisper model '{self._cfg.model}'.",
            ) from exc

    def transcribe(self, audio_path: Path) -> STTResult:
        if self._model is None:
            self.load()
        started = time.perf_counter()
        try:
            segments, info = self._model.transcribe(
                str(audio_path),
                language=self._cfg.language,
                beam_size=self._cfg.beam_size,
                vad_filter=False,
            )
            text = " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip()).strip()
        except Exception as exc:
            raise SpeechError(
                f"faster-whisper transcription failed: {exc}",
                "Speech recognition failed. Please try recording again.",
            ) from exc

        elapsed_ms = int(round((time.perf_counter() - started) * 1000))
        duration = getattr(info, "duration", None)
        language = getattr(info, "language", None) or self._cfg.language
        return STTResult(
            text=text,
            language=language,
            duration=round(float(duration), 3) if duration is not None else None,
            provider=self.name,
            model=self.model_label,
            processing_time_ms=elapsed_ms,
        )

    def unload(self) -> None:
        if self._model is not None:
            self._model = None
            gc.collect()
            log.info("Unloaded faster-whisper model '%s'", self._cfg.model)
