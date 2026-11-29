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

**Stage:** Phase 5 complete — real TTS and STT provider comparison benchmarked and YAML provider switching verified.

**Verified (Phase 5):**
- Benchmarked Kokoro (`af_heart`, 24 kHz) vs Piper (`en_US-lessac-medium`, 22.05 kHz) across 3 lesson sentences at speeds `1.0` and `0.85` plus disk-cache hit check (`0 ms`).
  - Kokoro: 6573 ms cold load, 1278–1731 ms synthesis, valid speed slowdown.
  - Piper: 404 ms cold load, 82–143 ms synthesis, valid speed slowdown.
  - Browser TTS: explicit `{mode: "browser", language: "en-US", rate: 0.9}` verified.
- Benchmarked `faster_whisper` (`small.en`, CPU `int8`) vs `whisper_cpp` (`ggml-medium-32-2.en.bin`, 4 threads) on all 6 generated WAV samples (3 Kokoro + 3 Piper, normalized to 16 kHz mono):
  - `faster_whisper`: 738 ms load, 3216–3451 ms per clip, 6/6 exact transcripts.
  - `whisper_cpp`: 0 ms persistent load (subprocess), 15437–16475 ms per clip, 6/6 exact transcripts.
- Verified YAML-only provider switching via `SPEECH_CONFIG_PATH` (`whisper_cpp` + `piper`) with zero Python edits.
- Documented real metrics, caveats (synthetic clips vs live mic speech), model paths/sizes, and licences in `SPEECH_PROVIDERS.md`.

**Next recommended action:** Execute Phase 6 (Guided Conversation & Independent Roleplay Assessment via `prompt_builder.py`, `response_validator.py`, `/api/speaking/sessions/{id}/conversation`, and `/api/speaking/sessions/{id}/assess`).
