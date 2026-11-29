# AI Learning Platform (tutor-engine)

A small, local-first modular learning platform demonstrating how locally hosted ([Ollama](https://ollama.com)) and cloud (Google AI Studio **Gemini**) LLMs—plus modular local Speech-to-Text (STT) and Text-to-Speech (TTS) engines—follow declarative skill configurations and policies. Three modules ship by default:

- **Socratic Coding Tutor (`socratic_coding_tutor`)**: guides students through three programming problems with questions and hints. An application-controlled **solved flag** decides whether the full solution may be discussed.
- **Interview Preparation (`interview_prep`)**: asks a question, evaluates the student's free-text answer against a per-question rubric, and the **backend** decides acceptance from a configurable threshold.
- **English Speaking Tutor (`english_speaking_tutor`)**: supports **Listen & Repeat** (browser recording -> STT -> deterministic `difflib` word-matching feedback, no LLM call), **Guided Conversation** (voice/text scenario chat via the session's selected LLM + TTS playback), and **Independent Roleplay Assessment** (structured 5-criterion evaluation + backend-controlled pass threshold).

Stack: FastAPI, Uvicorn, Pydantic, PyYAML, httpx, python-dotenv, `faster-whisper`, `whisper.cpp` (CLI), `kokoro` (`misaki`), `piper-tts`, `soundfile`, `ffmpeg`; vanilla HTML/CSS/JS frontend; in-memory sessions; `uv` for Python dependency management. No database, no code execution.

See [SKILL_LOADING_GUIDE.md](SKILL_LOADING_GUIDE.md) for how skill files reach the model, [SPEECH_PROVIDERS.md](SPEECH_PROVIDERS.md) for real STT/TTS benchmark measurements and licensing notes, [BACKEND.md](BACKEND.md) for connecting a separate backend to the REST API, and [DEPLOYMENT.md](DEPLOYMENT.md) for local/cloud Docker deployment.

---

## Architecture

```text
browser (HTML/CSS/JS + MediaRecorder)
   |-- JSON / FormData --> FastAPI (app/api/*)
                             |-- skill_loader       modules & YAML lessons from config/skills.yaml
                             |-- policy_engine      3 global policies
                             |-- prompt_builder     system prompt + bounded history
                             |-- app/llm/           provider-independent LLMManager
                             |    |-- ollama        Local AI (http://localhost:11434)
                             |    `-- gemini        Google AI Studio REST v1beta (x-goog-api-key)
                             |-- response_validator tutor, interview & speaking validators
                             |-- session_manager    in-memory sessions (ai_provider pinned on start)
                             `-- app/speech/        provider-agnostic STTManager & TTSManager
                                  |-- stt/          faster_whisper (small.en) | whisper_cpp (distil-medium.en)
                                  |-- tts/          kokoro (af_heart) | piper (en_US-lessac-medium) | browser
                                  |-- audio_utils   FFmpeg normalization (16 kHz mono WAV) & cleanup
                                  `-- speech_evaluator  difflib word matching (not pronunciation scoring)
```

All model, AI-provider, speech-provider, and audio limits live only in backend YAML (`config/config.yaml`, `config/ai.yaml`, and `config/speech.yaml`) and `.env`. The frontend never sees API keys, prompts, policies, or host filesystem paths.

---

## Directory Structure

```text
app/            backend (main, config_loader, skill_loader, prompt_builder, llm/, llm_manager,
                policy_engine, session_manager, response_validator, deps, api/, schemas/, speech/)
config/         config.yaml (app/sessions), ai.yaml (Ollama & Gemini runtime config),
                skills.yaml (module registry), speech.yaml (STT/TTS/audio)
policies/global security.md, instruction_hierarchy.md, behavioral_constraints.md
skills/         one folder per module: skill.md, config.yaml, examples.yaml, policy.md, problems/ or lessons/
frontend/       index.html, style.css, app.js
models/         downloaded STT/TTS model weights (gitignored)
tools/          built native tools such as whisper.cpp (gitignored)
data/           temp_audio/ (deleted after processing) & tts_cache/ (gitignored)
.agents/        continuity notes for coding agents
```

---

## 1. Installing Dependencies (openSUSE Leap 16)

### System packages

Check existing tools and install missing system packages using `zypper`:

```bash
sudo zypper install -y ffmpeg cmake gcc-c++ git espeak-ng
```

Notes:
- `ffmpeg` (includes `ffprobe`) normalizes browser WebM/OGG/WAV recordings to 16 kHz mono PCM WAV.
- `cmake`, `gcc-c++`, and `git` are used to build `whisper.cpp`.
- `espeak-ng` is recommended system-wide on openSUSE Leap 16 for G2P tools (`kokoro`/`misaki` also bundles `espeakng-loader` inside `.venv` as a Python library fallback).

### Python environment (`uv`)

- Python 3.11+ (`.python-version` pins `3.13`)
- [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh` or installed in an isolated venv, e.g. `/tmp/uv-tool-venv`)

```bash
uv venv          # creates ./.venv
uv sync          # installs FastAPI + speech dependencies (CPU-only PyTorch via pytorch-cpu index)
cp .env.example .env   # optional overrides
```

> `pyproject.toml` pins PyTorch to `https://download.pytorch.org/whl/cpu`, pins `av>=11,<17` (for `faster-whisper` compatibility), and includes `en-core-web-sm` so Kokoro G2P works offline without runtime downloads.

---

## 2. Building `whisper.cpp` and Downloading Speech Models

Models and native binaries are **never** downloaded automatically at application startup. Build `whisper.cpp` and run the explicit setup script instead:

```bash
# 1. Clone and compile whisper.cpp into tools/whisper.cpp
mkdir -p tools
git clone --depth 1 https://github.com/ggml-org/whisper.cpp.git tools/whisper.cpp
cmake -B tools/whisper.cpp/build -S tools/whisper.cpp -DCMAKE_BUILD_TYPE=Release
cmake --build tools/whisper.cpp/build --config Release -j 4

# 2. Download all configured STT & TTS models (idempotent — skips existing files)
.venv/bin/python -m app.speech.setup_models --all

# Or download specific providers only:
.venv/bin/python -m app.speech.setup_models --stt faster_whisper --tts kokoro
```

### Model storage locations & approximate disk usage

| Component | Default Model / Voice | Stored Location | Approx. Size |
| :--- | :--- | :--- | :--- |
| `faster_whisper` | `small.en` (`int8` CPU) | `models/stt/faster-whisper/small.en/` | ~464 MiB |
| `whisper.cpp` | `ggml-medium-32-2.en.bin` (`distil-medium.en`) | `models/stt/whisper-cpp/ggml-medium-32-2.en.bin` | ~757 MiB |
| `whisper.cpp` tool | `whisper-cli` | `tools/whisper.cpp/build/bin/whisper-cli` | ~82 MiB (repo + build) |
| `kokoro` | `kokoro-v1_0.pth` + `voices/af_heart.pt` | `models/tts/kokoro/` | ~313 MiB |
| `piper` | `en_US-lessac-medium.onnx` + `.onnx.json` | `models/tts/piper/` | ~60 MiB |

---

## 3. Runtime AI Providers (Ollama & Google Gemini) and Starting the Application

LLM settings and defaults live in `config/ai.yaml`. Both **Local AI — Ollama** (`default_provider: ollama`) and **Google AI — Gemini** (`gemini-3.8-flash`) are supported independently of STT/TTS speech providers:

```bash
# Local AI — Ollama
ollama serve                 # skip if Ollama already runs as a service
ollama pull qwen2.5:3b       # default model in config/ai.yaml

# Google AI — Gemini (optional cloud provider)
# Edit .env (gitignored; copy from .env.example if missing) and set:
GEMINI_API_KEY=your-google-ai-studio-key
```

Before starting a session on the home page, select **Local AI — Ollama** or **Google AI — Gemini**. The selected provider is pinned to that session for its lifetime (different sessions can use different providers), and failures never silently fall back to another provider. Speech providers (`config/speech.yaml`) remain completely independent (for example: Gemini LLM + `faster_whisper` STT + `kokoro` TTS).

Start the combined FastAPI backend and frontend server:

```bash
.venv/bin/python -m app.main
# or if uv is on PATH:
uv run python -m app.main
```

Open <http://127.0.0.1:8000>. Stop with `Ctrl+C`. (Override host/port with `APP_HOST`/`APP_PORT`, Ollama with `OLLAMA_MODEL`/`OLLAMA_BASE_URL`, and Gemini model with `GEMINI_MODEL`.)

---

## Docker Deployment (Microservice + Sibling Ollama)

You can run `tutor-engine` normally via `.venv/bin/python -m app.main` **or** as a Dockerized microservice paired with a sibling Ollama container (`ollama/ollama:latest`). The two setups do not interfere with each other (use `TUTOR_PORT=8001` when running both simultaneously). For full teammate guides, see [BACKEND.md](BACKEND.md) (separate backend API integration) and [DEPLOYMENT.md](DEPLOYMENT.md) (local or cloud deployment).

1. **Start the full stack (`ollama`, `ollama-init`, and `tutor-engine`):**
   ```bash
   docker compose up -d --build
   ```
   - `ollama-init` automatically pulls `qwen2.5:3b` (or `$OLLAMA_MODEL`) into the `ollama_data` Docker volume if not already present. Set `OLLAMA_AUTO_PULL=false` to skip automatic pulls.
   - `ollama` stays private on the `tutor-engine-net` Docker network (no host port `11434` conflict with a local host `ollama serve`).
   - `./models` is mounted into `/app/models` so existing pre-downloaded STT/TTS weights are reused automatically, and `data/tts_cache` persists in the `tutor_data` volume.

2. **Bootstrap speech weights on a fresh server (if `./models/` is empty):**
   ```bash
   docker compose --profile setup run --rm speech-models-init
   ```
   > Note: `faster_whisper`, `kokoro`, `piper`, and `browser` run out of the box in Docker. Host-compiled `whisper_cpp` binaries (`tools/whisper.cpp/...`) are native host-only.

3. **Run headless behind your own backend & auth layer:**
   `tutor-engine` exposes its full REST API under `/api/*` (plus interactive Swagger docs at `/docs` when reachable) and runs 1 Uvicorn worker because active sessions are stored in memory. Set these env vars in `.env` or your Compose environment:
   ```bash
   SERVE_DEMO_UI=false                     # disables static demo UI at /, returns JSON API status
   INTERNAL_API_KEY=your-shared-secret     # requires X-Internal-API-Key on /api/* (except /api/health)
   # CORS_ALLOW_ORIGINS=http://localhost:3000  # only needed if a browser calls tutor-engine directly
   # TUTOR_PORT=8001                       # avoid colliding with a native app.main on 8000
   ```
   In your main backend's `docker-compose.yml`, attach it to the external `tutor-engine-net` network and call `http://tutor-engine:8000/api/...` directly over internal Docker DNS (and proxy `GET /api/speech/audio/{audio_id}` for TTS WAV files). Gemini credentials stay backend-only via `.env` (`GEMINI_API_KEY=...`).

---

## 4. Selecting & Configuring Speech Providers (`config/speech.yaml`)

Only the selected STT and TTS providers load at startup. Edit `config/speech.yaml` and restart the backend to activate changes.

### Select `faster_whisper` (STT)

```yaml
stt:
  provider: faster_whisper
```

### Select `whisper_cpp` (STT)

```yaml
stt:
  provider: whisper_cpp
```

### Select `kokoro` (TTS)

```yaml
tts:
  provider: kokoro
```

### Select `piper` (TTS)

```yaml
tts:
  provider: piper
```

### Select `browser` (Client-side TTS fallback)

```yaml
tts:
  provider: browser
```

### Change STT model sizes

Update `stt.providers.faster_whisper.model` (e.g. `base.en` or `small.en`) or `stt.providers.whisper_cpp.model` in `config/speech.yaml`, run `.venv/bin/python -m app.speech.setup_models --stt faster_whisper`, and restart.

### Change TTS voices & speed

- **Kokoro:** change `tts.providers.kokoro.voice` (e.g. `af_heart`, `af_bella`, `am_michael`) and `speed` (`0.5`–`2.0`), download the voice tensor (`voices/<voice>.pt`) with `setup_models --tts kokoro`, and restart.
- **Piper:** update `tts.providers.piper.model` and `tts.providers.piper.config` (e.g. `models/tts/piper/en_US-amy-medium.onnx` and `.onnx.json`), run `setup_models --tts piper`, and restart. Check each Piper voice's `MODEL_CARD` license separately.

---

## 5. Verifying Speech Providers

1. **CLI check:**
   ```bash
   .venv/bin/python -m app.speech.setup_models --check
   ```
2. **Backend health endpoints:**
   - `GET http://127.0.0.1:8000/api/health` (existing LLM/app health)
   - `GET http://127.0.0.1:8000/api/speech/health` (selected STT & TTS providers, dependency/model readiness, `ffmpeg` and `espeak-ng` status)
   - `GET http://127.0.0.1:8000/api/speech/providers` (active providers and model disk usage)
3. **Browser Speech Diagnostics tab:**
   Click **Speech Diagnostics** in the top bar (or inside **English Speaking Tutor**):
   - Inspect active STT and TTS status cards.
   - Enter arbitrary text in **Test TTS Provider** and click **Generate & Play**.
   - Click **Record phrase** in **Test STT Provider** to test live microphone capture and inspect the transcript and latency.

---

## 6. Using the Three Learning Modules

1. **Socratic Coding Tutor**: pick a problem, chat, and use **Mark problem as solved** to flip the backend flag. While unsolved, complete solutions are withheld.
2. **Interview Preparation**: read the question, submit an answer, and see rubric score, accepted/not accepted verdict, missing concepts, and feedback.
3. **English Speaking Tutor**:
   - **Listen & Repeat**: choose a YAML lesson, click **Play sentence**, **Record**, **Stop recording**, and review word-matching feedback (**Correct** / **Almost correct** / **Try again**, recognized transcript, missing/extra/substituted words).
   - **Guided Conversation**: choose a scenario, chat by text or voice, listen to AI replies, view optional grammar corrections/hints.
   - **Roleplay Assessment**: complete a roleplay conversation by voice or text, then click **Finish & Assess** for structured 5-criterion feedback and backend pass/fail result.

### Adding modules or lessons

- Add coding/interview modules: see [SKILL_LOADING_GUIDE.md](SKILL_LOADING_GUIDE.md).
- Add English Listen & Repeat lessons or scenarios: drop a new `.yaml` file into `skills/english_speaking_tutor/lessons/listen_repeat/`, `conversations/`, or `roleplay/` and restart the backend — no Python changes needed.

---

## 7. Troubleshooting Common Issues

- **Microphone permission denied / not detected:** Browser `MediaRecorder` requires `http://localhost` or `http://127.0.0.1` (or HTTPS). Allow microphone permission in your browser's site settings and verify an input device is active in OS sound settings.
- **Uploaded audio fails conversion (`ffmpeg` missing / malformed):** Ensure `ffmpeg` and `ffprobe` are installed (`zypper install ffmpeg`), and speak for at least ~0.5 seconds before clicking Stop.
- **Model missing error on `/api/speech/health`:** Startup never downloads gigabytes of models silently. Run `.venv/bin/python -m app.speech.setup_models --all` (or `--stt` / `--tts`) and restart.
- **`whisper.cpp` unavailable:** Verify `tools/whisper.cpp/build/bin/whisper-cli` exists and is executable, and `models/stt/whisper-cpp/ggml-medium-32-2.en.bin` is downloaded.
- **`espeak-ng` missing warning in diagnostics:** Install `sudo zypper install -y espeak-ng` for system-wide tools; Kokoro also uses `espeakng-loader` inside `.venv`.
- **Listen & Repeat marks a spoken word wrong:** Transcript matching compares STT text, **not** acoustic pronunciation or accent quality. Noisy rooms or accents can cause STT substitutions; click **Record again** to retry.

---

## Known Limitations

- Transcript similarity in Listen & Repeat is STT word matching, **not** pronunciation or accent assessment.
- Prompt-injection resistance and instruction-following depend probabilistically on the local LLM, reinforced by backend validators and state ownership.
- CPU inference for Ollama (`qwen2.5:3b`) and `whisper.cpp` (`distil-medium.en`) takes several seconds per request.
- Sessions are in-memory and bounded; restarting the server clears active sessions.
