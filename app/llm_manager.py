"""Compatibility facade re-exporting modular LLM manager, providers, and errors."""
from __future__ import annotations

from app.config_loader import OllamaProviderConfig, Settings
from app.llm.base import LLMProvider, ProviderStatus, strip_think
from app.llm.errors import LLMBadResponse, LLMError, LLMTimeout, LLMUnavailable
from app.llm.gemini import GeminiProvider
from app.llm.manager import InvalidAIProviderError, LLMManager
from app.llm.ollama import OllamaProvider


class OllamaClient(OllamaProvider):
    """Temporary backwards-compatible adapter until callers migrate to LLMManager."""

    def __init__(self, settings: Settings) -> None:
        m = settings.model
        super().__init__(
            OllamaProviderConfig(
                enabled=True,
                label="Local AI — Ollama",
                base_url=m.base_url,
                model=m.name,
                context_length=m.context_length,
                temperature=m.temperature,
                max_output_tokens=m.num_predict,
                request_timeout=settings.llm.request_timeout,
                retry_attempts=settings.llm.retry_attempts,
            )
        )

    async def status(self) -> tuple[bool, bool, str]:  # type: ignore[override]
        st = await super().status()
        reachable = st.detail == "ok" or "not installed" in st.detail
        return reachable, st.available, st.detail


__all__ = [
    "GeminiProvider",
    "InvalidAIProviderError",
    "LLMBadResponse",
    "LLMError",
    "LLMManager",
    "LLMProvider",
    "LLMTimeout",
    "LLMUnavailable",
    "OllamaClient",
    "OllamaProvider",
    "ProviderStatus",
    "strip_think",
]
