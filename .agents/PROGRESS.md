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

**Stage:** Phase B complete — backend runtime AI provider endpoints, per-session pinning, strict no-fallback routing, and STT/TTS independence verified.

**Verified (Phase B):**
- `GET /api/ai/providers` and `GET /api/ai/health` report live sanitized provider status (`ollama` available, `gemini` not configured, zero secret/URL exposure).
- Concurrent coding-tutor sessions pinned separately to `ollama` and `gemini`: `clear` retains pinned `ai_provider`; `gemini` turn returns `503` with safe configuration hint (zero silent fallback to Ollama); `ollama` turn succeeds normally against `qwen2.5:3b`.
- Invalid `ai_provider` rejected with `400`.
- Speaking independence verified: Listen & Repeat (`/repeat` via `faster_whisper` + `kokoro`) succeeds on a `gemini`-pinned session, while Guided Conversation (`/conversation`) on `gemini` fails cleanly with `503`.

**Next recommended action:** Execute Phase C (frontend runtime AI provider selector before session start, pinned provider badge during sessions, live E2E verification, and documentation updates).
