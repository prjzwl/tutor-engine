"""Abstract TTS provider interface and normalized synthesis result."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class TTSResult:
    mode: Literal["audio", "browser"]
    provider: str
    voice: str | None = None
    audio_path: Path | None = None
    audio_url: str | None = None
    text: str | None = None
    language: str | None = None
    rate: float | None = None
    cached: bool = False
    processing_time_ms: int = 0


class TTSProvider(ABC):
    """Common interface implemented by every TTS backend adapter."""

    name: str
    voice_label: str
    mode: Literal["audio", "browser"] = "audio"

    @property
    @abstractmethod
    def is_loaded(self) -> bool:
        """Whether the provider is initialized and ready for synthesis."""

    @abstractmethod
    def check_availability(self) -> tuple[bool, bool, str | None]:
        """Return (dependency_available, model_available, safe_error_message)."""

    @abstractmethod
    def load(self) -> None:
        """Load the model/voice into memory."""

    @abstractmethod
    def synthesize(
        self,
        text: str,
        output_path: Path | None,
        speed: float | None = None,
    ) -> TTSResult:
        """Synthesize `text` into `output_path` (for audio mode) or return browser descriptor."""

    @abstractmethod
    def unload(self) -> None:
        """Release loaded resources."""
