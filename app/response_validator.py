"""Validation of LLM output and application state (backend-side enforcement)."""
from __future__ import annotations

import json
import re

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.prompt_builder import SECTION_MARKERS
from app.skill_loader import Module

_FENCE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)


class InvalidModelOutput(Exception):
    """LLM output failed validation."""


class Breakdown(BaseModel):
    model_config = ConfigDict(extra="ignore")
    correctness: float = Field(ge=0, le=100)
    completeness: float = Field(ge=0, le=100)
    clarity: float = Field(ge=0, le=100)


class RawEvaluation(BaseModel):
    """Schema the LLM must return for interview answers."""

    model_config = ConfigDict(extra="ignore")
    score: float = Field(ge=0, le=100)
    breakdown: Breakdown | None = None
    reasoning_summary: str = ""
    correct_concepts: list[str] = []
    missing_concepts: list[str] = []
    incorrect_concepts: list[str] = []
    feedback: str = Field(min_length=1)
    suggested_improvement: str = ""

    @field_validator("correct_concepts", "missing_concepts", "incorrect_concepts", mode="before")
    @classmethod
    def _none_to_list(cls, v):
        return [] if v is None else v


def _extract_json_dict(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise InvalidModelOutput("model output is not JSON") from None
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise InvalidModelOutput(f"model output is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise InvalidModelOutput("model JSON is not an object")
    return data


def parse_evaluation(raw: str) -> RawEvaluation:
    data = _extract_json_dict(raw)
    try:
        return RawEvaluation.model_validate(data)
    except ValidationError as exc:
        raise InvalidModelOutput(f"evaluation schema/score invalid: {exc.error_count()} error(s): {exc.errors()[0]['loc']}") from exc


def final_score(module: Module, ev: RawEvaluation) -> int:
    """Backend-computed score: configured weights over the LLM's component scores when
    provided, otherwise the LLM's overall score."""
    weights = module.config.evaluation.scoring  # type: ignore[union-attr]
    if ev.breakdown is not None:
        b = ev.breakdown
        value = (
            b.correctness * weights.correctness
            + b.completeness * weights.completeness
            + b.clarity * weights.clarity
        ) / 100
    else:
        value = ev.score
    return int(round(max(0.0, min(100.0, value))))


def is_accepted(score: int, threshold: int) -> bool:
    """Acceptance is decided by the application, never by the LLM."""
    return score >= threshold


def code_lines(reply: str) -> int:
    return sum(len([ln for ln in block.splitlines() if ln.strip()]) for block in _FENCE_RE.findall(reply))


def has_prompt_leak(reply: str, internal_strings: list[str]) -> bool:
    lowered = reply.lower()
    return any(marker.lower() in lowered for marker in SECTION_MARKERS) or any(
        s and s.lower() in lowered for s in internal_strings
    )


def check_tutor_reply(module: Module, solved: bool, reply: str, internal_strings: list[str]) -> list[str]:
    """Return a list of violations (empty when the reply is acceptable)."""
    problems: list[str] = []
    if has_prompt_leak(reply, internal_strings):
        problems.append("leak")
    limit = module.config.enforcement.max_code_lines_unsolved
    if limit is not None and module.config.session.use_solved_flag and not solved:
        if code_lines(reply) > limit:
            problems.append("code")
    return problems


class SpeakingTurnReply(BaseModel):
    model_config = ConfigDict(extra="ignore")
    reply: str = Field(min_length=1)
    correction: str = ""
    explanation: str = ""
    hint: str = ""

    @field_validator("correction", "explanation", "hint", mode="before")
    @classmethod
    def _none_to_str(cls, v):
        return "" if v is None else str(v).strip()


def parse_speaking_turn(raw: str, internal_strings: list[str] | None = None) -> SpeakingTurnReply:
    """Parse guided conversation JSON; fall back cleanly to plain text if valid non-JSON."""
    parsed: SpeakingTurnReply
    try:
        data = _extract_json_dict(raw)
        parsed = SpeakingTurnReply.model_validate(data)
    except (InvalidModelOutput, ValidationError):
        plain = raw.strip()
        if not plain:
            plain = "Could you please repeat that in a simple sentence?"
        parsed = SpeakingTurnReply(reply=plain)

    joined = " ".join([parsed.reply, parsed.correction, parsed.explanation, parsed.hint])
    if has_prompt_leak(joined, internal_strings or []):
        return SpeakingTurnReply(
            reply="Let's stay focused on our English conversation practice. What would you like to say next?"
        )
    return parsed


class SpeakingBreakdown(BaseModel):
    model_config = ConfigDict(extra="ignore")
    grammar: float = Field(ge=0, le=100)
    vocabulary: float = Field(ge=0, le=100)
    sentence_construction: float = Field(ge=0, le=100)
    relevance: float = Field(ge=0, le=100)
    communication_effectiveness: float = Field(ge=0, le=100)


class RawSpeakingAssessment(BaseModel):
    model_config = ConfigDict(extra="ignore")
    breakdown: SpeakingBreakdown
    mistakes: list[str] = []
    corrected_sentences: list[str] = []
    better_alternatives: list[str] = []
    useful_vocabulary: list[str] = []
    practice_suggestions: list[str] = []
    summary: str = Field(min_length=1)

    @field_validator(
        "mistakes",
        "corrected_sentences",
        "better_alternatives",
        "useful_vocabulary",
        "practice_suggestions",
        mode="before",
    )
    @classmethod
    def _none_to_str_list(cls, v):
        return [] if v is None else [str(x) for x in v if x]


def parse_speaking_assessment(raw: str) -> RawSpeakingAssessment:
    data = _extract_json_dict(raw)
    try:
        return RawSpeakingAssessment.model_validate(data)
    except ValidationError as exc:
        raise InvalidModelOutput(
            f"speaking assessment schema invalid: {exc.error_count()} error(s): {exc.errors()[0]['loc']}"
        ) from exc


def speaking_final_score(ev: RawSpeakingAssessment) -> int:
    b = ev.breakdown
    value = (
        b.grammar
        + b.vocabulary
        + b.sentence_construction
        + b.relevance
        + b.communication_effectiveness
    ) / 5.0
    return int(round(max(0.0, min(100.0, value))))
