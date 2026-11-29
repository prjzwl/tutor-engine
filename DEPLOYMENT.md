# Deployment Guide (`tutor-engine`)

Use this guide to deploy `tutor-engine` locally on a single machine, on a cloud VM, or on a managed container platform while your main backend and frontend handle authentication, user data, and public traffic.

---

## 1. System Overview

The repository includes [Dockerfile](file:///data/Projects/tutorengine/Dockerfile) and [docker-compose.yml](file:///data/Projects/tutorengine/docker-compose.yml), which run four coordinated pieces:

```text
                       tutor-engine-net (Docker bridge network)
  ┌──────────────────────────────────────────────────────────────────────┐
  │                                                                      │
  │  ollama-init (one-shot) ──pulls model──▶ ollama (tutor-ollama:11434) │
  │       │                                          ▲                   │
  │       └─completes                                │                   │
  │                                                  │ OLLAMA_BASE_URL   │
  │  speech-models-init (setup profile) ──writes──▶ ./models:/app/models │
  │                                                  ▲                   │
  │                                                  │ loads on boot     │
  │  tutor-engine (FastAPI, port 8000, 1 worker) ────┘                   │
  │       └── persists cache/temp ────────────────▶ tutor_data:/app/data │
  └──────────────────────────────────────────────────────────────────────┘
```

- **`ollama`** keeps LLM weights in the named volume `ollama_data` and does **not** bind host port `11434` by default (preventing collisions with a host Ollama install).
- **`ollama-init`** automatically pulls `${OLLAMA_MODEL:-qwen2.5:3b}` on first boot if absent (`OLLAMA_AUTO_PULL=true`).
- **`tutor-engine`** runs a **single Uvicorn worker** (`python -m app.main`) because active sessions are stored in memory.
- **Speech engines inside Docker:** `faster_whisper` (STT), `kokoro` (TTS), `piper` (TTS), and `browser` (client TTS descriptor) run out of the box. Host-compiled `whisper_cpp` (`tools/whisper.cpp/...`) is native host-only.

---

## 2. Hardware & Cost Sizing (Local vs Cloud Decision Guide)

Choose hardware based on **which LLM and speech options** you run:

| Deployment Profile | CPU / GPU | RAM | Disk Needed | Typical Latency & Tradeoffs |
|---|---|---|---|---|
| **Local / Self-Hosted or Cloud CPU VM** (`ollama` + `faster_whisper` + `kokoro`) | 4–8 vCPU | 8–16 GB | ~8–12 GB | \$0 LLM API fees; cold Ollama CPU turn takes ~20–90s+, warm turns ~5–25s |
| **GPU Server** (`ollama` on NVIDIA GPU + local speech) | 4+ vCPU + ≥6–8 GB VRAM | 8–16 GB | ~10–15 GB | Fast (1–3s LLM turns), handles concurrent users cleanly; needs `nvidia-container-toolkit` |
| **Lightweight Cloud Mode** (`gemini` cloud LLM + `faster_whisper` + `kokoro` or `browser` TTS) | 2–4 vCPU | 2–4 GB (`~1.5 GB` with `browser` TTS) | ~3–5 GB | No Ollama container needed; fast cloud LLM responses; pays per Gemini token |

**Disk breakdown:**
- Base `tutor-engine` Python CPU image (without CUDA bloat): ~2–3 GB
- `ollama/ollama:latest` image + `qwen2.5:3b` model: ~2–3 GB
- Downloaded default speech models (`./models/` for `faster_whisper` `small.en` + `kokoro` `af_heart`): ~780 MiB (`./models/` is gitignored)

---

## 3. Quick Setup Tutorial (Laptop or Any Fresh Linux VPS)

Prerequisites: **Git**, **Docker Engine**, and **Docker Compose v2** (`docker compose version`).

### Step 1: Clone & Configure Environment

```bash
git clone <your-repo-url> tutor-engine
cd tutor-engine
cp .env.example .env
```

Edit `.env` for microservice/production behavior:

```env
# Required only if users can pick Google AI - Gemini
GEMINI_API_KEY=your-real-google-ai-studio-key

# Recommended when running behind your own main backend
SERVE_DEMO_UI=false
INTERNAL_API_KEY=generate-a-long-random-secret-here

# Keep port 8000 bound to localhost on the host unless exposing over a VPC firewall
TUTOR_BIND_IP=127.0.0.1
TUTOR_PORT=8000
```

> Never commit `.env` to Git (`.env` is already gitignored, and `.dockerignore` keeps `.env` out of built images).

### Step 2: Bootstrap Speech Weights Into `./models/` First

On a server with an empty `./models/` directory, download `faster_whisper` + `kokoro` **before** starting `tutor-engine`:

```bash
docker compose --profile setup run --rm speech-models-init
```

*(Note: if you ever run `speech-models-init` while `tutor-engine` is already running, restart `tutor-engine` afterward with `docker compose restart tutor-engine` so its startup loader detects the downloaded weights.)*

### Step 3: Build & Start the Stack

```bash
docker compose up -d --build
docker compose logs -f ollama-init tutor-engine
```

`ollama-init` pulls `qwen2.5:3b` (one time, stored in `ollama_data`), then exits cleanly (`0`), allowing `tutor-engine` to start and pass its `/api/health` check.

### Step 4: Verify Services

```bash
curl -s http://127.0.0.1:8000/api/health
curl -s -H "X-Internal-API-Key: <your-secret>" http://127.0.0.1:8000/api/ai/health
curl -s -H "X-Internal-API-Key: <your-secret>" http://127.0.0.1:8000/api/speech/health
```

> **Note for GPU servers:** Uncomment the `deploy.resources.reservations.devices` block under `ollama:` in [docker-compose.yml](file:///data/Projects/tutorengine/docker-compose.yml) (requires `nvidia-container-toolkit` installed on the host).

---

## 4. Deployment Topologies (Once You Pick Local vs Cloud)

### Option A — Same-Host Docker Compose (Local Machine or Single Cloud VPS)

Best if your **Frontend + Main Backend + `tutor-engine`** run on one server:

1. Keep `TUTOR_BIND_IP=127.0.0.1` in `.env` (or remove `ports:` completely in production so only Docker containers can reach `tutor-engine`).
2. Attach your main backend's Compose service to the external network `tutor-engine-net` and call `http://tutor-engine:8000/api/...`.
3. Put **Nginx**, **Caddy**, or **Traefik** with HTTPS in front of your **Frontend** and **Main Backend** only — do **not** expose `tutor-engine` or `ollama` directly to the public internet.

### Option B — Dedicated AI VM Inside a Cloud VPC

Best if your Main Backend runs on one cloud instance/PaaS and you put GPU/heavy-CPU Ollama + `tutor-engine` on a separate VM:

1. Deploy `docker compose up -d` on the AI VM.
2. Restrict VPC/Security Group ingress so **only your Main Backend's private IP** can reach port `8000` (never open `8000` or `11434` to `0.0.0.0/0`).
3. Set `INTERNAL_API_KEY` (mandatory) and terminate TLS in front of the AI VM (Caddy/Nginx/internal ALB) or connect over a private VPC/WireGuard tunnel.
4. Set `TUTOR_BIND_IP=0.0.0.0` (or the VM's private VPC IP) in `.env`.

### Option C — Managed Cloud Container Platform (ECS, Fly.io, Render, Railway, Cloud Run) Using Gemini

If you decide not to host Ollama at all and want Gemini-only cloud inference:

1. Deploy the [Dockerfile](file:///data/Projects/tutorengine/Dockerfile) directly without `ollama` / `ollama-init`.
2. In [config/ai.yaml](file:///data/Projects/tutorengine/config/ai.yaml), set `default_provider: gemini` and `providers.ollama.enabled: false` (otherwise `/api/health` checks Ollama too).
3. Configure platform env vars:
   - `APP_HOST=0.0.0.0`
   - `APP_PORT=8000`
   - `SERVE_DEMO_UI=false`
   - `INTERNAL_API_KEY=<strong-random-secret>`
   - `GEMINI_API_KEY=<your-google-ai-studio-key>`
4. Mount a persistent disk at `/app/models` (or populate it at deploy time / bake the chosen weights only if your platform lacks persistent disks; or set `tts.provider: browser` in [config/speech.yaml](file:///data/Projects/tutorengine/config/speech.yaml) for smaller footprint).
5. **Keep replica count = `1`** (and avoid aggressive scale-to-zero if holding active sessions or avoiding ~5s speech model reload latency).

---

## 5. Environment Variables Reference

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | unset | Google AI Studio API key (backend only) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Override Gemini model ID from [config/ai.yaml](file:///data/Projects/tutorengine/config/ai.yaml) |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Ollama model tag pulled by `ollama-init` & used by `tutor-engine` |
| `OLLAMA_AUTO_PULL` | `true` | Set `false` to skip automatic `ollama pull` in `ollama-init` |
| `DOCKER_OLLAMA_BASE_URL` | `http://ollama:11434` | Overrides Ollama endpoint inside Docker so local `.env` `localhost` URLs never break Compose |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Native (non-Docker) Ollama endpoint override |
| `APP_HOST` / `APP_PORT` | `127.0.0.1` / `8000` (`0.0.0.0:8000` in Compose) | FastAPI bind host/port inside container/process |
| `TUTOR_BIND_IP` / `TUTOR_PORT` | `127.0.0.1` / `8000` | Host interface and port published by Compose (`8001` avoids colliding with native `app.main`) |
| `SERVE_DEMO_UI` | `true` | Set `false` to disable `frontend/` at `/` and run headless API-only |
| `INTERNAL_API_KEY` | unset | If non-empty, requires matching `X-Internal-API-Key` header on `/api/*` (except `/api/health`) |
| `CORS_ALLOW_ORIGINS` | unset | Comma-separated origins (leave unset when only your main backend calls `tutor-engine`) |
| `CONFIG_PATH` / `AI_CONFIG_PATH` / `SPEECH_CONFIG_PATH` | `config/*.yaml` | Custom YAML file paths |

---

## 6. Production Checklist & Day-2 Operations

- **Keep 1 Uvicorn worker / 1 container replica:** Active sessions live in RAM ([session_manager.py](file:///data/Projects/tutorengine/app/session_manager.py)). Multiple workers or replicas will randomly return `404 Session not found`.
- **Serve the public site over HTTPS:** Browser `MediaRecorder` blocks microphone access on plain HTTP origins (except `localhost`/`127.0.0.1`).
- **Reverse proxy limits:** If Nginx/Caddy sits in front of your main backend or `tutor-engine`, raise read/proxy timeouts to **`>= 300s`** (for CPU Ollama inference) and request body size to **`>= 20m`** (15 MB audio upload cap + multipart overhead).
- **Keep `/docs` private:** Leave `tutor-engine` off the public internet (or keep `SERVE_DEMO_UI=false` behind a private network/firewall) so Swagger UI isn't publicly exposed.
- **Updating configs/skills without rebuilding:** Uncomment the `:ro` bind mounts (`./config:/app/config:ro`, `./skills:/app/skills:ro`, `./policies:/app/policies:ro`) in [docker-compose.yml](file:///data/Projects/tutorengine/docker-compose.yml), edit YAML, and run `docker compose restart tutor-engine`.
- **Upgrading or pulling a different Ollama model:** Change `OLLAMA_MODEL` in `.env` and run `docker compose up -d` (`ollama-init` automatically runs and pulls the new tag into `ollama_data`).

### Common Issues

| Symptom | Fix |
|---|---|
| `/api/speech/health` shows `model_available: false` or `loaded: false` | Run `docker compose --profile setup run --rm speech-models-init` then `docker compose restart tutor-engine`. |
| `tutor-engine` waits forever on startup | Check `docker compose logs ollama-init` — it is likely still downloading the Ollama model for the first time. |
| `ollama` connection fails inside Docker even though host Ollama works | Ensure `DOCKER_OLLAMA_BASE_URL` isn't overridden to `localhost`/`127.0.0.1` (`tutor-engine` must reach `http://ollama:11434`). |
| `whisper_cpp` fails inside Docker | Switch `stt.provider` to `faster_whisper` in [config/speech.yaml](file:///data/Projects/tutorengine/config/speech.yaml) — `tools/whisper.cpp` is host-compiled only. |
