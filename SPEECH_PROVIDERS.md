# Speech Providers Guide and Benchmark Comparison

This guide documents the modular STT and TTS providers configured in `config/speech.yaml`, their model locations and disk sizes, licensing notes, and real measurements collected on this host (`openSUSE Leap 16.0`, 8-core x86_64 CPU, no GPU).

## 1. Installed Models & Storage Layout

| Role | Provider | Model / Voice | Storage Path | Disk Size |
| :--- | :--- | :--- | :--- | :--- |
| STT | `faster_whisper` | `small.en` (CTranslate2 `int8`) | `models/stt/faster-whisper/small.en` | 463.58 MiB (464 MB) |
| STT | `whisper_cpp` | `ggml-medium-32-2.en.bin` (`distil-medium.en`) | `models/stt/whisper-cpp/ggml-medium-32-2.en.bin` | 757.23 MiB (758 MB) |
| STT binary | `whisper_cpp` | `whisper-cli` (CMake Release build) | `tools/whisper.cpp/build/bin/whisper-cli` | 82 MB (`tools/whisper.cpp/`) |
| TTS | `kokoro` | `kokoro-v1_0.pth` + `voices/af_heart.pt` | `models/tts/kokoro/` | 312.56 MiB (313 MB) |
| TTS | `piper` | `en_US-lessac-medium.onnx` + `.onnx.json` | `models/tts/piper/` | 60.28 MiB (61 MB) |

Cached synthesized WAV files are stored under `data/tts_cache/` (SHA-256 keyed by provider, voice/model, speed, and text). Temporary normalized recordings under `data/temp_audio/` are deleted immediately after processing when `audio.delete_after_processing: true`.

---

## 2. Switching Providers (`config/speech.yaml`)

Only the selected STT and TTS providers are loaded at startup. Edit `config/speech.yaml` and restart the backend (`uv run python -m app.main`); no Python or JavaScript changes are required.

- **Select `faster_whisper`:** set `stt.provider: faster_whisper` (change model size under `stt.providers.faster_whisper.model`, e.g. `base.en` or `small.en`, then run `python -m app.speech.setup_models --stt faster_whisper`).
- **Select `whisper_cpp`:** set `stt.provider: whisper_cpp` (uses `tools/whisper.cpp/build/bin/whisper-cli` and `models/stt/whisper-cpp/ggml-medium-32-2.en.bin`).
- **Select `kokoro`:** set `tts.provider: kokoro` (adjust `voice`, `lang_code`, or `speed` under `tts.providers.kokoro`).
- **Select `piper`:** set `tts.provider: piper` (adjust `model`, `config`, or `speed` under `tts.providers.piper`).
- **Select `browser` TTS fallback:** set `tts.provider: browser` to return `{mode: "browser", text, language, rate}` for client-side `window.speechSynthesis`.

---

## 3. Observed TTS Comparison

Measured sequentially on CPU (`speed: 1.0` and `speed: 0.85`) across three beginner lesson sentences.

| Provider | Voice | Cold Load (ms) | Sample Rate | Sentence 1 (`1.0` / `0.85`) | Sentence 2 (`1.0` / `0.85`) | Sentence 3 (`1.0` / `0.85`) | Cached Hit |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `kokoro` | `af_heart` | 6573 | 24,000 Hz | 1482 ms (1.95s) / 1420 ms (2.175s) | 1278 ms (1.95s) / 1429 ms (2.225s) | 1405 ms (2.10s) / 1731 ms (2.425s) | 0 ms |
| `piper` | `en_US-lessac-medium` | 404 | 22,050 Hz | 143 ms (1.474s) / 112 ms (1.614s) | 82 ms (1.324s) / 85 ms (1.428s) | 93 ms (1.474s) / 104 ms (1.683s) | 0 ms |

Sentences tested:
1. `"Hello, my name is John."`
2. `"I live in Bengaluru."`
3. `"I would like a cup of coffee."`

Observations:
- Both providers generated valid mono PCM WAV files playable in standard browsers and responded cleanly to `speed: 0.85` (lengthening output duration).
- Both kept a single model instance in memory across requests until `unload()`.
- `piper` initialized and synthesized faster on CPU with smaller disk usage; `kokoro` produces 24 kHz audio and includes multiple voices under `hexgrad/Kokoro-82M`. Choose based on voice preference and CPU budget.

---

## 4. Observed STT Comparison

Measured sequentially on CPU using the exact same 6 normalized 16 kHz mono WAV recordings (3 Kokoro + 3 Piper outputs).

| Provider | Model | Startup Load (ms) | Sample Source | Sentence 1 (`Hello, my name is John.`) | Sentence 2 (`I live in Bengaluru.`) | Sentence 3 (`I would like a cup of coffee.`) | Errors |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: |
| `faster_whisper` (`int8`) | `small.en` | 738 | Kokoro | Exact match (3437 ms) | Exact match (3298 ms) | Exact match (3277 ms) | None |
| `faster_whisper` (`int8`) | `small.en` | *(reused)* | Piper | Exact match (3216 ms) | Exact match (3451 ms) | Exact match (3347 ms) | None |
| `whisper_cpp` (`threads=4`) | `ggml-medium-32-2.en.bin` | 0 *(CLI per call)* | Kokoro | Exact match (16475 ms) | Exact match (16108 ms) | Exact match (15631 ms) | None |
| `whisper_cpp` (`threads=4`) | `ggml-medium-32-2.en.bin` | 0 *(CLI per call)* | Piper | Exact match (15437 ms) | Exact match (15950 ms) | Exact match (16004 ms) | None |

> **Important limitation of this scripted test:** All 6 benchmark inputs above were clean synthetic TTS recordings. Live microphone recordings — particularly natural Indian English accents, varied speaking rates, and background noise — were not part of this scripted run and should be evaluated interactively via the **Listen & Repeat** or **Speech Diagnostics** UI before drawing conclusions about real-world recognition accuracy.

Observations:
- `faster_whisper` keeps `small.en` loaded in RAM (`738 ms` once at startup, `~3.2–3.5 s` per short clip on CPU).
- `whisper_cpp` runs `whisper-cli` as an isolated subprocess per request (`~15.4–16.5 s` per short clip including reloading the 757 MiB `ggml-medium-32-2.en.bin` file each call, using zero persistent Python RAM between calls).

---

## 5. Licensing Notes

- **`faster-whisper`** (`SYSTRAN/faster-whisper`): MIT License.
- **`whisper.cpp`** (`ggml-org/whisper.cpp`): MIT License; `distil-whisper/distil-medium.en` weights are MIT License.
- **`kokoro`** (`hexgrad/kokoro`): Apache License 2.0.
- **`piper-tts`** (`OHF-Voice/piper1-gpl`): **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)**.
- **Piper voice `en_US-lessac-medium`** (`models/tts/piper/MODEL_CARD`): Licensed separately from the Piper engine under the **Blizzard Challenge 2013 Lessac dataset license** (`https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html`). Always verify each individual Piper voice's `MODEL_CARD` and origin corpus terms separately before redistribution or commercial deployment.
