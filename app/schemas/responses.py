"""Response schemas (public API surface; no prompts, policies or model settings)."""
from __future__ import annotations

from typing import Any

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
