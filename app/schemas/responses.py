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
    messages: list[MessageOut]
    evaluation: EvaluationOut | None = None


class ChatOut(BaseModel):
    reply: str
    solved: bool
    evaluation: EvaluationOut | None = None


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
