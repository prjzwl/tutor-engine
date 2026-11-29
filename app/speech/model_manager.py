"""Shared model path resolution, existence checks, and disk-usage reporting."""
from __future__ import annotations

import importlib.util
import shutil
from dataclasses import dataclass
from pathlib import Path

from app.config_loader import BASE_DIR, SpeechSettings, resolve_inside


@dataclass(frozen=True)
class ProviderHealth:
    provider: str
    model_or_voice: str
    dependency_available: bool
    model_available: bool
    loaded: bool
    error: str | None = None


def resolve_project_path(relative_path: str) -> Path:
    """Resolve a path strictly inside the project root."""
    return resolve_inside(BASE_DIR, relative_path)


def package_installed(module_name: str) -> bool:
    """Check whether a Python package can be found without importing heavy weights."""
    return importlib.util.find_spec(module_name) is not None


def binary_installed(name: str) -> str | None:
    return shutil.which(name)


def path_disk_size_bytes(path: Path) -> int:
    """Return total byte size of a file or directory (0 if absent)."""
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    total = 0
    for child in path.rglob("*"):
        if child.is_file():
            try:
                total += child.stat().st_size
            except OSError:
                pass
    return total


def format_size_mb(size_bytes: int) -> float:
    return round(size_bytes / (1024 * 1024), 2)


def find_faster_whisper_model_path(model_dir: Path, model_name: str) -> Path | None:
    """Locate a locally downloaded CTranslate2 faster-whisper model directory."""
    direct = model_dir / model_name
    if (direct / "model.bin").is_file():
        return direct
    # Also support Hugging Face hub cache layout if snapshot_download used cache_dir
    for candidate in sorted(model_dir.glob(f"models--*faster-whisper*{model_name}*/snapshots/*/model.bin")):
        if candidate.is_file():
            return candidate.parent
    # Also allow explicit directory path relative to model_dir
    if Path(model_name).is_dir() and (Path(model_name) / "model.bin").is_file():
        return Path(model_name)
    return None


def kokoro_required_files(model_dir: Path, voice: str) -> dict[str, Path]:
    return {
        "config": model_dir / "config.json",
        "model": model_dir / "kokoro-v1_0.pth",
        "voice": model_dir / "voices" / f"{voice}.pt",
    }


def summarize_model_storage(cfg: SpeechSettings) -> dict[str, dict[str, object]]:
    """Return sanitized disk-usage summary (no absolute host paths)."""
    fw_cfg = cfg.stt.providers.faster_whisper
    fw_dir = resolve_project_path(fw_cfg.model_dir)
    fw_path = find_faster_whisper_model_path(fw_dir, fw_cfg.model)

    wcpp_cfg = cfg.stt.providers.whisper_cpp
    wcpp_model = resolve_project_path(wcpp_cfg.model)

    kokoro_cfg = cfg.tts.providers.kokoro
    kokoro_dir = resolve_project_path(kokoro_cfg.model_dir)

    piper_cfg = cfg.tts.providers.piper
    piper_model = resolve_project_path(piper_cfg.model)
    piper_config = resolve_project_path(piper_cfg.config)

    return {
        "stt": {
            "faster_whisper": {
                "model": fw_cfg.model,
                "ready": fw_path is not None,
                "size_mb": format_size_mb(path_disk_size_bytes(fw_path)) if fw_path else 0.0,
            },
            "whisper_cpp": {
                "model": Path(wcpp_cfg.model).name,
                "ready": wcpp_model.is_file(),
                "size_mb": format_size_mb(path_disk_size_bytes(wcpp_model)),
            },
        },
        "tts": {
            "kokoro": {
                "voice": kokoro_cfg.voice,
                "ready": all(p.is_file() for p in kokoro_required_files(kokoro_dir, kokoro_cfg.voice).values()),
                "size_mb": format_size_mb(path_disk_size_bytes(kokoro_dir)),
            },
            "piper": {
                "model": Path(piper_cfg.model).name,
                "ready": piper_model.is_file() and piper_config.is_file(),
                "size_mb": format_size_mb(path_disk_size_bytes(piper_model) + path_disk_size_bytes(piper_config)),
            },
        },
    }
