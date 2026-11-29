"""Audio upload validation, FFmpeg normalization to 16 kHz mono WAV, and safe temp cleanup."""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.config_loader import AudioConfig
from app.speech.errors import AudioTooLargeError, AudioValidationError, SpeechError
from app.speech.model_manager import resolve_project_path

log = logging.getLogger("speech.audio")

ALLOWED_MIME_TYPES = {
    "audio/webm",
    "video/webm",
    "audio/ogg",
    "application/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/vnd.wave",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/x-m4a",
    "audio/aac",
    "audio/flac",
    "audio/x-flac",
    "application/octet-stream",
}


def validate_upload_metadata(raw_bytes: bytes, content_type: str | None, audio_cfg: AudioConfig) -> None:
    if not raw_bytes:
        raise AudioValidationError("Empty audio upload", "Recorded audio is empty. Please record again.")

    max_bytes = audio_cfg.max_upload_size_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise AudioTooLargeError(
            f"Audio upload size {len(raw_bytes)} exceeds limit {max_bytes}",
            f"Audio upload is too large (max {audio_cfg.max_upload_size_mb} MB).",
        )

    base_mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if base_mime and base_mime not in ALLOWED_MIME_TYPES:
        raise AudioValidationError(
            f"Unsupported audio MIME type: {base_mime}",
            "Unsupported audio format. Please record using browser audio (WebM/WAV/OGG).",
        )


def _probe_audio_duration(path: Path, max_duration: int) -> None:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_type",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
    except subprocess.TimeoutExpired as exc:
        raise AudioValidationError("ffprobe timed out", "Uploaded audio could not be inspected.") from exc

    if proc.returncode != 0:
        raise AudioValidationError(
            f"ffprobe failed on {path.name}: {(proc.stderr or '').strip()[:200]}",
            "Uploaded file is not a valid audio recording.",
        )

    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        raise AudioValidationError(f"Invalid ffprobe JSON: {exc}", "Could not validate uploaded audio.") from exc

    streams = data.get("streams") or []
    if not streams:
        raise AudioValidationError("No audio stream found in upload", "Recording contains no audio track.")

    duration_raw = (data.get("format") or {}).get("duration")
    if duration_raw is not None:
        try:
            duration = float(duration_raw)
        except (TypeError, ValueError):
            duration = 0.0
        if duration <= 0.0:
            raise AudioValidationError("Audio duration <= 0", "Recording appears empty. Please record again.")
        if duration > max_duration:
            raise AudioTooLargeError(
                f"Audio duration {duration:.2f}s exceeds max {max_duration}s",
                f"Recording is too long (max {max_duration} seconds).",
            )


def _normalize_to_wav(src_path: Path, dst_path: Path, audio_cfg: AudioConfig) -> None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise SpeechError(
            "ffmpeg executable not found in PATH",
            "Server audio converter (ffmpeg) is not installed.",
        )

    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-i",
        str(src_path),
        "-vn",
        "-ac",
        str(audio_cfg.channels),
        "-ar",
        str(audio_cfg.sample_rate),
        "-sample_fmt",
        "s16",
        "-f",
        "wav",
        str(dst_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    except subprocess.TimeoutExpired as exc:
        raise SpeechError("ffmpeg timed out converting upload", "Audio conversion timed out.") from exc

    if proc.returncode != 0 or not dst_path.is_file() or dst_path.stat().st_size <= 44:
        stderr = (proc.stderr or "").strip()[:250]
        raise AudioValidationError(
            f"ffmpeg normalization failed ({proc.returncode}): {stderr}",
            "Could not decode the uploaded audio recording.",
        )


@contextmanager
def prepare_audio_wav(
    raw_bytes: bytes,
    content_type: str | None,
    audio_cfg: AudioConfig,
) -> Iterator[Path]:
    """Validate uploaded bytes, normalize to mono 16 kHz WAV, and clean up temp files."""
    validate_upload_metadata(raw_bytes, content_type, audio_cfg)

    temp_dir = resolve_project_path(audio_cfg.temporary_directory)
    temp_dir.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    raw_path = temp_dir / f"{token}.upload"
    wav_path = temp_dir / f"{token}.wav"

    try:
        raw_path.write_bytes(raw_bytes)
        _probe_audio_duration(raw_path, audio_cfg.max_duration_seconds)
        _normalize_to_wav(raw_path, wav_path, audio_cfg)
        yield wav_path
    finally:
        if audio_cfg.delete_after_processing:
            for p in (raw_path, wav_path):
                if p.exists():
                    try:
                        p.unlink()
                    except OSError as exc:
                        log.warning("Failed to remove temporary audio %s: %s", p.name, exc)
