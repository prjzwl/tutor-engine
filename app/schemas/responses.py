"""Response schemas (public API surface; no prompts, policies or model settings)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class HealthOut(BaseModel):
    status: str  # "ok" | "degraded"
    ai_available: bool
    message: str


class ModuleOut(BaseModel):
    id: str
    name: str
    description: str
    kind: str  # "tutor" | "interview"
    has_solved_flag: bool
    allow_item_switching: bool


class ItemsOut(BaseModel):
    module_id: str
    items: list[dict[str, Any]]


class EvaluationOut(BaseModel):
    score: int
    accepted: bool
    threshold: int
    reasoning_summary: str
    correct_concepts: list[str]
    missing_concepts: list[str]
    incorrect_concepts: list[str]
    feedback: str
    suggested_improvement: str
    attempt: int
    can_retry: bool


class MessageOut(BaseModel):
    role: str
    content: str


class SessionOut(BaseModel):
    session_id: str
    module_id: str
    item_id: str | None
    solved: bool
    attempts: int
    ai_provider: str
    ai_provider_label: str
    messages: list[MessageOut]
    evaluation: EvaluationOut | None = None


class ChatOut(BaseModel):
    reply: str
    solved: bool
    ai_provider: str
    ai_provider_label: str
    evaluation: EvaluationOut | None = None


class AIProviderStatusOut(BaseModel):
    id: str
    label: str
    kind: Literal["local", "cloud"]
    enabled: bool
    configured: bool
    available: bool
    default: bool
    message: str


class AIProvidersOut(BaseModel):
    default_provider: str
    allow_provider_selection: bool
    pin_provider_on_session_start: bool
    providers: list[AIProviderStatusOut]


class AIHealthOut(BaseModel):
    status: str  # "ok" | "degraded"
    any_available: bool
    default_provider: str
    providers: list[AIProviderStatusOut]


class AIChatOut(BaseModel):
    reply: str
    ai_provider: str
    ai_provider_label: str
    model: str


class SpeechProviderHealthOut(BaseModel):
    provider: str
    model_or_voice: str
    dependency_available: bool
    model_available: bool
    loaded: bool
    error: str | None = None


class SpeechHealthOut(BaseModel):
    stt: SpeechProviderHealthOut
    tts: SpeechProviderHealthOut
    ffmpeg_available: bool
    espeak_ng_available: bool


class SpeechProvidersOut(BaseModel):
    active_stt: str
    active_stt_model: str
    available_stt: list[str]
    active_tts: str
    active_tts_voice: str
    available_tts: list[str]
    storage: dict[str, Any]


class TranscribeOut(BaseModel):
    text: str
    language: str | None = None
    duration: float | None = None
    provider: str
    model: str
    processing_time_ms: int


class SynthesizeOut(BaseModel):
    mode: Literal["audio", "browser"]
    provider: str
    voice: str | None = None
    audio_url: str | None = None
    text: str | None = None
    language: str | None = None
    rate: float | None = None
    cached: bool = False
    processing_time_ms: int = 0


class SpeakingLessonsOut(BaseModel):
    module_id: str
    lessons: list[dict[str, Any]]


class WordDiffOut(BaseModel):
    op: str
    word: str | None = None
    expected: str | None = None
    actual: str | None = None


class RepeatFeedbackOut(BaseModel):
    status: str
    status_label: str
    similarity_percent: int
    expected_sentence: str
    recognized_transcript: str
    normalized_expected: str
    normalized_actual: str
    missing_words: list[str]
    extra_words: list[str]
    substituted_words: list[dict[str, str]]
    word_diff: list[WordDiffOut]
    feedback: str
    disclaimer: str
    stt_provider: str
    stt_model: str
    processing_time_ms: int
    audio_duration: float | None = None


class SpeakingSessionOut(BaseModel):
    session_id: str
    module_id: str
    lesson_id: str
    mode: str
    ai_provider: str
    ai_provider_label: str
    lesson: dict[str, Any]
    sentence_index: int = 0
    total_sentences: int = 0
    completed_sentences: list[str] = []
    completed: bool = False
    turn_count: int = 0
    messages: list[MessageOut] = []
    last_repeat_feedback: RepeatFeedbackOut | None = None
    last_assessment: dict[str, Any] | None = None


class RepeatTurnOut(BaseModel):
    feedback: RepeatFeedbackOut
    session: SpeakingSessionOut


class SpeakingConversationTurnOut(BaseModel):
    user_transcript: str | None = None
    user_message: str
    reply: str
    correction: str = ""
    explanation: str = ""
    hint: str = ""
    turn_count: int
    ai_provider: str
    ai_provider_label: str
    stt: TranscribeOut | None = None
    tts: SynthesizeOut | None = None
    tts_error: str | None = None
    session: SpeakingSessionOut


class SpeakingAssessmentOut(BaseModel):
    score: int
    passed: bool
    threshold: int
    breakdown: dict[str, int]
    mistakes: list[str]
    corrected_sentences: list[str]
    better_alternatives: list[str]
    useful_vocabulary: list[str]
    practice_suggestions: list[str]
    summary: str
    disclaimer: str
    ai_provider: str
    ai_provider_label: str
    session: SpeakingSessionOut
