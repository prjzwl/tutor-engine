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

**Stage:** Phase 2 complete — modular speech interfaces, provider adapters/managers, `config/speech.yaml`, audio utils, transcript evaluator, `setup_models.py`, and `/api/speech/*` endpoints implemented and verified.

**Verified (Phase 1 & 2):**
- Baseline `build_context()` loads existing `socratic_coding_tutor` and `interview_prep`.
- `load_speech_settings()` validates `config/speech.yaml` with `extra="forbid"` and path containment checks.
- `evaluate_repeat()` verified on exact match, contractions (`I'm` -> `I am`), missing words, extra words, substitutions, and empty transcripts.
- FastAPI ASGI checks verified: `/api/health`, `/api/modules`, `/api/speech/health`, `/api/speech/providers`, `/api/speech/audio/*` validation/404, empty `/api/speech/transcribe` rejection (400), and graceful startup without downloaded models.
- `uv` bootstrapped in `/tmp/uv-tool-venv` and `python-multipart` added to `pyproject.toml`/`uv.lock` for FastAPI file uploads.

**Next recommended action:** Execute Phase 3 (install `faster-whisper`, `kokoro`, `piper-tts`, `soundfile`, `huggingface-hub` with CPU-only PyTorch; clone and build `whisper.cpp`; download models; check `espeak-ng`; smoke-test all 4 adapters).
