# Project Context

**Objective:** Small local AI learning platform demonstrating that a local Ollama LLM follows module roles, instructions, restrictions and three global policies. Specification: `MASTERPROMPT.md`.

**Main requirements:** two modules (Socratic coding tutor with an app-controlled `solved` flag; interview prep with structured LLM evaluation and backend-enforced threshold); three global policy files; module registration via `config/skills.yaml`; backend-only LLM config; in-memory sessions; vanilla frontend that exposes no developer configuration.

**Stack:** Python 3.13, FastAPI, Uvicorn, Pydantic, PyYAML, httpx, python-dotenv, uv. Ollama (`/api/chat`). Vanilla HTML/CSS/JS.

**Constraints:** no LangChain/vector DB/embeddings/external LLM APIs/auth/DB/code execution; no automatic model downloads; keep lightweight; no comprehensive test suite.

**Current implementation state:** see `PROGRESS.md` and `TASKS.md`.

**Environment notes:** `uv` may not be installed system-wide; it was bootstrapped in a temporary venv. Default model `qwen2.5:3b` (CPU only; replies take tens of seconds). Git remote: `git@github.com:prjzwl/tutor-engine.git` (branch `main`).
