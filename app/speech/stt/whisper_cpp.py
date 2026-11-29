"""whisper.cpp CLI STT adapter."""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import time
import uuid
import wave
from pathlib import Path

from app.config_loader import WhisperCppConfig
from app.speech.errors import SpeechError, SpeechUnavailable
from app.speech.model_manager import resolve_project_path
from app.speech.stt.base import STTProvider, STTResult

log = logging.getLogger("speech.stt.whisper_cpp")
_BLANK_RE = re.compile(r"\[BLANK_AUDIO\]|\[SILENCE\]", re.IGNORECASE)


def _wav_duration(path: Path) -> float | None:
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return round(frames / rate, 3)
    except Exception:
        return None
    return None


class WhisperCppProvider(STTProvider):
    name = "whisper_cpp"

    def __init__(self, cfg: WhisperCppConfig) -> None:
        self._cfg = cfg
        self._exe = resolve_project_path(cfg.executable)
        self._model = resolve_project_path(cfg.model)
        self.model_label = Path(cfg.model).name
        self._ready = False

    @property
    def is_loaded(self) -> bool:
        return self._ready

    def check_availability(self) -> tuple[bool, bool, str | None]:
        exe_ok = self._exe.is_file() and os.access(self._exe, os.X_OK)
        model_ok = self._model.is_file() and self._model.stat().st_size > 0
        if not exe_ok:
            return (
                False,
                model_ok,
                "The whisper.cpp executable is missing or not built. Build tools/whisper.cpp first.",
            )
        if not model_ok:
            return (
                True,
                False,
                f"Configured whisper.cpp model '{self.model_label}' is missing. "
                "Run `python -m app.speech.setup_models --stt whisper_cpp`.",
            )
        return True, True, None

    def load(self) -> None:
        dep_ok, model_ok, err = self.check_availability()
        if not dep_ok or not model_ok:
            self._ready = False
            raise SpeechUnavailable(
                f"whisper.cpp not ready (exe={self._exe}, model={self._model}): {err}",
                err,
            )
        self._ready = True
        log.info("Verified whisper.cpp executable and model '%s'", self.model_label)

    def transcribe(self, audio_path: Path) -> STTResult:
        if not self._ready:
            self.load()

        out_prefix = audio_path.parent / f"{audio_path.stem}_{uuid.uuid4().hex[:8]}"
        json_out = out_prefix.with_suffix(".json")
        cmd = [
            str(self._exe),
            "-m",
            str(self._model),
            "-f",
            str(audio_path),
            "-l",
            self._cfg.language,
            "-t",
            str(self._cfg.threads),
            "-oj",
            "-of",
            str(out_prefix),
        ]

        started = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self._cfg.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise SpeechError(
                f"whisper.cpp timed out after {self._cfg.timeout_seconds}s",
                "Speech recognition timed out. Please try a shorter recording.",
            ) from exc
        except OSError as exc:
            raise SpeechUnavailable(
                f"Failed to invoke whisper.cpp binary {self._exe}: {exc}",
                "Could not start the whisper.cpp recognizer.",
            ) from exc

        elapsed_ms = int(round((time.perf_counter() - started) * 1000))
        try:
            if proc.returncode != 0:
                stderr = (proc.stderr or "").strip()[:300]
                raise SpeechError(
                    f"whisper.cpp exited with {proc.returncode}: {stderr}",
                    "Speech recognition failed while processing the audio.",
                )

            if json_out.is_file():
                text = self._parse_json_output(json_out)
            else:
                text = _BLANK_RE.sub("", proc.stdout or "").strip()
        finally:
            try:
                if json_out.is_file():
                    json_out.unlink()
            except OSError:
                pass

        return STTResult(
            text=text,
            language=self._cfg.language,
            duration=_wav_duration(audio_path),
            provider=self.name,
            model=self.model_label,
            processing_time_ms=elapsed_ms,
        )

    @staticmethod
    def _parse_json_output(path: Path) -> str:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SpeechError(
                f"Invalid JSON emitted by whisper.cpp: {exc}",
                "Speech recognition produced unreadable output.",
            ) from exc
        segments = payload.get("transcription") or []
        parts = []
        for seg in segments:
            if isinstance(seg, dict):
                raw = str(seg.get("text", "")).strip()
                cleaned = _BLANK_RE.sub("", raw).strip()
                if cleaned:
                    parts.append(cleaned)
        return " ".join(parts).strip()

    def unload(self) -> None:
        self._ready = False
