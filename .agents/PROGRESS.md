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

**Stage:** Phase 4 complete — `english_speaking_tutor` registered, YAML lessons/scenarios created, and Listen-and-Repeat pipeline verified end-to-end (offline, zero LLM calls).

**Verified (Phase 4):**
- Extended `app/skill_loader.py` for `kind: "speaking"`, `items.content_dir`, `optional_public_fields`, `speaking` config, and recursive non-`reference` YAML loading.
- Created `skills/english_speaking_tutor/` (`config.yaml`, `skill.md`, `policy.md`, `examples.yaml`) plus 8 YAML items: 3 `listen_repeat` lessons (exact 15 sentences from `MASTERPROMPT2.md` §12), 3 `guided_conversation` scenarios, and 2 `roleplay_assessment` scenarios.
- Registered `english_speaking_tutor` in `config/skills.yaml`; added `speaking_state` to `Session` (`app/session_manager.py`); implemented `app/api/speaking.py` (`GET /api/modules/english_speaking_tutor/lessons`, `GET .../lessons/{id}`, `POST/GET/PATCH/DELETE /api/speaking/sessions`, `POST /api/speaking/sessions/{id}/repeat`).
- ASGI verification passed: `GET /api/modules` lists all 3 modules; existing `socratic_coding_tutor` & `interview_prep` routes preserved; Kokoro WAV synthesis -> `/repeat` STT (`faster_whisper`) -> `evaluate_repeat` returned `status='correct'`, `similarity_percent=100`, updated `completed_sentences`, and sentence navigation (`next`/`reset`) worked.

**Next recommended action:** Execute Phase 5 (run real TTS & STT provider comparison tests across Kokoro, Piper, faster-whisper, and whisper.cpp; document actual results and licences in `SPEECH_PROVIDERS.md`).
