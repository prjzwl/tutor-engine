# Changelog

- Initial implementation: backend (FastAPI), config/skill/policy loaders, prompt builder, Ollama client, response validator, in-memory sessions.
- Added modules `socratic_coding_tutor` (3 problems, solved flag) and `interview_prep` (9 questions, rubric scoring, backend threshold).
- Added vanilla frontend, README.md, SKILL_LOADING_GUIDE.md, `.agents/` docs.
- Strengthened per-request state tag in the user wrapper so the solved flag reliably overrides earlier refusals/permissions in history.
- Raised `llm.request_timeout` to 300 s for CPU-only models.
