"""Provider-independent LLM Manager (registry, status checks, strict no-fallback routing)."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from app.config_loader import AISettings
from app.llm.base import LLMProvider, ProviderStatus
from app.llm.errors import LLMUnavailable
from app.llm.gemini import GeminiProvider
from app.llm.ollama import OllamaProvider

PROVIDER_FACTORIES: dict[str, Callable[[Any], LLMProvider]] = {
    "ollama": OllamaProvider,
    "gemini": GeminiProvider,
}


class InvalidAIProviderError(ValueError):
    """Raised when a caller requests an unknown, disabled, or disallowed AI provider."""


class LLMManager:
    """Central runtime coordinator for all registered LLM providers."""

    def __init__(self, ai_settings: AISettings) -> None:
        self._settings = ai_settings
        self._providers: dict[str, LLMProvider] = {}
        for provider_id, factory in PROVIDER_FACTORIES.items():
            provider_cfg = getattr(ai_settings.providers, provider_id, None)
            if provider_cfg is not None:
                self._providers[provider_id] = factory(provider_cfg)

    @property
    def default_provider(self) -> str:
        return self._settings.default_provider

    @property
    def allow_provider_selection(self) -> bool:
        return self._settings.session.allow_provider_selection

    @property
    def pin_provider_on_session_start(self) -> bool:
        return self._settings.session.pin_provider_on_session_start

    def provider_ids(self) -> list[str]:
        return list(self._providers.keys())

    def get_provider(self, provider_id: str) -> LLMProvider:
        provider = self._providers.get(provider_id)
        if provider is None:
            raise InvalidAIProviderError(f"Unknown AI provider '{provider_id}'")
        return provider

    def provider_label(self, provider_id: str) -> str:
        provider = self._providers.get(provider_id)
        return provider.label if provider is not None else provider_id

    def model_name(self, provider_id: str) -> str:
        provider = self._providers.get(provider_id)
        return getattr(getattr(provider, "_cfg", None), "model", provider_id) if provider is not None else provider_id

    async def resolve_auto_provider(self, requested: str | None) -> str:
        """Resolve 'auto'/None to default if available, else first available enabled provider."""
        if requested is None or requested.strip().lower() == "auto":
            statuses = await self.status_all()
            by_id = {st.id: st for st in statuses}
            default_st = by_id.get(self.default_provider)
            if default_st and default_st.enabled and default_st.available:
                return default_st.id
            for st in statuses:
                if st.enabled and st.available:
                    return st.id
            raise LLMUnavailable(
                "No AI provider is currently available",
                "No configured AI provider (Ollama or Gemini) is currently reachable.",
            )
        return self.resolve_provider_id(requested)

    def resolve_provider_id(self, requested: str | None) -> str:
        """Validate requested provider at session creation; default if omitted."""
        if requested is None:
            chosen = self.default_provider
        else:
            chosen = requested.strip()
            if chosen not in self._providers:
                raise InvalidAIProviderError(f"Unknown AI provider '{chosen}'")
            if not self.allow_provider_selection and chosen != self.default_provider:
                raise InvalidAIProviderError("Runtime AI provider selection is disabled")
        provider = self._providers[chosen]
        if not provider.enabled:
            raise InvalidAIProviderError(f"AI provider '{chosen}' is disabled in configuration")
        return chosen

    def internal_strings(self, provider_id: str) -> list[str]:
        provider = self._providers.get(provider_id)
        return provider.internal_strings() if provider is not None else []

    async def status(self, provider_id: str | None = None) -> ProviderStatus:
        pid = provider_id or self.default_provider
        return await self.get_provider(pid).status()

    async def status_all(self) -> list[ProviderStatus]:
        statuses = await asyncio.gather(*(p.status() for p in self._providers.values()))
        return list(statuses)

    async def chat(
        self,
        provider_id: str,
        messages: list[dict[str, str]],
        json_mode: bool = False,
    ) -> str:
        """Execute chat strictly against `provider_id`. Never fall back silently."""
        provider = self._providers.get(provider_id)
        if provider is None or not provider.enabled:
            raise LLMUnavailable(
                f"Requested provider '{provider_id}' is unavailable or disabled",
                f"The session's AI provider ('{self.provider_label(provider_id)}') is not available.",
            )
        return await provider.chat(messages, json_mode=json_mode)
