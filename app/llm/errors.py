"""Typed LLM errors with sanitized public messages."""
from __future__ import annotations


class LLMError(Exception):
    """Base class. `public_message` is safe to show users; `args[0]` is for logs."""

    status_code = 502
    public_message = "The AI service returned an error. Please try again."

    def __init__(self, log_message: str, public_message: str | None = None) -> None:
        super().__init__(log_message)
        if public_message is not None:
            self.public_message = public_message


class LLMUnavailable(LLMError):
    status_code = 503
    public_message = "The selected AI provider is currently unavailable."


class LLMTimeout(LLMError):
    status_code = 504
    public_message = "The selected AI provider took too long to respond. Please try again."


class LLMBadResponse(LLMError):
    status_code = 502
    public_message = "The selected AI provider returned an unusable response. Please try again."
