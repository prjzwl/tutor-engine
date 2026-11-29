# MASTER PROMPT — Extend Existing AI Learning Platform with English Speaking Tutor and Modular Speech Providers

## 1. Project Context and Primary Objective

You are continuing development of an existing AI-powered learning platform.

**Do not create a new project or replace the existing implementation.** You must first inspect the current repository, understand its architecture, read its project documentation, and continue from its current state.

The platform currently contains two learning modules:

1. `socratic_coding_tutor`
2. `interview_prep`

Your task is to add a third module:

3. `english_speaking_tutor`

The new module must integrate with the existing backend, frontend, configuration system, session management, and module loader.

The primary purpose of this iteration is to implement and test a simple English-speaking learning experience, including audio recording, speech-to-text, text-to-speech, and interchangeable speech providers.

Do not overengineer this implementation. It is a functional prototype, not a production-scale language-learning platform.

---

# 2. Mandatory Development Workflow

Before modifying anything:

1. Inspect the complete repository structure.
2. Inspect the current Git branch, status, and recent commits.
3. Read all existing project continuity documents under `.agents/`.
4. Read the existing `MASTERPROMPT.md`, if present.
5. Inspect the existing backend, frontend, configuration files, module loader, API routes, and both learning modules.
6. Identify which requirements are already implemented and which are incomplete.
7. Prepare a short implementation plan and update `.agents/TASKS.md`.

### Preserve existing work

- Do not overwrite existing implementations without a valid reason.
- Do not remove or simplify existing coding tutor or interview-prep functionality.
- Do not rename existing APIs or configuration structures unnecessarily.
- Reuse existing services and abstractions wherever possible.
- Follow existing naming conventions and coding style.
- Do not introduce duplicate functionality.
- Do not rewrite Git history or force-push.
- Make meaningful commits at logical milestones if the repository already uses Git.

### Continuity documentation

Maintain the existing `.agents/` documentation system.

At minimum, update:

- `PROJECT_CONTEXT.md`
- `ARCHITECTURE.md`
- `TASKS.md`
- `PROGRESS.md`
- `DECISIONS.md`
- `CHANGELOG.md`

Use task checkboxes. Only mark a task complete after verifying it.

At the end, provide a summary of changed files, installed dependencies, downloaded models, configuration options, commands, and anything that could not be completed.

---

# 3. Existing Technology Constraints

Preserve the existing technology stack.

Expected architecture:

- Frontend: HTML, CSS, vanilla JavaScript.
- Backend: Python and FastAPI.
- Environment and dependency management: `uv`.
- LLM: Existing Ollama integration.
- Configuration: YAML.
- Learning content: Markdown and YAML.
- Session storage: In-memory sessions.
- No database for this iteration.

Do not introduce:

- React, Vue, Angular, or another frontend framework.
- LangChain or LangGraph.
- Vector databases or embeddings.
- RAG infrastructure.
- Multi-agent orchestration.
- Authentication systems.
- Cloud services.
- Unnecessary databases.
- Docker unless the existing project already depends on it.
- Unnecessary abstractions or frameworks.

Use the existing `.venv` and `uv` workflow.

Do not create a second Python environment for the English tutor.

If a genuine dependency conflict occurs, document it and resolve it with the smallest reasonable change.

---

# 4. New Module: English Speaking Tutor

Create a data-driven module named:

`english_speaking_tutor`

Register it through the existing module registry, preferably `config/skills.yaml`.

The module must follow the existing module-loading conventions.

Use the existing standard module files where appropriate:

- `skill.md`
- `config.yaml`
- `examples.yaml`
- `policy.md`
- Lesson content directories

Do not hardcode individual lessons inside Python code.

The module should support three learning modes.

## Mode A: Listen and Repeat

This is the first mode to implement and verify completely.

Workflow:

1. Display a sentence to the learner.
2. Generate and play its audio using the selected TTS provider.
3. Allow the learner to replay the sentence.
4. Let the learner record their voice through the browser microphone.
5. Upload the recording to FastAPI.
6. Transcribe the recording using the configured STT provider.
7. Compare the transcript with the expected sentence.
8. Display feedback.

Feedback should include:

- Correct.
- Almost correct.
- Try again.
- Recognized transcript.
- Missing words.
- Extra words.
- Substituted words.
- Option to listen again.
- Option to record again.

Use Python text normalization and `difflib` initially. RapidFuzz may be used if it offers a clear benefit.

Normalize punctuation, capitalization, and harmless whitespace differences.

Allow reasonable variations such as contractions when configured.

Do not require an exact string match.

### Important limitation

Transcript similarity is not pronunciation assessment.

A transcription engine can recognize the correct words even when pronunciation is imperfect. It can also misrecognize clear speech, especially with unfamiliar accents or noisy recordings.

Therefore:

- Do not call the similarity percentage a pronunciation score.
- Do not claim to measure accent quality.
- Describe the result as transcript similarity or word matching.
- Make retries possible when transcription appears incorrect.

## Mode B: Guided Conversation

Implement the architecture and a simple functional prototype.

The learner participates in a scenario-based conversation with an AI character.

Example scenarios:

- Introducing yourself.
- Meeting someone for the first time.
- Ordering food.
- Asking for directions.
- Talking to a shopkeeper.
- Speaking with a university teacher.

Workflow:

1. Load a scenario and its objectives.
2. Display the situation and character.
3. Accept typed or spoken responses.
4. Transcribe spoken responses using the selected STT provider.
5. Send the conversation to the existing Ollama integration.
6. Generate a contextual response.
7. Play the response using the selected TTS provider.
8. Provide corrections and explanations when appropriate.

The AI should:

- Stay within the selected scenario.
- Use beginner-friendly English.
- Avoid unnecessarily complicated vocabulary.
- Correct important mistakes without interrupting every sentence.
- Offer hints when requested.
- Encourage natural communication rather than memorization.

Do not implement a complicated conversational orchestration system.

Reuse the existing LLM manager and prompt-building architecture.

## Mode C: Independent Roleplay / Assessment

Prepare the module architecture for independent roleplay.

The learner receives a situation and character prompt, but not a fixed expected answer.

Evaluate:

- Grammar.
- Vocabulary.
- Sentence construction.
- Relevance to the situation.
- Communication effectiveness.

Provide:

- Mistakes identified.
- Corrected sentences.
- Better alternative expressions.
- Useful vocabulary.
- Suggestions for future practice.

Accept semantically equivalent responses.

Do not require a predefined script.

Keep lesson completion and progression decisions under backend control. The LLM must not independently decide that a lesson has been completed or passed.

Pronunciation assessment must remain separate and must not be claimed unless a dedicated assessment system is actually implemented.

For this iteration, implement a simple assessment prototype or clearly document the remaining work if the first two modes take priority.

---

# 5. Modular Speech Architecture — Mandatory

Speech providers must be independent of lesson logic.

The lesson engine must never directly import or instantiate a specific STT or TTS library.

Use provider interfaces, adapters, and managers.

Suggested structure, adapted to the existing repository:

```text
app/
  speech/
    __init__.py

    stt/
      __init__.py
      base.py
      faster_whisper.py
      whisper_cpp.py

    tts/
      __init__.py
      base.py
      kokoro.py
      piper.py

    stt_manager.py
    tts_manager.py

    audio_utils.py
    speech_evaluator.py
    model_manager.py
    setup_models.py

config/
  speech.yaml
```

Adjust names and locations if the existing architecture has a better convention.

## STT interface

Create a common STT interface.

Conceptually:

```python
class STTProvider:
    def load(self):
        raise NotImplementedError

    def transcribe(self, audio_path):
        raise NotImplementedError

    def unload(self):
        raise NotImplementedError
```

Each STT adapter must implement the same interface.

The STT manager should:

- Read the selected provider from YAML.
- Initialize only the selected provider.
- Reuse the loaded model between requests.
- Provide a consistent transcription result.
- Handle initialization and inference errors.
- Support switching providers through configuration.
- Avoid loading multiple large models simultaneously.

A normalized result should include at least:

- `text`
- `language`, when available
- `duration`, when available
- `provider`
- `model`
- Optional processing-time information

## TTS interface

Create a common TTS interface.

Conceptually:

```python
class TTSProvider:
    def load(self):
        raise NotImplementedError

    def synthesize(self, text):
        raise NotImplementedError

    def unload(self):
        raise NotImplementedError
```

Implement Kokoro and Piper as backend-side providers.

The TTS manager must return a consistent result to the frontend.

For example:

```json
{
  "mode": "audio",
  "audio_url": "/api/speech/audio/example.wav",
  "provider": "kokoro"
}
```

Use the appropriate response format for actual audio delivery.

The architecture must also be capable of supporting browser-side TTS later.

Browser-side TTS is different from server-side TTS. Do not force both into an unsuitable interface.

If browser TTS is retained as a fallback, represent it explicitly, for example:

```json
{
  "mode": "browser",
  "text": "Hello, how are you?",
  "language": "en-US",
  "rate": 0.85
}
```

The frontend should know whether it needs to play generated audio or invoke the browser's speech synthesis API.

## Speech evaluator

Keep the speech evaluator separate from the STT manager.

Expected pipeline:

```text
Browser recording
       |
       v
    STT Manager
       |
       v
    Transcript
       |
       v
  Speech Evaluator
       |
       v
Expected sentence comparison
       |
       v
     Feedback
```

Changing STT providers must not require changes to the evaluator.

Changing TTS providers must not require changes to the lesson engine.

---

# 6. STT Providers to Install and Implement

The first implementation must include two usable STT adapters.

## A. faster-whisper

Official repository:

https://github.com/SYSTRAN/faster-whisper

Python package:

`faster-whisper`

Initial model:

`small.en`

Requirements:

- Implement the faster-whisper adapter.
- Support configurable model size.
- Support CPU and GPU device selection.
- Support configurable compute type.
- Use CPU `int8` as the conservative default.
- Allow `base.en`, `small.en`, and other compatible model names through configuration.
- Avoid downloading a model automatically every time the application starts.
- Reuse the loaded model instance.

Use the official documentation to determine the correct installation and configuration for the current environment.

## B. whisper.cpp

Official repository:

https://github.com/ggml-org/whisper.cpp

Requirements:

- Clone the repository into an appropriate external tools directory, not inside the Python package source.
- Build using CMake and the available C/C++ compiler.
- Verify the resulting executable.
- Implement a Python adapter that invokes the executable safely.
- Use argument arrays with `subprocess`, not shell string interpolation.
- Capture output and errors.
- Apply a reasonable timeout.
- Handle missing executable and missing model errors.
- Return the same normalized STT result as faster-whisper.

Use the current executable and command-line conventions documented by the official repository. Do not assume older executable names.

---

# 7. Distil-Whisper Model for whisper.cpp

In addition to the standard whisper.cpp model options, configure a Distil-Whisper model.

Official model:

https://huggingface.co/distil-whisper/distil-medium.en

Use the compatible GGML model file documented by the model repository, such as:

`ggml-medium-32-2.en.bin`

The model repository documents using this model with whisper.cpp.

Requirements:

- Download the model into the project's external model directory.
- Do not place model weights in Git.
- Configure the model path through YAML.
- Make it selectable independently from the normal faster-whisper model.
- Verify transcription with a sample audio file.
- Report its model size and actual download location.

Do not assume that an arbitrary Hugging Face Transformers checkpoint can be loaded directly by faster-whisper.

Do not add Transformers and PyTorch merely to load this Distil-Whisper model if the compatible whisper.cpp model file works.

Keep the initial comparison simple:

1. faster-whisper with `small.en`.
2. whisper.cpp with `distil-medium.en`.

---

# 8. TTS Providers to Install and Implement

## A. Kokoro

Official repository:

https://github.com/hexgrad/kokoro

Python package:

`kokoro`

Use Kokoro as the primary TTS provider.

Requirements:

- Install the package through `uv`.
- Install required audio and phonemization dependencies.
- Ensure `espeak-ng` is available on the host system.
- Download the necessary model weights.
- Select an appropriate English voice.
- Start with `af_heart` if compatible with the installed version.
- Make voice and speed configurable.
- Generate audio in a browser-compatible format.
- Avoid regenerating identical audio unnecessarily if a simple cache is useful.
- Keep the model loaded between requests.

The backend should generate audio and provide it to the frontend.

## B. Piper

Official maintained repository:

https://github.com/OHF-Voice/piper1-gpl

Python package:

`piper-tts`

Requirements:

- Install Piper through `uv`.
- Download an English voice model.
- Start with `en_US-lessac-medium`, subject to availability and licence.
- Keep the voice model path configurable.
- Implement the Piper adapter.
- Generate audio in a format the frontend can play.
- Keep the model loaded between requests where supported.
- Expose voice selection through YAML.

Check the licence of the Piper implementation and the selected voice separately.

Do not assume every Piper voice has the same licence or usage permissions.

---

# 9. Model and Dependency Management

Keep all model weights and external native tools outside the tracked source code.

Suggested structure:

```text
models/
  stt/
    faster-whisper/
    whisper-cpp/
      distil-medium.en.bin/

  tts/
    kokoro/
    piper/
      en_US-lessac-medium.onnx
      en_US-lessac-medium.onnx.json/

tools/
  whisper.cpp/
```

Adapt the actual paths to the existing repository.

Ensure that:

- Model directories are configurable.
- Model files are not committed to Git.
- `.gitignore` excludes model weights, caches, generated audio, and temporary uploads.
- Downloaded files are not duplicated unnecessarily.
- A model's existence is checked before loading it.
- A missing model produces a helpful error.
- The application does not silently download gigabytes of model files during startup.

Create an explicit setup/download mechanism, such as a small Python setup command or script.

It should:

1. Check required dependencies.
2. Check whether the selected models already exist.
3. Download only missing model files.
4. Verify that downloads succeeded.
5. Report where files were stored.
6. Avoid unnecessary duplicate downloads.

The setup mechanism must be safe to run more than once.

Do not download unrelated models.

## YAML configuration

Create or extend:

`config/speech.yaml`

Use a configuration structure similar to:

```yaml
stt:
  provider: faster_whisper

  providers:
    faster_whisper:
      model: small.en
      device: cpu
      compute_type: int8
      language: en
      beam_size: 5

    whisper_cpp:
      executable: tools/whisper.cpp/build/bin/whisper-cli
      model: models/stt/whisper-cpp/distil-medium.en.bin
      language: en
      threads: 4

tts:
  provider: kokoro

  providers:
    kokoro:
      voice: af_heart
      language: en-US
      speed: 1.0
      output_format: wav

    piper:
      model: models/tts/piper/en_US-lessac-medium.onnx
      config: models/tts/piper/en_US-lessac-medium.onnx.json
      output_format: wav

audio:
  sample_rate: 16000
  channels: 1
  max_duration_seconds: 60
  max_upload_size_mb: 15

  temporary_directory: data/temp_audio
  delete_after_processing: true
```

This is an example structure, not a requirement to copy blindly. Validate it against the actual libraries and existing configuration loader.

Important:

- Only the configured provider should load during normal application startup.
- Switching providers should normally require changing YAML and restarting the backend.
- Switching model sizes or voices should not require changing Python code.
- An entirely new library will still require one new adapter implementation.
- Never expose filesystem paths or internal errors unnecessarily through public API responses.

---

# 10. Audio Recording and Processing

Use browser-native `MediaRecorder` for recording.

The frontend must:

- Request microphone permission only when needed.
- Display recording state.
- Allow the user to stop recording.
- Show the recorded duration.
- Allow recording again.
- Upload the recorded audio to FastAPI.
- Display transcription and evaluation feedback.
- Play TTS audio using the browser audio player.

Do not add a frontend audio framework.

Audio processing:

- Accept common browser recording formats.
- Validate the uploaded file type and size.
- Normalize audio to mono, 16 kHz where needed for STT.
- Use FFmpeg where necessary.
- Use temporary files safely.
- Delete temporary audio after processing.
- Do not trust filenames or paths supplied by the browser.
- Handle empty, malformed, oversized, and unsupported recordings.
- Avoid keeping recordings in memory indefinitely.

Do not store user recordings permanently in this prototype.

---

# 11. Backend API Integration

Reuse existing FastAPI conventions.

Add only the endpoints required by the implementation.

Possible endpoints:

```text
POST /api/speech/transcribe
POST /api/speech/synthesize
GET  /api/speech/providers
GET  /api/speech/health

GET  /api/modules/english_speaking_tutor/lessons
GET  /api/modules/english_speaking_tutor/lessons/{lesson_id}

POST /api/speaking/sessions
POST /api/speaking/sessions/{session_id}/repeat
POST /api/speaking/sessions/{session_id}/conversation
GET  /api/speaking/sessions/{session_id}
DELETE /api/speaking/sessions/{session_id}
```

These are suggested routes. Adapt them to the existing API structure and avoid duplicating existing functionality.

For speech health information, report:

- Selected provider.
- Whether its executable or package is available.
- Whether its configured model exists.
- Whether it initialized successfully.
- A useful error message if unavailable.

Do not expose private filesystem details unnecessarily.

The existing `/api/health` endpoint must continue working.

---

# 12. Initial Lesson Content

Create three simple beginner lessons.

Each lesson should contain five sentences.

### Lesson 1: Introducing Yourself

1. Hello, my name is John.
2. I live in Bengaluru.
3. I am a university student.
4. Nice to meet you.
5. How are you today?

### Lesson 2: Everyday Conversations

1. What are you doing today?
2. I am going to the market.
3. Could you please help me?
4. I will be back soon.
5. Have a nice day.

### Lesson 3: Ordering Food

1. I would like a cup of coffee.
2. Can I see the menu, please?
3. How much does this cost?
4. Could I have some water?
5. Thank you for the food.

Use YAML lesson files.

Suggested format:

```yaml
id: introducing_yourself
title: Introducing Yourself
level: beginner
mode: listen_repeat

sentences:
  - id: sentence_1
    text: "Hello, my name is John."

  - id: sentence_2
    text: "I live in Bengaluru."

  - id: sentence_3
    text: "I am a university student."

  - id: sentence_4
    text: "Nice to meet you."

  - id: sentence_5
    text: "How are you today?"
```

Make lesson loading data-driven.

Adding a lesson should require creating a YAML file, not modifying Python code.

---

# 13. Frontend Requirements

Integrate the module into the existing frontend.

Follow the existing visual design and layout.

The English tutor should include:

- Module selection.
- Lesson selection.
- Lesson progress.
- Sentence display.
- Play sentence button.
- Replay button.
- Record button.
- Stop recording button.
- Recording indicator.
- Transcription result.
- Evaluation feedback.
- Retry button.
- Next sentence button.
- Basic conversation interface.
- Clear loading and error states.

Keep the UI simple and intuitive.

Do not introduce a frontend framework.

### Provider testing

I need to compare the different speech providers.

Do not expose a complicated model configuration interface to ordinary learners.

Instead, provide a simple developer/testing mechanism:

- Provider information should be visible in the speech diagnostics area.
- The selected STT and TTS providers should be displayed.
- A separate test area should allow testing TTS with arbitrary text.
- A separate test area should allow recording a short phrase and viewing its transcription.
- Configuration changes should be made in `config/speech.yaml`.
- A restart should activate the newly selected providers.

Do not create a complicated settings dashboard.

---

# 14. Existing Modules Must Remain Functional

## Socratic Coding Tutor

Preserve its current functionality.

Important existing behavior:

- Problem content is data-driven.
- The learner receives hints and guiding questions.
- Complete solutions are withheld until the authoritative application state marks the problem solved.
- The backend owns the solved state.
- The frontend toggle is only a prototype mechanism, not a production security boundary.

Do not break its existing APIs, content, or interface.

## Interview Prep

Preserve its current functionality.

Important existing behavior:

- One question at a time.
- Natural-language answers.
- Structured LLM evaluation.
- Configurable scoring rubric.
- Example weighting: correctness 50%, completeness 30%, clarity 20%.
- Backend validates the evaluation output.
- Backend determines whether the answer passes.
- Equivalent wording should be accepted.
- Do not reward answer length or confidence.

Do not break its question bank, evaluation logic, or interface.

---

# 15. LLM Integration

Use the existing Ollama integration.

Do not introduce another LLM provider.

For the English tutor:

- Listen-and-repeat must work without an LLM call.
- Guided conversation may use the existing LLM.
- Independent roleplay may use the existing LLM for feedback.
- Keep prompts and module instructions in the existing configuration/content structure.
- Do not send unrelated module content to the model.
- Preserve the existing prompt-building and policy architecture.

The speech pipeline must function independently of the LLM.

---

# 16. System Installation — openSUSE Leap 16

The development environment is openSUSE Leap 16.

Inspect the operating system and existing installed packages before attempting system installation.

Potential system dependencies include:

- `espeak-ng`
- FFmpeg
- C/C++ compiler
- CMake
- Build tools
- Audio libraries

Determine the correct package names for openSUSE Leap 16.

Do not blindly execute Ubuntu/Debian `apt` commands.

Use the system package manager only when required.

Prefer installing Python dependencies through `uv`.

Do not install CUDA-specific packages unless the existing hardware and environment justify them.

For the initial implementation, CPU inference should work.

If GPU acceleration is supported, make it optional and configurable.

If a system dependency cannot be installed due to permissions, explain the exact command and reason rather than silently skipping it.

---

# 17. Manual Verification and Acceptance Criteria

Automated tests are not required for this initial iteration. Perform practical manual verification.

## Existing platform

- Existing application starts.
- Existing module list loads.
- Coding tutor still works.
- Interview prep still works.
- Existing sessions and APIs behave as before.

## English tutor

- English tutor appears in the module list.
- Lessons load from YAML.
- Sentence navigation works.
- Browser microphone permission works.
- Audio recording works.
- Uploaded audio reaches FastAPI.
- STT returns a transcript.
- Transcript comparison produces useful feedback.
- Retry works.
- Kokoro generates playable audio.
- Piper generates playable audio.
- Guided conversation can accept text and voice input if implemented.
- Errors are handled clearly.

## STT provider comparison

Verify:

1. faster-whisper with `small.en`.
2. whisper.cpp with `distil-medium.en`.

Use the same short sample recordings for both providers.

Record:

- Provider.
- Model.
- Recognized transcript.
- Processing time.
- Any error.
- Whether the model loaded successfully.

Do not fabricate benchmark results.

If possible, test with natural Indian English speech, not just a synthetic or native-speaker sample.

## TTS provider comparison

Verify:

1. Kokoro with the configured English voice.
2. Piper with the configured English voice.

Use the same sample sentences for both.

Confirm:

- Audio generation succeeds.
- Audio is playable in the browser.
- Voice selection works.
- Speed configuration works where supported.
- No model is loaded twice unnecessarily.

Do not claim one provider is better without actual comparison.

---

# 18. Performance and Resource Management

This is a local learning platform, so keep resource use reasonable.

- Load only the selected STT provider.
- Load only the selected TTS provider.
- Reuse loaded model instances.
- Do not initialize all models simultaneously.
- Avoid unnecessary model reloads between sentences.
- Provide a controlled unload mechanism if needed.
- Do not retain temporary audio indefinitely.
- Avoid downloading multiple model copies.
- Report approximate disk usage of downloaded models.
- Keep CPU inference available.
- Do not require a GPU.

Do not add complex caching or background job infrastructure unless it is genuinely necessary.

---

# 19. Documentation

Document the following:

1. How to install dependencies.
2. How to download the models.
3. How to start the backend and frontend.
4. How to select faster-whisper.
5. How to select whisper.cpp.
6. How to select Kokoro.
7. How to select Piper.
8. How to change model sizes.
9. How to change TTS voices.
10. How to verify that each provider is working.
11. Where models are stored.
12. How to resolve common microphone, audio, and model-loading issues.

Provide exact commands appropriate to the existing project and openSUSE environment.

Include a short provider comparison guide in the project documentation.

---

# 20. Final Implementation Priorities

Follow this order:

### Phase 1 — Repository inspection and planning
- Inspect the repository.
- Read `.agents/`.
- Verify the two existing modules.
- Update task documentation.

### Phase 2 — Speech architecture
- Create STT and TTS interfaces.
- Create provider managers.
- Add `config/speech.yaml`.
- Integrate with the existing configuration loader.

### Phase 3 — Install and configure speech providers
- Install faster-whisper.
- Install Kokoro.
- Install Piper.
- Clone and build whisper.cpp.
- Download the compatible Distil-Whisper GGML model.
- Download required TTS weights and voice files.
- Verify installation and model availability.

### Phase 4 — English tutor content and Listen-and-Repeat
- Register the module.
- Add YAML lessons.
- Implement recording.
- Implement transcription.
- Implement sentence comparison.
- Implement feedback.
- Implement TTS playback.

### Phase 5 — Provider testing
- Test faster-whisper.
- Test whisper.cpp with Distil-Whisper.
- Test Kokoro.
- Test Piper.
- Document actual results.

### Phase 6 — Guided Conversation and Assessment
- Integrate existing Ollama services.
- Implement a basic guided scenario.
- Implement an initial assessment flow.
- Preserve backend-controlled progression.

### Phase 7 — Frontend integration and verification
- Integrate all three modules.
- Verify existing functionality.
- Manually verify speech workflows.
- Update documentation and Git commits.

If the full scope is too large for one implementation pass, complete the phases in order and maintain continuity documentation. Do not silently omit requirements.

---

# 21. Final Deliverable

At completion, provide:

1. Summary of the architecture implemented.
2. Final repository structure.
3. Files created and modified.
4. Python packages installed.
5. System packages installed.
6. Git repositories cloned.
7. Model files downloaded and their locations.
8. Exact commands to start the application.
9. Exact instructions to switch STT providers.
10. Exact instructions to switch TTS providers.
11. Results of manual verification.
12. Any known limitations or incomplete work.

**Most important architectural requirement:** The English tutor must not depend directly on faster-whisper, whisper.cpp, Kokoro, or Piper. It must depend on the common speech managers. After an adapter has been implemented, changing the selected provider, model, or voice should require configuration changes rather than modifications to lesson logic.

Proceed by inspecting the existing repository. Preserve all working functionality and continue development incrementally.