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

**Stage:** Phase 6 complete — Guided Conversation and Independent Roleplay Assessment implemented and verified live against Ollama (`qwen2.5:3b`) + Kokoro + faster-whisper.

**Verified (Phase 6):**
- Offline prompt/validator/API error checks passed: `build_messages()` mode-filtered examples and output specs, `parse_speaking_turn()` JSON parsing + plain-text fallback + leak replacement, `parse_speaking_assessment()` + 5-criterion `speaking_final_score()` + backend threshold enforcement, 400 guards for `/conversation` on `listen_repeat` and `/assess` with zero user turns.
- Live Ollama (`qwen2.5:3b`) end-to-end verification passed:
  - Guided Conversation (`conv_ordering_food`): text turn returned contextual reply + Kokoro WAV audio (`2216 ms`); voice upload turn transcribed `"Can I see the menu, please?"` via `faster_whisper` -> contextual Ollama reply -> Kokoro WAV.
  - Independent Roleplay (`roleplay_shopkeeper`): in-character reply -> `/assess` returned 5-criterion rubric breakdown, backend-computed `score: 90`, `passed: True` (`threshold: 70`), `mistakes`, `useful_vocabulary`, `summary`, and non-pronunciation disclaimer.

**Next recommended action:** Execute Phase 7 (frontend `#view-speaking` UI for Listen & Repeat, Guided Conversation, Roleplay Assessment, and Speech Diagnostics; full end-to-end live server check across all 3 modules; `README.md`, `SKILL_LOADING_GUIDE.md`, and final `.agents/` docs).
