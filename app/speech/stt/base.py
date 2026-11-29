"""Abstract STT provider interface and normalized transcription result."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class STTResult:
    text: str
    language: str | None
    duration: float | None
    provider: str
    model: str
    processing_time_ms: int


class STTProvider(ABC):
    """Common interface implemented by every STT backend adapter."""

    name: str
    model_label: str

    @property
    @abstractmethod
    def is_loaded(self) -> bool:
        """Whether the provider is initialized and ready for transcription."""

    @abstractmethod
    def check_availability(self) -> tuple[bool, bool, str | None]:
        """Return (dependency_available, model_available, safe_error_message)."""

    @abstractmethod
    def load(self) -> None:
        """Load the model/runtime into memory or verify external executable readiness."""

    @abstractmethod
    def transcribe(self, audio_path: Path) -> STTResult:
        """Transcribe a normalized WAV file and return a normalized STTResult."""

    @abstractmethod
    def unload(self) -> None:
        """Release loaded resources."""
