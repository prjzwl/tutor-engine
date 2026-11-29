# Progress

**Stage:** Implementation complete; manually verified via API against local Ollama (`qwen2.5:3b`).

**Verified:** uv venv/sync; FastAPI starts; Ollama reachable and model detected; both modules listed; session create/get/clear/delete; strict request validation (unknown module/item, extra fields, non-bool solved, blank message); tutor refuses full code when `solved=false` and provides it when `solved=true`; interview returns validated structured evaluation, backend threshold (72 >= 70 accepted, 0 rejected); sessions gone after restart; frontend served (HTTP 200).

**Known issues / limitations:**
- Frontend JS was not exercised in a real browser during this session.
- Small model quirks: it sometimes copies example text verbatim in interview feedback (e.g. a wrong answer got the "no technical content" example text with score 0). A larger model or more varied examples would improve this.
- CPU inference is slow (first request ~3 min, later faster); `request_timeout` is 300 s.
- Tutor code-limit check cannot detect solutions explained in prose.

**Next recommended action:** click through the UI in a browser; try other models via `OLLAMA_MODEL`; diversify interview examples.

---

## Iteration 2 (`MASTERPROMPT2.md`)

**Stage:** Phase 3 complete — all speech Python dependencies installed (CPU-only PyTorch), `whisper.cpp` compiled, all models downloaded, and all 4 STT/TTS adapters verified offline.

**Verified (Phase 3):**
- `uv sync` installed `torch==2.15.0+cpu` (no CUDA/NVIDIA packages), `faster-whisper==1.2.1`, `av==16.1.0`, `kokoro==0.9.4`, `misaki==0.9.4`, `en-core-web-sm==3.8.0`, `espeakng-loader==0.2.4`, `piper-tts==1.8.0`, `soundfile==0.14.0`, `huggingface-hub==2.5.0`.
- `whisper.cpp` cloned to `tools/whisper.cpp` and compiled (`gcc` 15.3 + CMake Release) -> `tools/whisper.cpp/build/bin/whisper-cli` (82 MB directory).
- Models downloaded via `setup_models.py --all` (and re-run idempotently without re-downloading):
  - `models/stt/faster-whisper/small.en` (464 MB / 463.58 MiB)
  - `models/stt/whisper-cpp/ggml-medium-32-2.en.bin` (758 MB / 757.23 MiB)
  - `models/tts/kokoro/` (`config.json`, `kokoro-v1_0.pth`, `voices/af_heart.pt` — 313 MB / 312.56 MiB)
  - `models/tts/piper/` (`en_US-lessac-medium.onnx`, `.onnx.json`, `MODEL_CARD` — 61 MB / 60.28 MiB)
- Offline smoke tests (`"Hello, my name is John."`): Kokoro 1350 ms, Piper 121 ms, faster-whisper 3519 ms, whisper.cpp 19946 ms — all succeeded offline inside sandbox.
- Note: host system binary `espeak-ng` is missing (no root install run); `espeakng-loader` inside `.venv` handled Kokoro G2P fallback offline, and `sudo zypper install -y espeak-ng` is documented.

**Next recommended action:** Execute Phase 4 (`skill_loader` `speaking` kind, `skills/english_speaking_tutor/` YAML lessons/scenarios, `config/skills.yaml` registration, and `/api/speaking/*` Listen-and-Repeat backend).
