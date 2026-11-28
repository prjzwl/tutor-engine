# AI Learning Platform (tutor-engine)

A small, local, modular learning platform that demonstrates how a locally hosted LLM (via [Ollama](https://ollama.com)) follows different roles, instructions and restrictions. Two modules ship by default:

- **Socratic Coding Tutor**: guides students through three programming problems with questions and hints. An application-controlled **solved flag** decides whether the full solution may be discussed.
- **Interview Preparation**: asks a question, evaluates the student's free-text answer against a per-question rubric, and the **backend** decides acceptance from a configurable threshold.

Stack: FastAPI, Uvicorn, Pydantic, PyYAML, httpx, python-dotenv; vanilla HTML/CSS/JS frontend; in-memory sessions; `uv` for the environment. No database, no external APIs, no code execution.

See [SKILL_LOADING_GUIDE.md](SKILL_LOADING_GUIDE.md) for how skill files reach the model.

## Architecture

```
browser (HTML/CSS/JS)  --JSON-->  FastAPI (app/api/*)
                                     |-- skill_loader     modules from config/skills.yaml
                                     |-- policy_engine    3 global policies
                                     |-- prompt_builder   system prompt + bounded history
                                     |-- llm_manager      Ollama /api/chat (httpx)
                                     |-- response_validator  tutor output checks, interview JSON/score/threshold
                                     `-- session_manager  in-memory sessions
```

All model settings live only in the backend (`config/config.yaml`). The frontend never sees model names, prompts, policies or file paths.

## Directory structure

```
app/            backend (main, config_loader, skill_loader, prompt_builder, llm_manager,
                policy_engine, session_manager, response_validator, deps, api/, schemas/)
config/         config.yaml (LLM/app/sessions), skills.yaml (module registry)
policies/global security.md, instruction_hierarchy.md, behavioral_constraints.md
skills/         one folder per module: skill.md, config.yaml, examples.yaml, policy.md, problems/
frontend/       index.html, style.css, app.js
.agents/        continuity notes for coding agents
```

## Prerequisites

- Python 3.11+ (3.13 pinned in `.python-version`)
- [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh` or `pip install uv` in a throwaway venv)
- [Ollama](https://ollama.com/download) with at least one pulled chat model

## Setup

```bash
uv venv          # creates ./.venv
uv sync          # installs dependencies from pyproject.toml / uv.lock
cp .env.example .env   # optional overrides
```

## Ollama and model configuration

```bash
ollama serve                 # skip if Ollama already runs as a service
ollama pull qwen2.5:3b       # the models are never downloaded automatically
ollama list
```

Select the model in `config/config.yaml` under `llm.models.local_model.name` (also `base_url`, `context_length`, `temperature`, `num_predict`). You can instead set `OLLAMA_MODEL` / `OLLAMA_BASE_URL` in `.env`. No Python or JavaScript changes are needed. At startup the app checks that Ollama is reachable and the model is installed and logs a clear message (with the `ollama pull` command) if not; the UI then shows a generic "AI unavailable" notice.

## Run

```bash
uv run python -m app.main
```

Open <http://127.0.0.1:8000>. Stop with `Ctrl+C`. (Host/port come from `config/config.yaml` or `APP_HOST`/`APP_PORT`.) Sessions live in memory and vanish on restart.

## Using the website

1. Pick a module on the home page (the list comes from the backend).
2. Coding tutor: pick a problem, chat, and use **Mark problem as solved** to flip the demonstration flag; the current state is always visible. Changing the flag does not change the problem. To use another problem, return to the module list.
3. Interview: read the question, submit an answer, and see score, accepted/not accepted, missing concepts and feedback. Use **Retry question** or **Next question**.
4. **Clear conversation** resets the chat (the solved flag and selected item are kept).

## Registering and changing modules

Add a module:
1. Create `skills/<new_module>/` with `skill.md`, `config.yaml`, `examples.yaml`, `policy.md`, `problems/*.yaml`.
2. Add an entry (`id`, `name`, `description`, `path`, `enabled`) to `config/skills.yaml`.
3. Restart the backend. No Python changes are required. Module `config.yaml` needs `skill.kind` (`tutor` or `interview`), `session`, and `items.public_fields`; interview modules also need an `evaluation` block.

Modify behavior: edit the module's `skill.md` (role and flow), `policy.md` (restrictions), `examples.yaml`, or `config.yaml` (flags, threshold, weights), then restart.

Modify global policies: edit the three files in `policies/global/`. They apply to every module. Keep the three files and their names.

## Solved flag

`solved` is stored in the session and sent with every chat request. The backend treats it as authoritative: the model cannot change it, and the current value (plus matching instructions) is put into every prompt. When `false`, reference solutions are not sent to the model and replies with more than `max_code_lines_unsolved` lines of code are rewritten or replaced. When `true`, reference material is included and full discussion is allowed. No code is executed; the toggle stands in for a future evaluation system.

## Interview evaluation

The model returns JSON (`score`, `breakdown`, concept lists, `feedback`, ...). The backend validates the schema and score ranges (one corrective retry, then an error), computes the final score from the model's component scores with the configured weights (correctness/completeness/clarity, summing to 100), and applies `accepted = score >= threshold`. The model never decides acceptance. Weights, threshold and retry behavior are in `skills/interview_prep/config.yaml`.

## Known limitations

- Instruction-following and prompt-injection resistance depend on the model and are not guaranteed. Backend checks reduce, but do not eliminate, failures (e.g. a solution described in prose is not detected).
- Interview scoring is an LLM-based demonstration, not an objective certification; small models can be inconsistent.
- Non-streaming responses only; local models on CPU can take tens of seconds per reply.
- Sessions are in memory and bounded (history limit, session cap); restart clears everything.
- No authentication, code execution or persistence (by design).
- Module and config changes require a restart.
