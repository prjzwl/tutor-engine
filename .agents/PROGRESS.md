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

**Stage:** Iteration 2 (`MASTERPROMPT2.md`) complete through Phase 7 — `english_speaking_tutor`, modular STT/TTS speech pipeline, frontend integration, live server E2E verification, and documentation finished.

**Verified (Phase 7):**
- `frontend/index.html`, `frontend/style.css`, `frontend/app.js`: added `#view-speaking` (Listen & Repeat, Guided Conversation, Roleplay Assessment, Speech Diagnostics) with browser `MediaRecorder`, HTML5 `<audio>` + `window.speechSynthesis` support, and strictly text-node DOM rendering (`91` DOM IDs checked against HTML, zero `innerHTML`, balanced JS delimiters).
- Architectural boundary verified via AST import scan: `app/api/speaking.py` and `app/speech/speech_evaluator.py` contain zero direct imports of `faster_whisper`, `whisper_cpp`, `kokoro`, or `piper`.
- Live Uvicorn server E2E verification (`127.0.0.1:8000`) passed:
  - Static frontend (`/` containing `#view-speaking`, `/app.js`, `/style.css`) returned HTTP 200.
  - `/api/health` (`ai_available: true`), `/api/speech/health` (`faster_whisper` + `kokoro` both `loaded: true`), `/api/speech/providers`, `/api/modules` (`['socratic_coding_tutor', 'interview_prep', 'english_speaking_tutor']`).
  - Existing `socratic_coding_tutor` & `interview_prep` endpoints passed cleanly.
  - `english_speaking_tutor` Listen & Repeat (`introducing_yourself`): synthesized WAV (`RIFF`), submitted to `/repeat`, received `status='correct'`, `similarity_percent=100`, `"Hello, my name is John."`, updated `completed_sentences`, navigated `next`, deleted session, verified 400/404 error guards.
- Updated `README.md`, `SKILL_LOADING_GUIDE.md`, `SPEECH_PROVIDERS.md`, and `.agents/` docs.

**Known issues / remaining notes:**
- Host `espeak-ng` RPM is not installed (no root install performed); Kokoro runs via `espeakng-loader` inside `.venv`, and `sudo zypper install -y espeak-ng` is documented.
- Browser UI mic recording and Indian English live speech accuracy were verified via API + FFmpeg + synthetic TTS audio; interactive click-through with a real microphone in a browser remains for manual user testing.

**Next recommended action:** Open `http://127.0.0.1:8000` in a browser after starting `.venv/bin/python -m app.main`, test microphone recording on **Listen & Repeat** and **Speech Diagnostics**, and optionally compare `whisper_cpp` / `piper` via `config/speech.yaml`.

---

## Iteration 3 (Runtime AI Provider Selection — Ollama & Google Gemini)

**Stage:** Iteration 3 complete through Phase C — runtime AI provider selection (`Local AI — Ollama` & `Google AI — Gemini`), session pinning, zero-fallback enforcement, UI selector, live E2E verification, and documentation finished.

**Verified (Phase C):**
- `frontend/index.html`, `frontend/style.css`, `frontend/app.js`: added `#ai-provider-list` selector on home view (`Local AI — Ollama` / `Google AI — Gemini` with live availability badges + gentle unavailable warning), sent `ai_provider` on session start for all 3 modules, and added `#pick-provider-pill`, `#session-provider-pill`, and `#speaking-provider-pill` pinned-provider badges.
- Static checks passed: 97/97 DOM IDs match `index.html`, zero `innerHTML`, no secrets/keys in `app.js`, balanced JS delimiters, and AST scan confirms `app/api/chat.py` and `app/api/speaking.py` never import LLM or speech adapters directly.
- Live Uvicorn E2E server test passed (`127.0.0.1:8000`): static frontend HTTP 200 with all selector/pill markers, `/api/ai/providers` (`ollama` ready, `gemini` not configured), `/api/ai/health`, `/api/speech/health` (`faster_whisper` + `kokoro` ready), multi-session Ollama vs Gemini pinning + `503` no-fallback check, and `english_speaking_tutor` Listen & Repeat (`gemini`-pinned session -> Kokoro + `faster_whisper` -> `correct`, 100%).
- Updated `README.md` and `.agents/` continuity docs.

**Known issues / remaining notes:**
- `.env` currently holds placeholder `GEMINI_API_KEY=YOUR_GEMINI_API_KEY_HERE`; live Google AI Studio HTTP verification awaits your real API key in `.env`.

**Next recommended action:** Paste your real Gemini API key into `.env` (`GEMINI_API_KEY=...`), restart `.venv/bin/python -m app.main`, and test switching between `Local AI — Ollama` and `Google AI — Gemini` across all 3 modules at `http://127.0.0.1:8000`.

---

## Iteration 4 (Docker & Microservice Support)

**Stage:** Implemented `Dockerfile`, `.dockerignore`, `docker-compose.yml` (sibling `ollama` + `ollama-init` auto-pull + `tutor-engine` + optional `--profile setup` `speech-models-init`), microservice toggles in `app/main.py` (`SERVE_DEMO_UI`, `INTERNAL_API_KEY`, `CORS_ALLOW_ORIGINS`), `.env.example`, `README.md`, `BACKEND.md`, and `DEPLOYMENT.md` while preserving native `.venv/bin/python -m app.main` compatibility.

**Verified:**
- `docker compose config --quiet` and `docker compose --profile setup config --quiet` exited `0` (Docker Compose `v2.33.1`); verified `tutor-engine` resolves `APP_HOST=0.0.0.0`, `OLLAMA_BASE_URL=http://ollama:11434`, and named network `tutor-engine-net`.
- FastAPI `TestClient` verified both modes cleanly:
  - Default mode (`SERVE_DEMO_UI` unset, `INTERNAL_API_KEY` unset): `GET /` serves HTML demo UI (`200`), `GET /api/health` and `GET /api/modules` return `200` (`['socratic_coding_tutor', 'interview_prep', 'english_speaking_tutor']`) with `faster_whisper` and `kokoro` ready.
  - Microservice mode (`SERVE_DEMO_UI=false`, `INTERNAL_API_KEY=secret-test-key`, `CORS_ALLOW_ORIGINS=http://localhost:3000`): `GET /` returns JSON `{"mode": "api-only", ...}` (`200`), `GET /api/health` succeeds without auth (`200`), `GET /api/modules` returns `401` without/with wrong `X-Internal-API-Key` (still carrying `access-control-allow-origin`) and `200` with the matching key, and CORS `OPTIONS` preflight returns `200` without auth.
- Host Docker daemon check (`docker info --format '{{.ServerVersion}}'`): daemon is not currently running (`/var/run/docker.sock` missing), so live image build and container startup remain for when Docker daemon is started (`sudo systemctl start docker && docker compose up -d --build`).
