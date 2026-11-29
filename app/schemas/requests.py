"""Request schemas. Unknown fields are rejected so clients cannot smuggle in
prompts, policies or model settings."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

_ID = r"^[A-Za-z0-9_\-]{1,64}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateSessionRequest(_Strict):
    module_id: str = Field(pattern=_ID)
    item_id: str | None = Field(None, pattern=_ID)
    solved: StrictBool = False
    ai_provider: str | None = Field(None, pattern=_ID)


class ChatRequest(_Strict):
    message: str = Field(min_length=1, max_length=20000)
    solved: StrictBool | None = None

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("message must not be blank")
        return v


class StateUpdateRequest(_Strict):
    solved: StrictBool | None = None
    item_id: str | None = Field(None, pattern=_ID)

    @model_validator(mode="after")
    def _something(self) -> "StateUpdateRequest":
        if self.solved is None and self.item_id is None:
            raise ValueError("provide 'solved' and/or 'item_id'")
        return self


class SynthesizeRequest(_Strict):
    text: str = Field(min_length=1, max_length=1000)
    speed: float | None = Field(None, ge=0.5, le=2.0)

    @field_validator("text")
    @classmethod
    def _not_blank_text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("text must not be blank")
        return v


class CreateSpeakingSessionRequest(_Strict):
    lesson_id: str = Field(pattern=_ID)
    ai_provider: str | None = Field(None, pattern=_ID)


class SpeakingStateUpdateRequest(_Strict):
    sentence_index: int | None = Field(None, ge=0)
    action: Literal["next", "prev", "reset"] | None = None

    @model_validator(mode="after")
    def _has_action_or_index(self) -> "SpeakingStateUpdateRequest":
        if self.sentence_index is None and self.action is None:
            raise ValueError("provide 'sentence_index' or 'action'")
        return self
