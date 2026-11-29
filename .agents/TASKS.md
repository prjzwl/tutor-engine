# Tasks

- [x] Phase 1: git init + remote, uv venv, pyproject, uv sync, configs, .agents, README
- [x] Phase 2: config loading/validation, module registry/discovery, skill loading, global policies, path guard
- [x] Phase 3: Ollama client, model availability check, prompt builder, response validation, bounded history
- [x] Phase 4: Socratic tutor files, 3 problems + reference solutions, solved-flag handling (verified: refuses unsolved, answers solved)
- [x] Phase 5: Interview module, 9-question bank, rubric evaluation, backend threshold (verified)
- [x] Phase 6: Frontend (module list, chat, solved toggle, evaluation display, loading/error states)
- [x] Phase 7: Run + manual verification (API, validation errors, sessions, restart clears sessions)
- [x] README.md and SKILL_LOADING_GUIDE.md
- [ ] Interactive browser check of the frontend UI (only served/HTTP-checked, not clicked through)
- [ ] Streaming responses (intentionally skipped, see DECISIONS.md)

## Iteration 2 — English Speaking Tutor & Modular Speech (`MASTERPROMPT2.md`)

- [x] Phase 1: Repository inspection, baseline verification (`socratic_coding_tutor`, `interview_prep`), and continuity planning
- [x] Phase 2: Modular speech architecture (`app/speech/`), `config/speech.yaml`, strict config validation, `audio_utils`, `speech_evaluator`, `setup_models.py`, `/api/speech/*` endpoints
- [x] Phase 3: Install Python speech dependencies via `uv` (CPU PyTorch), clone & build `whisper.cpp`, download STT/TTS models, verify `espeak-ng` and smoke-test all 4 adapters
- [x] Phase 4: Extend `skill_loader` for `speaking`, create `skills/english_speaking_tutor/` YAML content, register module, implement Listen & Repeat `/api/speaking/*` workflow
- [x] Phase 5: Run real STT & TTS provider comparison tests and document results in `SPEECH_PROVIDERS.md`
- [x] Phase 6: Guided Conversation & Independent Roleplay Assessment (Ollama prompt/validator integration, voice+text conversation, backend-controlled progression/assessment)
- [x] Phase 7: Frontend integration (Listen & Repeat, Guided Conversation, Roleplay Assessment, Speech Diagnostics), end-to-end verification, documentation (`README.md`, `SKILL_LOADING_GUIDE.md`, `.agents/`)
- [ ] Interactive live-microphone browser check (tested synthetic WAV + HTTP/JS/DOM end-to-end via live Uvicorn server; real human Indian-English mic recording requires interactive browser session)

## Iteration 3 — Runtime AI Provider Selection (Ollama & Google Gemini)

- [x] Phase A: `config/ai.yaml`, `.env.example` + gitignored `.env` placeholder, strict `AISettings` loader, `app/llm/` interface/adapters (`OllamaProvider`, `GeminiProvider`) & `LLMManager`
- [x] Phase B: Backend session pinning (`Session.ai_provider`), `/api/ai/providers` & `/api/ai/health`, update `/api/sessions`, `/api/chat`, `/api/speaking/*` with zero silent fallback
- [x] Phase C: Frontend runtime AI provider selector before session start, pinned provider display during sessions, live E2E verification, documentation updates
- [ ] Live Google Gemini API call test with a real user-supplied `GEMINI_API_KEY` in `.env` (currently `.env` holds placeholder `YOUR_GEMINI_API_KEY_HERE`; HTTP 200/401/429 tested via mocks and placeholder `503` tested live)

## Iteration 4 — Docker & Microservice Support

- [x] Optional microservice toggles in `app/main.py` (`SERVE_DEMO_UI`, `INTERNAL_API_KEY`, `CORS_ALLOW_ORIGINS`)
- [x] `Dockerfile`, `.dockerignore`, `docker-compose.yml` (sibling `ollama`, `ollama-init`, `speech-models-init` profile, `tutor-engine` on `tutor-engine-net`), `.env.example`, `README.md`, and `.agents/` docs
