# Architecture

## Backend (`app/`)
- `main.py`: builds `AppContext` in the FastAPI lifespan (fails fast on `ConfigError`), checks Ollama/model at startup, maps `LLMError` to safe JSON errors, mounts `frontend/` at `/`. `python -m app.main` runs uvicorn with host/port from config.
- `config_loader.py`: validates `config/config.yaml` (Pydantic, extra=forbid), env overrides (`OLLAMA_MODEL`, `OLLAMA_BASE_URL`, `APP_HOST`, `APP_PORT`, `CONFIG_PATH`), `resolve_inside()` path guard.
- `skill_loader.py`: reads `config/skills.yaml`, skips disabled modules, validates each module folder (`skill.md`, `config.yaml`, `examples.yaml`, `policy.md`, content dir), loads items recursively (excluding `reference/`) and `problems/reference/<id>.yaml`. Module kind is `tutor`, `interview`, or `speaking` (from module config, never from the id).
- `policy_engine.py`: loads the three global policies in fixed order; advisory suspicious-input heuristic.
- `prompt_builder.py`: one system message (global policies, module policy, skill, config, examples filtered by solved state / speaking mode, selected item, application state, interview/speaking output format) + bounded history + wrapped user message.
- `llm/` (`base.py`, `errors.py`, `ollama.py`, `gemini.py`, `manager.py`, re-exported via `llm_manager.py`): provider-independent `LLMProvider` interface and `LLMManager` registry loaded from `config/ai.yaml` + `.env`. Supports runtime selection per session (`ollama` | `gemini`) with zero silent fallback.
- `response_validator.py`: shared leak check and JSON object extraction; tutor code-line cap while unsolved; interview & speaking roleplay JSON parsing/validation, backend score computation, and `accepted`/`passed = score >= threshold`; guided conversation JSON parser with graceful plain-text fallback.
- `session_manager.py`: in-memory sessions, bounded history, session cap, pinned `ai_provider`, optional `speaking_state`; `busy` flag blocks concurrent turns.
- `deps.py`: `AppContext`, lookup helpers, session serialization (including `ai_provider` & `ai_provider_label`).
- `api/`: `ai.py` (`GET /api/ai/providers`, `GET /api/ai/health`), `modules.py` (health, modules, items), `sessions.py` (create with `ai_provider` pinning, get/state/clear/delete), `chat.py` (tutor and interview turns routed via `session.ai_provider`), `speech.py` (speech health/providers/transcribe/synthesize/audio), `speaking.py` (speaking lessons, sessions with `ai_provider` pinning, Listen-and-Repeat, Guided Conversation text/voice + TTS, and Roleplay Assessment via `STTManager`, `TTSManager`, `LLMManager`, and `speech_evaluator`, zero direct provider imports). `schemas/`: strict request models, response models.

## Frontend (`frontend/`)
Static page, no framework. Module list, item list and chat UI are generated from API data. Model output rendered with text nodes only (small safe renderer for code fences/inline code). Solved toggle shown for modules with `has_solved_flag`; evaluation panel and retry/next for interview. `#view-speaking` provides tabs for `english_speaking_tutor` (`Listen & Repeat`, `Guided Conversation`, `Roleplay Assessment`) and `Speech Diagnostics` using browser `MediaRecorder`, HTML5 `<audio>`, and `window.speechSynthesis` fallback for `mode: "browser"`.

## Flow
skills.yaml -> loader -> Module objects (startup). Chat request -> validate (pydantic) -> session lookup -> state update (solved from request) -> build prompt -> Ollama -> validate -> store history -> response. Speaking repeat -> upload audio -> FFmpeg normalize (16 kHz mono WAV) -> STTManager -> `speech_evaluator` (`difflib`) -> feedback & backend progress. Speaking conversation/assess -> optional STT -> prompt_builder -> Ollama -> validator -> backend threshold / TTSManager.

## API
GET /api/health, GET /api/modules, GET /api/modules/{id}/items, POST /api/sessions, GET /api/sessions/{id}, POST /api/sessions/{id}/chat, PATCH /api/sessions/{id}/state, POST /api/sessions/{id}/clear, DELETE /api/sessions/{id}.
Speaking API (`app/api/speaking.py`): GET /api/modules/english_speaking_tutor/lessons, GET /api/modules/english_speaking_tutor/lessons/{lesson_id}, POST /api/speaking/sessions, GET /api/speaking/sessions/{id}, PATCH /api/speaking/sessions/{id}, POST /api/speaking/sessions/{id}/repeat, POST /api/speaking/sessions/{id}/conversation, POST /api/speaking/sessions/{id}/assess, DELETE /api/speaking/sessions/{id}.

## Speech Subsystem (`app/speech/` & `config/speech.yaml`)
- `config/speech.yaml` + `load_speech_settings()` (`app/config_loader.py`): validates STT (`faster_whisper` | `whisper_cpp`), TTS (`kokoro` | `piper` | `browser`), and audio limits (`16000 Hz`, mono, max 60s / 15 MB, temp/cache dirs inside repo).
- `app/speech/stt/base.py`: `STTProvider` ABC & `STTResult`. Adapters: `faster_whisper.py` (CTranslate2 local-only default, reused instance), `whisper_cpp.py` (safe `subprocess` arg-array execution of `whisper-cli -oj`).
- `app/speech/tts/base.py`: `TTSProvider` ABC & `TTSResult` (`mode: "audio" | "browser"`). Adapters: `kokoro.py` (local `KModel` + `KPipeline`), `piper.py` (`PiperVoice.load` ONNX), `browser.py` (explicit client speechSynthesis descriptor).
- `stt_manager.py` & `tts_manager.py`: instantiate only the configured provider, lock inference threads, cache deterministic TTS WAVs under `data/tts_cache/`, fail softly at startup without auto-downloading.
- `audio_utils.py`: validates MIME/size, probes duration with `ffprobe`, normalizes uploads to 16 kHz mono WAV via `ffmpeg`, cleans up temp files.
- `speech_evaluator.py`: pure-Python `difflib` word-level matching with contraction normalization and explicit non-pronunciation disclaimer.
- `model_manager.py` & `setup_models.py`: explicit CLI (`python -m app.speech.setup_models`) to inspect deps and download missing model files into `models/`.
- `app/api/speech.py`: `GET /api/speech/health`, `GET /api/speech/providers`, `POST /api/speech/transcribe`, `POST /api/speech/synthesize`, `GET /api/speech/audio/{audio_id}`.
