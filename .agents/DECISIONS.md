# Decisions

1. **Repo bootstrap:** the directory was not a git repo; ran `git init -b main` and added the given remote (remote was empty) instead of cloning into a non-empty directory (which contained `MASTERPROMPT.md`).
2. **uv bootstrap:** `uv` was not installed; installed it into a throwaway venv outside the repo (`pip install uv`) and used it to create `.venv` and `uv.lock`. Not installed globally.
3. **Model:** `qwen2.5:3b` (installed locally; the spec's `qwen3:8b` example is not installed). Changeable via config/env.
4. **Non-streaming chat only:** simpler, and interview evaluation needs the complete JSON anyway. Spec allows non-streaming.
5. **`skill.kind` (`tutor`|`interview`) in module config.yaml** drives behavior so no module ids are hardcoded in Python. `items.public_fields` controls what the UI sees.
6. **Reference solutions** live in `problems/reference/<id>.yaml` and are loaded into the prompt only when `solved=true`. `teacher_notes` in problem files (conceptual, no code) are in the prompt but not in public fields.
7. **Interview score:** backend recomputes score from the model's component scores using configured weights (falls back to the model's overall score). Acceptance threshold set to 70 (spec example 90) because small local models rarely score 90; configurable.
8. **Extra endpoint** `POST /api/sessions/{id}/clear` (spec says "clear or delete") so clearing keeps the item and solved flag.
9. **Tutor output enforcement:** while unsolved, replies with more than `max_code_lines_unsolved` fenced code lines are rewritten once, then replaced by a fallback; replies containing prompt section markers or the Ollama URL are treated as leaks. Heuristic only.
10. **Health endpoint** exposes only a boolean and generic message; details are logged server-side.
11. **Port binding / Ollama access** in the dev sandbox required unsandboxed runs; not a project concern.
12. **Preserve pre-existing local edits:** `skills/interview_prep/skill.md`, `skills/socratic_coding_tutor/skill.md`, and untracked `skills/*/1skill.md` existed as unstaged user files before Iteration 2 started. Keep them untouched and always stage explicit paths (`git add <files>`) rather than `git add -A`.
13. **CPU-only PyTorch index in `pyproject.toml`:** Host has no NVIDIA GPU (`nvidia-smi` absent). Configure an explicit `pytorch-cpu` uv index (`https://download.pytorch.org/whl/cpu`) for `torch` so `kokoro` does not pull ~2.5 GB of CUDA wheels.
14. **`skill.kind: speaking` extension:** Extend `app/skill_loader.py` with `kind: "speaking"`, optional `items.content_dir` (default `"problems"`), and `optional_public_fields` so `english_speaking_tutor` can organize YAML lessons under `lessons/{listen_repeat,conversations,roleplay}/` without altering existing `tutor` or `interview` modules.
15. **Deterministic TTS disk cache:** Cache synthesized WAV files under `data/tts_cache/<sha256[:24]>.wav` keyed by `(provider, voice_or_model, speed, text)` so repeated plays of lesson sentences or diagnostics avoid redundant CPU synthesis.
16. **Explicit model downloader (`app/speech/setup_models.py`):** Models are never auto-downloaded during FastAPI startup; `setup_models.py` fetches missing files into `models/` and `tools/` remain gitignored.
