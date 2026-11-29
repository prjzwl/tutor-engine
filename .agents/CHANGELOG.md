# Changelog

- Initial implementation: backend (FastAPI), config/skill/policy loaders, prompt builder, Ollama client, response validator, in-memory sessions.
- Added modules `socratic_coding_tutor` (3 problems, solved flag) and `interview_prep` (9 questions, rubric scoring, backend threshold).
- Added vanilla frontend, README.md, SKILL_LOADING_GUIDE.md, `.agents/` docs.
- Strengthened per-request state tag in the user wrapper so the solved flag reliably overrides earlier refusals/permissions in history.
- Raised `llm.request_timeout` to 300 s for CPU-only models.
- Iteration 2 Phase 1: Added `MASTERPROMPT2.md` and initialized Iteration 2 continuity plan.
- Iteration 2 Phase 2: Added modular speech subsystem (`app/speech/`), `config/speech.yaml`, strict speech config validation, `audio_utils`, `speech_evaluator`, `setup_models.py`, `/api/speech/*` endpoints, and `python-multipart` in `pyproject.toml`.
- Iteration 2 Phase 3: Installed speech packages in `.venv` (`torch+cpu`, `faster-whisper`, `av<17`, `kokoro`, `misaki[en]`, `en-core-web-sm`, `piper-tts`, `soundfile`, `huggingface-hub`), built `tools/whisper.cpp`, downloaded all configured STT/TTS models, passed `repo_id` explicitly in `KokoroProvider`, and smoke-tested all 4 adapters offline.
- Iteration 2 Phase 4: Extended `skill_loader` (`speaking` kind, `content_dir`, `optional_public_fields`), created `skills/english_speaking_tutor/` YAML lessons/scenarios, registered module in `config/skills.yaml`, extended `Session` with `speaking_state`, and implemented `app/api/speaking.py` (lesson routes + Listen-and-Repeat flow).
- Iteration 2 Phase 5: Ran TTS (Kokoro vs Piper) and STT (`faster_whisper` vs `whisper_cpp`) comparison benchmark, verified YAML-only provider switching, and created `SPEECH_PROVIDERS.md`.
- Iteration 2 Phase 6: Extended `prompt_builder.py` and `response_validator.py` for `speaking` mode/assessments, added `POST /api/speaking/sessions/{id}/conversation` (voice & text + TTS) and `/assess` (5-criterion rubric + backend pass/fail threshold), and verified live against Ollama (`qwen2.5:3b`).
- Iteration 2 Phase 7: Added `#view-speaking` frontend (`Listen & Repeat`, `Guided Conversation`, `Roleplay Assessment`, `Speech Diagnostics`) with `MediaRecorder` + audio playback + `speechSynthesis` fallback, verified live Uvicorn server across all 3 modules, and updated `README.md`, `SKILL_LOADING_GUIDE.md`, and `.agents/` docs.
- Iteration 3 Phase A: Added `config/ai.yaml`, updated `.env.example` (plus local gitignored `.env` placeholder), added strict `AISettings` in `app/config_loader.py`, created modular `app/llm/` (`LLMProvider`, `OllamaProvider`, `GeminiProvider`, `LLMManager`, typed errors), and preserved `OllamaClient` facade.
- Iteration 3 Phase B: Added `Session.ai_provider` pinning, `app/api/ai.py` (`/api/ai/providers`, `/api/ai/health`), updated `AppContext`, `main.py`, `modules.py`, `sessions.py`, `chat.py`, `speaking.py`, and schemas with strict no-fallback multi-session provider routing.
- Iteration 3 Phase C: Added home-page runtime AI provider selector and pinned session provider badges in `frontend/`, verified live Uvicorn E2E across Ollama/Gemini/speech modules, and updated `README.md` and `.agents/` docs.
- Iteration 4: Added Docker microservice setup (`Dockerfile`, `.dockerignore`, `docker-compose.yml` with sibling `ollama` + `ollama-init` + `speech-models-init` profile), optional `SERVE_DEMO_UI`/`INTERNAL_API_KEY`/`CORS_ALLOW_ORIGINS` toggles in `app/main.py`, and updated `.env.example`, `README.md`, and `.agents/` docs.
- Added `BACKEND.md` (teammate guide for local setup & integrating a separate main backend) and `DEPLOYMENT.md` (local/cloud Docker deployment guide), with cross-links in `README.md`.
