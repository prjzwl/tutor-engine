"""Kokoro TTS adapter (local weights, offline-safe KModel + KPipeline)."""
from __future__ import annotations

import gc
import logging
import time
from pathlib import Path
from typing import Any

from app.config_loader import KokoroConfig
from app.speech.errors import SpeechError, SpeechUnavailable
from app.speech.model_manager import (
    kokoro_required_files,
    package_installed,
    resolve_project_path,
)
from app.speech.tts.base import TTSProvider, TTSResult

log = logging.getLogger("speech.tts.kokoro")
KOKORO_SAMPLE_RATE = 24000


class KokoroProvider(TTSProvider):
    name = "kokoro"
    mode = "audio"

    def __init__(self, cfg: KokoroConfig) -> None:
        self._cfg = cfg
        self.voice_label = cfg.voice
        self._model_dir = resolve_project_path(cfg.model_dir)
        self._pipeline: Any = None
        self._voice_tensor: Any = None

    @property
    def is_loaded(self) -> bool:
        return self._pipeline is not None

    def check_availability(self) -> tuple[bool, bool, str | None]:
        dep_ok = package_installed("kokoro") and package_installed("soundfile")
        files = kokoro_required_files(self._model_dir, self._cfg.voice)
        missing = [k for k, p in files.items() if not p.is_file()]
        model_ok = not missing
        if not dep_ok:
            return False, model_ok, "The 'kokoro' or 'soundfile' package is not installed."
        if not model_ok:
            return (
                True,
                False,
                f"Configured Kokoro model or voice '{self._cfg.voice}' is missing ({', '.join(missing)}). "
                "Run `python -m app.speech.setup_models --tts kokoro`.",
            )
        return True, True, None

    def load(self) -> None:
        if self._pipeline is not None:
            return
        dep_ok, model_ok, err = self.check_availability()
        if not dep_ok or not model_ok:
            raise SpeechUnavailable(f"Kokoro not ready (dir={self._model_dir}): {err}", err)

        files = kokoro_required_files(self._model_dir, self._cfg.voice)
        try:
            import torch
            from kokoro import KModel, KPipeline
        except ImportError as exc:
            raise SpeechUnavailable(
                f"Failed to import kokoro dependencies: {exc}",
                "Kokoro TTS dependencies could not be imported.",
            ) from exc

        try:
            device = "cpu" if self._cfg.device == "auto" else self._cfg.device
            kmodel = (
                KModel(repo_id="hexgrad/Kokoro-82M", config=str(files["config"]), model=str(files["model"]))
                .to(device)
                .eval()
            )
            pipeline = KPipeline(lang_code=self._cfg.lang_code, model=kmodel, repo_id="hexgrad/Kokoro-82M")
            voice_tensor = torch.load(str(files["voice"]), map_location=device, weights_only=True)
            self._pipeline = pipeline
            self._voice_tensor = voice_tensor
            log.info("Loaded Kokoro model with voice '%s' (device=%s)", self._cfg.voice, device)
        except Exception as exc:
            self._pipeline = None
            self._voice_tensor = None
            raise SpeechUnavailable(
                f"Failed to load Kokoro model: {exc}",
                "Failed to load the Kokoro TTS voice model.",
            ) from exc

    def synthesize(
        self,
        text: str,
        output_path: Path | None,
        speed: float | None = None,
    ) -> TTSResult:
        if output_path is None:
            raise ValueError("KokoroProvider requires an output_path")
        if self._pipeline is None:
            self.load()

        import numpy as np
        import soundfile as sf

        effective_speed = float(speed if speed is not None else self._cfg.speed)
        started = time.perf_counter()
        chunks: list[np.ndarray] = []
        try:
            generator = self._pipeline(text, voice=self._voice_tensor, speed=effective_speed)
            for _gs, _ps, audio in generator:
                if audio is None:
                    continue
                if hasattr(audio, "detach"):
                    arr = audio.detach().cpu().numpy()
                else:
                    arr = np.asarray(audio)
                arr = np.asarray(arr, dtype=np.float32).reshape(-1)
                if arr.size > 0:
                    chunks.append(arr)
        except Exception as exc:
            raise SpeechError(
                f"Kokoro synthesis failed: {exc}",
                "Failed to synthesize audio with Kokoro.",
            ) from exc

        if not chunks:
            raise SpeechError("Kokoro produced empty audio", "Generated audio was empty.")

        combined = np.concatenate(chunks)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = output_path.with_suffix(".tmp.wav")
        try:
            sf.write(str(tmp_path), combined, KOKORO_SAMPLE_RATE, subtype="PCM_16", format="WAV")
            tmp_path.replace(output_path)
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
            language=self._cfg.language,
            rate=effective_speed,
            cached=False,
            processing_time_ms=elapsed_ms,
        )

    def unload(self) -> None:
        if self._pipeline is not None or self._voice_tensor is not None:
            self._pipeline = None
            self._voice_tensor = None
            gc.collect()
            log.info("Unloaded Kokoro model")
