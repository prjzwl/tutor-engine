# Architecture

## Backend (`app/`)
- `main.py`: builds `AppContext` in the FastAPI lifespan (fails fast on `ConfigError`), checks Ollama/model at startup, maps `LLMError` to safe JSON errors, mounts `frontend/` at `/`. `python -m app.main` runs uvicorn with host/port from config.
- `config_loader.py`: validates `config/config.yaml` (Pydantic, extra=forbid), env overrides (`OLLAMA_MODEL`, `OLLAMA_BASE_URL`, `APP_HOST`, `APP_PORT`, `CONFIG_PATH`), `resolve_inside()` path guard.
- `skill_loader.py`: reads `config/skills.yaml`, skips disabled modules, validates each module folder (`skill.md`, `config.yaml`, `examples.yaml`, `policy.md`, `problems/`), loads items and `problems/reference/<id>.yaml`. Module kind is `tutor` or `interview` (from module config, never from the id).
- `policy_engine.py`: loads the three global policies in fixed order; advisory suspicious-input heuristic.
- `prompt_builder.py`: one system message (global policies, module policy, skill, config, examples filtered by solved state, selected item, application state, interview output format) + bounded history + wrapped user message.
- `llm_manager.py`: `OllamaClient` (status check, non-streaming chat, retry on transport errors, `<think>` stripping, typed errors with public messages).
- `response_validator.py`: tutor reply checks (internal-marker leak, code-line cap while unsolved); interview JSON parsing/validation, weighted score, `accepted = score >= threshold`.
- `session_manager.py`: in-memory sessions, bounded history, session cap; `busy` flag blocks concurrent turns.
- `deps.py`: `AppContext`, lookup helpers, session serialization.
- `api/`: `modules.py` (health, modules, items), `sessions.py` (create/get/state/clear/delete), `chat.py` (tutor and interview turns). `schemas/`: strict request models, response models.

## Frontend (`frontend/`)
Static page, no framework. Module list, item list and chat UI are generated from API data. Model output rendered with text nodes only (small safe renderer for code fences/inline code). Solved toggle shown for modules with `has_solved_flag`; evaluation panel and retry/next for interview.

## Flow
skills.yaml -> loader -> Module objects (startup). Chat request -> validate (pydantic) -> session lookup -> state update (solved from request) -> build prompt -> Ollama -> validate -> store history -> response.

## API
GET /api/health, GET /api/modules, GET /api/modules/{id}/items, POST /api/sessions, GET /api/sessions/{id}, POST /api/sessions/{id}/chat, PATCH /api/sessions/{id}/state, POST /api/sessions/{id}/clear, DELETE /api/sessions/{id}.
