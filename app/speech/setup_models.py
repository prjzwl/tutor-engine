"""Explicit CLI tool for checking speech dependencies and downloading missing models.

Usage:
  .venv/bin/python -m app.speech.setup_models --check
  .venv/bin/python -m app.speech.setup_models --all
  .venv/bin/python -m app.speech.setup_models --stt faster_whisper --tts kokoro
"""
from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

from app.config_loader import BASE_DIR, SpeechSettings, load_speech_settings
from app.speech.model_manager import (
    binary_installed,
    find_faster_whisper_model_path,
    format_size_mb,
    kokoro_required_files,
    package_installed,
    path_disk_size_bytes,
    resolve_project_path,
)


def _download_hf_file(repo_id: str, filename: str, local_dir: Path, force: bool = False) -> Path:
    from huggingface_hub import hf_hub_download

    target = local_dir / filename
    if target.is_file() and target.stat().st_size > 0 and not force:
        return target
    local_dir.mkdir(parents=True, exist_ok=True)
    downloaded = Path(
        hf_hub_download(
            repo_id=repo_id,
            filename=filename,
            local_dir=str(local_dir),
            force_download=force,
        )
    )
    if not downloaded.is_file() or downloaded.stat().st_size == 0:
        raise RuntimeError(f"Downloaded file invalid: {downloaded}")
    return downloaded


def check_environment(cfg: SpeechSettings) -> int:
    print("=== System Dependencies ===")
    for bin_name in ("ffmpeg", "ffprobe", "cmake", "g++", "espeak-ng"):
        found = binary_installed(bin_name)
        print(f"  {bin_name:<12}: {found or 'MISSING'}")

    print("\n=== Python Packages ===")
    for pkg in ("faster_whisper", "kokoro", "soundfile", "piper", "huggingface_hub", "multipart"):
        print(f"  {pkg:<16}: {'installed' if package_installed(pkg) else 'MISSING'}")

    print("\n=== Speech Models & Tools ===")
    fw_cfg = cfg.stt.providers.faster_whisper
    fw_dir = resolve_project_path(fw_cfg.model_dir)
    fw_path = find_faster_whisper_model_path(fw_dir, fw_cfg.model)
    fw_size = format_size_mb(path_disk_size_bytes(fw_path)) if fw_path else 0.0
    print(f"  faster_whisper ({fw_cfg.model}): {'READY' if fw_path else 'MISSING'} ({fw_size} MB) -> {fw_path or (fw_dir / fw_cfg.model)}")

    wcpp_cfg = cfg.stt.providers.whisper_cpp
    wcpp_exe = resolve_project_path(wcpp_cfg.executable)
    wcpp_model = resolve_project_path(wcpp_cfg.model)
    wcpp_size = format_size_mb(path_disk_size_bytes(wcpp_model))
    print(f"  whisper.cpp exe          : {'READY' if wcpp_exe.is_file() else 'MISSING'} -> {wcpp_exe}")
    print(f"  whisper.cpp model        : {'READY' if wcpp_model.is_file() else 'MISSING'} ({wcpp_size} MB) -> {wcpp_model}")

    kokoro_cfg = cfg.tts.providers.kokoro
    kokoro_dir = resolve_project_path(kokoro_cfg.model_dir)
    k_files = kokoro_required_files(kokoro_dir, kokoro_cfg.voice)
    k_ready = all(p.is_file() for p in k_files.values())
    k_size = format_size_mb(path_disk_size_bytes(kokoro_dir))
    print(f"  kokoro ({kokoro_cfg.voice})       : {'READY' if k_ready else 'MISSING'} ({k_size} MB) -> {kokoro_dir}")

    piper_cfg = cfg.tts.providers.piper
    p_model = resolve_project_path(piper_cfg.model)
    p_cfg = resolve_project_path(piper_cfg.config)
    p_ready = p_model.is_file() and p_cfg.is_file()
    p_size = format_size_mb(path_disk_size_bytes(p_model) + path_disk_size_bytes(p_cfg))
    print(f"  piper ({p_model.stem}) : {'READY' if p_ready else 'MISSING'} ({p_size} MB) -> {p_model.parent}")
    return 0


def setup_faster_whisper(cfg: SpeechSettings, force: bool = False) -> None:
    from huggingface_hub import snapshot_download

    fw_cfg = cfg.stt.providers.faster_whisper
    fw_dir = resolve_project_path(fw_cfg.model_dir)
    existing = find_faster_whisper_model_path(fw_dir, fw_cfg.model)
    if existing is not None and not force:
        print(f"[faster_whisper] Already present: {existing} ({format_size_mb(path_disk_size_bytes(existing))} MB)")
        return

    repo_id = f"Systran/faster-whisper-{fw_cfg.model}" if "/" not in fw_cfg.model else fw_cfg.model
    dest = fw_dir / fw_cfg.model
    dest.mkdir(parents=True, exist_ok=True)
    print(f"[faster_whisper] Downloading {repo_id} -> {dest}")
    snapshot_download(repo_id=repo_id, local_dir=str(dest), force_download=force)
    if not (dest / "model.bin").is_file():
        raise RuntimeError(f"Expected model.bin missing after download in {dest}")
    print(f"[faster_whisper] Stored at {dest} ({format_size_mb(path_disk_size_bytes(dest))} MB)")


def setup_whisper_cpp_model(cfg: SpeechSettings, force: bool = False) -> None:
    wcpp_cfg = cfg.stt.providers.whisper_cpp
    target = resolve_project_path(wcpp_cfg.model)
    if target.is_file() and target.stat().st_size > 0 and not force:
        print(f"[whisper_cpp] Model already present: {target} ({format_size_mb(path_disk_size_bytes(target))} MB)")
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    filename = target.name
    # Map ggml-medium-32-2.en.bin -> distil-whisper/distil-medium.en
    repo_id = "distil-whisper/distil-medium.en"
    print(f"[whisper_cpp] Downloading {repo_id}/{filename} -> {target}")
    downloaded = _download_hf_file(repo_id, filename, target.parent, force=force)
    if downloaded != target:
        downloaded.replace(target)
    print(f"[whisper_cpp] Stored at {target} ({format_size_mb(path_disk_size_bytes(target))} MB)")


def setup_kokoro(cfg: SpeechSettings, force: bool = False) -> None:
    k_cfg = cfg.tts.providers.kokoro
    k_dir = resolve_project_path(k_cfg.model_dir)
    repo_id = "hexgrad/Kokoro-82M"
    needed = ["config.json", "kokoro-v1_0.pth", f"voices/{k_cfg.voice}.pt"]
    for rel in needed:
        dest = k_dir / rel
        if dest.is_file() and dest.stat().st_size > 0 and not force:
            print(f"[kokoro] Already present: {dest} ({format_size_mb(path_disk_size_bytes(dest))} MB)")
            continue
        print(f"[kokoro] Downloading {repo_id}/{rel} -> {dest}")
        _download_hf_file(repo_id, rel, k_dir, force=force)
    print(f"[kokoro] Ready at {k_dir} (total {format_size_mb(path_disk_size_bytes(k_dir))} MB)")


def setup_piper(cfg: SpeechSettings, force: bool = False) -> None:
    p_cfg = cfg.tts.providers.piper
    model_path = resolve_project_path(p_cfg.model)
    config_path = resolve_project_path(p_cfg.config)
    card_path = model_path.parent / "MODEL_CARD"

    if model_path.is_file() and config_path.is_file() and not force:
        size_mb = format_size_mb(path_disk_size_bytes(model_path) + path_disk_size_bytes(config_path))
        print(f"[piper] Already present: {model_path} ({size_mb} MB)")
        return

    model_path.parent.mkdir(parents=True, exist_ok=True)
    voice_name = model_path.stem  # e.g. en_US-lessac-medium
    parts = voice_name.split("-")
    if len(parts) < 3:
        raise RuntimeError(f"Cannot derive rhasspy/piper-voices path from voice name '{voice_name}'")
    locale, speaker, quality = parts[0], parts[1], "-".join(parts[2:])
    lang_family = locale.split("_")[0]
    base_url = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{lang_family}/{locale}/{speaker}/{quality}"

    downloads = [
        (f"{base_url}/{voice_name}.onnx", model_path),
        (f"{base_url}/{voice_name}.onnx.json", config_path),
        (f"{base_url}/MODEL_CARD", card_path),
    ]
    for url, dest in downloads:
        if dest.is_file() and dest.stat().st_size > 0 and not force:
            continue
        print(f"[piper] Downloading {url} -> {dest}")
        tmp = dest.with_suffix(dest.suffix + ".part")
        urllib.request.urlretrieve(url, tmp)
        if not tmp.is_file() or tmp.stat().st_size == 0:
            raise RuntimeError(f"Download failed or empty: {url}")
        tmp.replace(dest)

    size_mb = format_size_mb(path_disk_size_bytes(model_path) + path_disk_size_bytes(config_path))
    print(f"[piper] Ready at {model_path.parent} ({size_mb} MB)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check dependencies and download speech models.")
    parser.add_argument("--check", action="store_true", help="Check installed tools, packages, and model status.")
    parser.add_argument("--all", action="store_true", help="Download all configured STT and TTS models.")
    parser.add_argument("--stt", choices=["faster_whisper", "whisper_cpp"], action="append", default=[])
    parser.add_argument("--tts", choices=["kokoro", "piper"], action="append", default=[])
    parser.add_argument("--force", action="store_true", help="Re-download even if files already exist.")
    args = parser.parse_args(argv)

    cfg = load_speech_settings()

    if args.check or (not args.all and not args.stt and not args.tts):
        check_environment(cfg)
        if not args.all and not args.stt and not args.tts:
            return 0

    stt_targets = ["faster_whisper", "whisper_cpp"] if args.all else args.stt
    tts_targets = ["kokoro", "piper"] if args.all else args.tts

    for stt in stt_targets:
        if stt == "faster_whisper":
            setup_faster_whisper(cfg, force=args.force)
        elif stt == "whisper_cpp":
            setup_whisper_cpp_model(cfg, force=args.force)

    for tts in tts_targets:
        if tts == "kokoro":
            setup_kokoro(cfg, force=args.force)
        elif tts == "piper":
            setup_piper(cfg, force=args.force)

    print("\nSetup finished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
