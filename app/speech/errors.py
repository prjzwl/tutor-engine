"""Typed speech errors with sanitized public messages."""
from __future__ import annotations


class SpeechError(Exception):
    """Base speech error. `args[0]` is for server logs; `public_message` is safe for API responses."""

    status_code = 500
    public_message = "Speech processing failed. Please try again."

    def __init__(self, log_message: str, public_message: str | None = None) -> None:
        super().__init__(log_message)
        if public_message is not None:
            self.public_message = public_message


class SpeechUnavailable(SpeechError):
    status_code = 503
    public_message = "The configured speech provider is currently unavailable."


class AudioValidationError(SpeechError):
    status_code = 400
    public_message = "The uploaded audio file is empty, unsupported, or malformed."


class AudioTooLargeError(SpeechError):
    status_code = 413
    public_message = "The uploaded audio exceeds the allowed size or duration limit."
