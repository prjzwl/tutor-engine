# Project Context

**Objective:** Small local AI learning platform demonstrating that a local Ollama LLM follows module roles, instructions, restrictions and three global policies. Specification: `MASTERPROMPT.md`.

**Main requirements:** two modules (Socratic coding tutor with an app-controlled `solved` flag; interview prep with structured LLM evaluation and backend-enforced threshold); three global policy files; module registration via `config/skills.yaml`; backend-only LLM config; in-memory sessions; vanilla frontend that exposes no developer configuration.

**Stack:** Python 3.13, FastAPI, Uvicorn, Pydantic, PyYAML, httpx, python-dotenv, uv. Ollama (`/api/chat`). Vanilla HTML/CSS/JS.

**Constraints:** no LangChain/vector DB/embeddings/external LLM APIs/auth/DB/code execution; no automatic model downloads; keep lightweight; no comprehensive test suite.

**Current implementation state:** see `PROGRESS.md` and `TASKS.md`.

**Environment notes:** `uv` may not be installed system-wide; it was bootstrapped in a temporary venv. Default model `qwen2.5:3b` (CPU only; replies take tens of seconds). Git remote: `git@github.com:prjzwl/tutor-engine.git` (branch `main`).

## Iteration 2 (`MASTERPROMPT2.md`)

**Objective:** Extend the existing platform with a third data-driven module (`english_speaking_tutor`) and a modular speech pipeline (STT + TTS providers decoupled from lesson logic).

**New requirements:**
- Third module `english_speaking_tutor` with three learning modes: Listen & Repeat (deterministic transcript word matching, no LLM), Guided Conversation (Ollama + STT/TTS), and Independent Roleplay Assessment (structured LLM evaluation + backend threshold).
- Modular speech layer (`app/speech/`) configured in `config/speech.yaml`:
  - STT adapters: `faster-whisper` (`small.en`, CPU `int8`) and `whisper.cpp` (`distil-medium.en` / `ggml-medium-32-2.en.bin`).
  - TTS adapters: `kokoro` (`af_heart`, primary), `piper-tts` (`en_US-lessac-medium`), and explicit `browser` TTS capability.
- Explicit model download/setup (`app/speech/setup_models.py`), no silent startup downloads, browser `MediaRecorder` + FFmpeg audio normalization, developer speech diagnostics tab in frontend.
- Target environment: openSUSE Leap 16.0 (CPU only, no CUDA; `ffmpeg`, `ffprobe`, `cmake`, `gcc`/`g++` installed; `espeak-ng` RPM absent from host, bundled `espeakng-loader` handles Python runtime G2P inside `.venv`).

## Iteration 3 (Runtime AI Provider Selection — Ollama & Google Gemini)

**Objective:** Support runtime selection between local `ollama` (`qwen2.5:3b`, default) and cloud `gemini` (`gemini-3.8-flash` via Google AI Studio REST v1beta) across all learning modules without altering module prompts, evaluation logic, or independent STT/TTS speech providers.

**Key requirements:** `config/ai.yaml`, backend-only `GEMINI_API_KEY` in gitignored `.env` (+ empty entry in `.env.example`), provider-independent `app/llm/` interface/adapters/manager, `/api/ai/providers` & `/api/ai/health`, per-session `ai_provider` pinning, zero silent fallback, and home-page UI selector + pinned-provider indicator.
