"""Abstract LLM provider interface and sanitized status descriptor."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def strip_think(text: str) -> str:
    return _THINK_RE.sub("", text).strip()


@dataclass(frozen=True)
class ProviderStatus:
    id: str
    label: str
    kind: Literal["local", "cloud"]
    enabled: bool
    configured: bool
    available: bool
    message: str
    detail: str  # developer-facing log detail; never returned to frontend


class LLMProvider(ABC):
    """Common interface implemented by every LLM backend adapter."""

    id: str
    label: str
    kind: Literal["local", "cloud"]
    enabled: bool

    @abstractmethod
    async def status(self) -> ProviderStatus:
        """Check whether the provider is configured and reachable."""

    @abstractmethod
    async def chat(self, messages: list[dict[str, str]], json_mode: bool = False) -> str:
        """Send a chat completion request using standard OpenAI-style messages."""

    def internal_strings(self) -> list[str]:
        """Sensitive internal URLs/keys that must never be echoed in replies."""
        return []
