# Backend Integration Guide (`tutor-engine`)

Use this guide if you are building the **main backend** (user auth, database, progress tracking, billing, API gateway) and integrating `tutor-engine` as your AI & speech microservice behind it. You can ignore the built-in `frontend/` demo UI completely.

---

## Architecture & Responsibility Split

Recommended request flow:

```text
Your Separate Frontend (React / Next / Vue / Mobile)
        │  HTTPS + User Auth (JWT / Session Cookies)
        ▼
Your Main Backend (Node / Python / Go / Java)
        │  Internal HTTP + X-Internal-API-Key header
        ▼
tutor-engine Service (Prompts, Policies, Ollama / Gemini, STT / TTS)
```

| Concern | Owned By | Notes |
|---|---|---|
| User login, JWTs, roles, rate limits | **Your Main Backend** | `tutor-engine` intentionally has no user authentication or accounts. |
| Mapping `user_id ↔ tutor_session_id` | **Your Main Backend** | Store which user owns each `tutor-engine` session ID in your DB. |
| Durable history, scores, user progress | **Your Main Backend** | `tutor-engine` keeps active sessions in RAM only (`max_sessions: 200`). |
| Authoritative `solved` flag (coding tutor) | **Your Main Backend** | Never trust a raw frontend flag; pass `solved: true` only after your backend/judge verifies it. |
| System prompts, policies, rubrics, LLMs, STT/TTS | **`tutor-engine`** | Exposed purely via `/api/*` REST endpoints; secrets and prompts stay hidden inside `tutor-engine`. |

---

## Part 1 — Setup on Your Computer (Local Backend Development)

### Option A: Docker (Recommended — Includes Ollama + Auto Model Pull)

Prerequisites: **Git**, **Docker Engine**, and **Docker Compose v2**.

1. **Clone the repository and create `.env`:**
   ```bash
   git clone <your-repo-url> tutor-engine
   cd tutor-engine
   cp .env.example .env
   ```

2. **Optional edits to `.env` before starting:**
   - **Port conflict?** If your own main backend already runs on port `8000`, add `TUTOR_PORT=8001` to `.env`.
   - **Want Gemini too?** Set `GEMINI_API_KEY=your-google-ai-studio-key`.
   - **Lock down the API locally (optional):** Set `SERVE_DEMO_UI=false` and `INTERNAL_API_KEY=dev-secret`.

3. **Download speech weights into `./models` (one-time, ~780 MiB for default STT + TTS):**
   ```bash
   docker compose --profile setup run --rm speech-models-init
   ```
   > Run this **before** `up` so `tutor-engine` loads `faster_whisper` and `kokoro` at startup. (If you run it later, run `docker compose restart tutor-engine`.)

4. **Build and start `ollama` + `ollama-init` + `tutor-engine`:**
   ```bash
   docker compose up -d --build
   docker compose logs -f ollama-init tutor-engine
   ```
   Wait until `ollama-init` finishes pulling `qwen2.5:3b` and `tutor-engine` prints Uvicorn ready on `8000`.

5. **Verify it is working:**
   ```bash
   curl -s http://127.0.0.1:8000/api/health
   curl -s http://127.0.0.1:8000/api/ai/providers
   curl -s http://127.0.0.1:8000/api/speech/health
   ```
   Interactive OpenAPI/Swagger docs are available at `http://127.0.0.1:8000/docs` (use `:8001` if you set `TUTOR_PORT=8001`).

### Option B: Native Python (Without Docker)

If you prefer running Python directly on Linux/macOS:
- Install `ffmpeg`, `espeak-ng`, [Ollama](https://ollama.com), and [uv](https://docs.astral.sh/uv/).
- Pull the default LLM: `ollama pull qwen2.5:3b` (ensure `ollama serve` is running).
- Install Python deps, download speech models, and start the server:
  ```bash
  uv venv && uv sync
  cp .env.example .env
  .venv/bin/python -m app.speech.setup_models --stt faster_whisper --tts kokoro
  .venv/bin/python -m app.main
  ```
  Override port with `APP_PORT=8001` in `.env` if port `8000` is already in use.

---

## Part 2 — Connecting Your Main Backend

### 1. Choose the Right Base URL

- **Your backend runs natively on your laptop (`npm run dev`, `uvicorn`, etc.), `tutor-engine` runs in Docker:**
  ```text
  TUTOR_ENGINE_URL=http://127.0.0.1:8000
  ```
  *(Use `http://127.0.0.1:8001` if you set `TUTOR_PORT=8001`.)*

- **Both your backend and `tutor-engine` run in Docker Compose on the same machine:**
  Join the external network `tutor-engine-net` created by [docker-compose.yml](file:///data/Projects/tutorengine/docker-compose.yml) and use Docker DNS:
  ```yaml
  # Inside your main backend's docker-compose.yml
  services:
    main-backend:
      # ... your build/image ...
      environment:
        TUTOR_ENGINE_URL: http://tutor-engine:8000
        TUTOR_ENGINE_API_KEY: ${INTERNAL_API_KEY}
      networks:
        - default
        - tutor-engine-net

  networks:
    tutor-engine-net:
      external: true
  ```

### 2. Send `X-Internal-API-Key` on Every Request

When `INTERNAL_API_KEY` is set on `tutor-engine`, **every `/api/*` endpoint except `GET /api/health` requires**:

```http
X-Internal-API-Key: <your-shared-secret>
```

Missing or invalid keys receive `401 Unauthorized`.

### 3. Configure HTTP Client Timeouts

- **CPU Ollama turns** (`/chat`, `/conversation`, `/assess`): cold first request can take 1–3 minutes; set your backend HTTP client timeout to **`180–300` seconds** (matching `request_timeout: 300` in [config/ai.yaml](file:///data/Projects/tutorengine/config/ai.yaml)).
- **Gemini turns**: typically a few seconds (`request_timeout: 60`).
- **Speech STT uploads** (`/repeat`, `/transcribe`): set timeout to at least **`60` seconds** (`120s` if switching to `whisper_cpp`).

---

## Part 3 — REST API Reference

Base examples below use `BASE=http://127.0.0.1:8000`. Include `-H "X-Internal-API-Key: $INTERNAL_API_KEY"` if you enabled an internal key.

### 1. Discovery & Health

| Method & Path | Purpose | Auth Required? |
|---|---|---|
| `GET /api/health` | Basic readiness (`status`, `ai_available`, `message`) | No (always open for healthchecks) |
| `GET /api/ai/providers` | List providers (`ollama`, `gemini`), `default_provider`, availability flags | Yes (if `INTERNAL_API_KEY` set) |
| `GET /api/ai/health` | Provider health summary + per-provider status | Yes |
| `GET /api/modules` | List enabled modules (`socratic_coding_tutor`, `interview_prep`, `english_speaking_tutor`) | Yes |
| `GET /api/modules/{module_id}/items` | Public item metadata (problem statements, interview questions, lessons) | Yes |
| `GET /api/speech/health` | Active STT/TTS load status, `ffmpeg_available`, `espeak_ng_available` | Yes |
| `GET /api/speech/providers` | Active & supported STT/TTS providers + disk usage | Yes |

Example:

```bash
curl -s http://127.0.0.1:8000/api/ai/providers | jq
```

Sample response:

```json
{
  "default_provider": "ollama",
  "allow_provider_selection": true,
  "pin_provider_on_session_start": true,
  "providers": [
    {
      "id": "ollama",
      "label": "Local AI — Ollama",
      "kind": "local",
      "enabled": true,
      "configured": true,
      "available": true,
      "default": true,
      "message": "Ready."
    },
    {
      "id": "gemini",
      "label": "Google AI — Gemini",
      "kind": "cloud",
      "enabled": true,
      "configured": false,
      "available": false,
      "default": false,
      "message": "Gemini API key is not configured."
    }
  ]
}
```

---

### 2. Socratic Coding Tutor & Interview Prep

Both modules use `/api/sessions`.

#### Create a Session (`POST /api/sessions` → `201 Created`)

- For `socratic_coding_tutor`, `item_id` is **required** (e.g. `binary_search`, `linked_list_reversal`, `quicksort`).
- For `interview_prep`, `item_id` is optional (defaults to the first question, e.g. `rest_apis`, `sql_joins`, `oop_pillars`).
- `ai_provider` is optional (`"ollama"` or `"gemini"`; defaults to `config/ai.yaml`). It is **pinned** for the session's lifetime.

```bash
curl -s -X POST http://127.0.0.1:8000/api/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "module_id": "socratic_coding_tutor",
    "item_id": "binary_search",
    "solved": false,
    "ai_provider": "ollama"
  }' | jq
```

Response (`SessionOut`):

```json
{
  "session_id": "x9K2...",
  "module_id": "socratic_coding_tutor",
  "item_id": "binary_search",
  "solved": false,
  "attempts": 0,
  "ai_provider": "ollama",
  "ai_provider_label": "Local AI — Ollama",
  "messages": [],
  "evaluation": null
}
```

#### Send a Chat / Answer Turn (`POST /api/sessions/{session_id}/chat` → `200 OK`)

- Coding tutor accepts `message` (max `4000` chars) and optional authoritative `solved` boolean.
- Interview prep evaluates the answer against its hidden rubric and returns `evaluation`.

```bash
curl -s -X POST http://127.0.0.1:8000/api/sessions/x9K2.../chat \
  -H "Content-Type: application/json" \
  -d '{"message": "How do I compute mid without overflow?", "solved": false}' | jq
```

Response (`ChatOut` — `evaluation` is `null` for coding tutor, populated for `interview_prep`):

```json
{
  "reply": "What happens if left + right exceeds the maximum integer value? How could you rewrite that expression using only left, right, and (right - left)?",
  "solved": false,
  "ai_provider": "ollama",
  "ai_provider_label": "Local AI — Ollama",
  "evaluation": null
}
```

#### Update State (`PATCH /api/sessions/{session_id}/state`), Read, Clear, Delete

- `GET /api/sessions/{session_id}` — inspect session history & state.
- `PATCH /api/sessions/{session_id}/state` — update `solved` (`bool`, coding tutor only) and/or `item_id` (only if `allow_item_switching` is `true`, e.g. `interview_prep`).
  > **Security rule:** Do not expose `solved` directly to the browser. Verify problem completion on your main backend first, then send `{"solved": true}` from your backend.
- `POST /api/sessions/{session_id}/clear` — clears messages/attempts while keeping `module_id`, `item_id`, and `solved`.
- `DELETE /api/sessions/{session_id}` → `204 No Content`.

---

### 3. English Speaking Tutor

The speaking module (`english_speaking_tutor`) supports three modes (`listen_repeat`, `guided_conversation`, `roleplay_assessment`).

#### List & Inspect Lessons

- `GET /api/modules/english_speaking_tutor/lessons` (optional `?mode=listen_repeat|guided_conversation|roleplay_assessment`)
- `GET /api/modules/english_speaking_tutor/lessons/{lesson_id}`

```bash
# Optional filter: ?mode=listen_repeat | guided_conversation | roleplay_assessment
curl -s "http://127.0.0.1:8000/api/modules/english_speaking_tutor/lessons" | jq
curl -s "http://127.0.0.1:8000/api/modules/english_speaking_tutor/lessons/introducing_yourself" | jq
```

#### Create a Speaking Session (`POST /api/speaking/sessions` → `201 Created`)

Sample lesson IDs:
- `listen_repeat`: `introducing_yourself`, `everyday_conversations`, `ordering_food`
- `guided_conversation`: `conv_meeting_someone`, `conv_ordering_food`, `conv_asking_directions`
- `roleplay_assessment`: `roleplay_shopkeeper`, `roleplay_university_teacher`

```bash
curl -s -X POST http://127.0.0.1:8000/api/speaking/sessions \
  -H "Content-Type: application/json" \
  -d '{"lesson_id": "introducing_yourself", "ai_provider": "ollama"}' | jq
```

#### Mode 1 — Listen & Repeat

- **Submit spoken attempt** (`POST /api/speaking/sessions/{session_id}/repeat`, `multipart/form-data`):
  - `audio`: required audio upload (`.wav`, `.webm`, `.ogg`, `.mp3`, `.m4a`, `.flac`, max 15 MB / 60s). Normalized via FFmpeg and compared deterministically against the target sentence (no LLM call).
  - `sentence_id`: optional (e.g. `sentence_1`); defaults to the current `sentence_index`.
  ```bash
  curl -s -X POST http://127.0.0.1:8000/api/speaking/sessions/SESSION_ID/repeat \
    -F "audio=@recording.wav" \
    -F "sentence_id=sentence_1" | jq
  ```
- **Navigate sentences / reset** (`PATCH /api/speaking/sessions/{session_id}`):
  Send `{"action": "next"}`, `"prev"`, `"reset"`, or `{"sentence_index": 2}`.

#### Mode 2 & 3 — Guided Conversation & Roleplay Turns

- `POST /api/speaking/sessions/{session_id}/conversation` (`multipart/form-data`):
  - `message`: optional text (`str`)
  - `audio`: optional uploaded audio (`UploadFile`) — if both `audio` and `message` are supplied, STT transcript + typed text are combined.
  - `hint`: boolean form field (default `false`) — if `true` with empty text/audio, generates a suggested next phrase.
  - `synthesize_reply`: boolean form field (default `true`) — if `true`, populates `tts` (`mode: "audio"` with `audio_url`, or `mode: "browser"`).

```bash
# Voice or text turn
curl -s -X POST http://127.0.0.1:8000/api/speaking/sessions/SESSION_ID/conversation \
  -F "audio=@user_reply.webm" \
  -F "hint=false" \
  -F "synthesize_reply=true" | jq
```

#### Mode 3 (and Guided Conversation) — Final Assessment

- `POST /api/speaking/sessions/{session_id}/assess` (`multipart/form-data`, optional final `message`/`audio`):
  Requires at least 1 user turn in the session. Returns backend-computed `score`, `passed` (against `roleplay_pass_threshold: 70`), 5-key `breakdown` (`grammar`, `vocabulary`, `sentence_construction`, `relevance`, `communication_effectiveness`), `mistakes`, `corrected_sentences`, `better_alternatives`, `useful_vocabulary`, `practice_suggestions`, and `summary`.

```bash
curl -s -X POST http://127.0.0.1:8000/api/speaking/sessions/SESSION_ID/assess | jq
```

Other session routes: `GET /api/speaking/sessions/{session_id}` and `DELETE /api/speaking/sessions/{session_id}` (`204`).

---

### 4. Standalone Speech & Proxying TTS Audio

| Method & Path | Request | Response |
|---|---|---|
| `POST /api/speech/transcribe` | `multipart/form-data` with `audio` file | `text`, `language`, `duration`, `provider`, `model`, `processing_time_ms` |
| `POST /api/speech/synthesize` | JSON `{"text": "Hello!", "speed": 1.0}` (`speed` `0.5`–`2.0` optional) | `mode` (`"audio"` \| `"browser"`), `audio_url` (e.g. `"/api/speech/audio/<hash>.wav"`), `cached` |
| `GET /api/speech/audio/{audio_id}` | Path parameter `<hash>.wav` | Raw `audio/wav` bytes (`FileResponse`) |

#### Important: Proxying `audio_url` Through Your Main Backend

Responses containing TTS return a **relative path** such as `"/api/speech/audio/a1b2c3d4...wav"`. Because `tutor-engine` should stay on a private network (and may enforce `X-Internal-API-Key`), your main backend should expose its own authenticated audio proxy route to your frontend.

Example Express.js (Node) audio proxy:

```js
app.get("/api/tutor/audio/:audioId", requireAuth, async (req, res) => {
  const upstream = await fetch(
    `${process.env.TUTOR_ENGINE_URL}/api/speech/audio/${encodeURIComponent(req.params.audioId)}`,
    { headers: { "X-Internal-API-Key": process.env.TUTOR_ENGINE_API_KEY || "" } }
  );
  if (!upstream.ok) return res.status(upstream.status).end();
  res.setHeader("Content-Type", upstream.headers.get("content-type") || "audio/wav");
  res.send(Buffer.from(await upstream.arrayBuffer()));
});
```

Rewrite `tts.audio_url` from `/api/speech/audio/<id>` to `/api/tutor/audio/<id>` (or proxy that prefix cleanly) before sending the JSON response to your frontend. If `tts.mode === "browser"`, your frontend can fall back to `window.speechSynthesis` using `tts.text`, `tts.language`, and `tts.rate`.

---

## Part 4 — Key Rules, Error Codes & Gotchas

1. **Strict request validation (`extra="forbid"`):** Unknown JSON fields return `422`. `solved` must be a strict JSON boolean (`true`/`false`, never `"true"` or `1`).
2. **In-memory sessions & `404` recovery:** Active sessions are bounded in RAM (`max_sessions: 200` by default) and vanish if `tutor-engine` restarts. Always save durable history/scores in your own DB, handle `404 Session not found` by transparently creating a fresh session (re-applying `solved` if applicable), and `DELETE` sessions when a user exits.
3. **Strict no-fallback AI routing:** If a session is pinned to `gemini` and `GEMINI_API_KEY` is missing or down (or `ollama` is down for an Ollama session), `tutor-engine` returns `503` instead of silently switching models. Surface a clear error to the user or start a new session with the available provider.
4. **Error status codes you should handle in your main backend:**
   - `400` — invalid `ai_provider`, wrong module/lesson mode, assessing with 0 turns, or malformed/bad audio upload
   - `401` — missing or invalid `X-Internal-API-Key`
   - `404` — session expired/missing, unknown `module_id`/`item_id`/`lesson_id`/`sentence_id`, or unknown audio file
   - `409` — concurrent request already running on that `session_id` (guard against double-clicks in UI), item switching disabled, or interview retry disabled
   - `413` — message > `4000` chars or audio > `15` MB
   - `422` — schema validation failure or empty conversation input
   - `502` — upstream Ollama/Gemini returned malformed/invalid output after retry
   - `503` — selected AI provider or speech engine unavailable/unconfigured
   - `504` — LLM generation timed out
5. **Typed client generation:** Download the live OpenAPI schema from `http://127.0.0.1:8000/openapi.json` (or browse `/docs`) to generate TypeScript/Python/Go client types automatically.
