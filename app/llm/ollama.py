"""Ollama local LLM provider adapter (/api/chat, non-streaming)."""
from __future__ import annotations

import logging

import httpx

from app.config_loader import OllamaProviderConfig
from app.llm.base import LLMProvider, ProviderStatus, strip_think
from app.llm.errors import LLMBadResponse, LLMTimeout, LLMUnavailable

log = logging.getLogger("llm.ollama")


class OllamaProvider(LLMProvider):
    id = "ollama"
    kind = "local"

    def __init__(self, cfg: OllamaProviderConfig) -> None:
        self._cfg = cfg
        self.label = cfg.label
        self.enabled = cfg.enabled
        self._base = cfg.base_url.rstrip("/")

    def internal_strings(self) -> list[str]:
        return [self._base]

    async def list_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{self._base}/api/tags")
            resp.raise_for_status()
            return [m.get("name", "") for m in resp.json().get("models", [])]

    async def status(self) -> ProviderStatus:
        if not self._cfg.enabled:
            return ProviderStatus(
                id=self.id,
                label=self.label,
                kind=self.kind,
                enabled=False,
                configured=False,
                available=False,
                message="Disabled in configuration.",
                detail="Ollama provider is disabled in config/ai.yaml.",
            )
        try:
            names = await self.list_models()
        except (httpx.HTTPError, ValueError) as exc:
            return ProviderStatus(
                id=self.id,
                label=self.label,
                kind=self.kind,
                enabled=True,
                configured=True,
                available=False,
                message="Ollama server is not reachable. Start it with `ollama serve`.",
                detail=f"Cannot reach Ollama at {self._base} ({exc.__class__.__name__}). Start it with `ollama serve`.",
            )

        wanted = self._cfg.model
        candidates = {wanted, wanted if ":" in wanted else f"{wanted}:latest"}
        if candidates & set(names):
            return ProviderStatus(
                id=self.id,
                label=self.label,
                kind=self.kind,
                enabled=True,
                configured=True,
                available=True,
                message="Ready.",
                detail="ok",
            )
        return ProviderStatus(
            id=self.id,
            label=self.label,
            kind=self.kind,
            enabled=True,
            configured=True,
            available=False,
            message="Configured local model is not installed in Ollama.",
            detail=(
                f"Model '{wanted}' is not installed in Ollama. Run `ollama pull {wanted}` "
                f"or change providers.ollama.model in config/ai.yaml (installed: {', '.join(names) or 'none'})."
            ),
        )

    async def chat(self, messages: list[dict[str, str]], json_mode: bool = False) -> str:
        if not self._cfg.enabled:
            raise LLMUnavailable(
                "Ollama provider is disabled",
                f"{self.label} is disabled in configuration.",
            )

        payload: dict = {
            "model": self._cfg.model,
            "messages": messages,
            "stream": False,
            "options": {
                "num_ctx": self._cfg.context_length,
                "temperature": self._cfg.temperature,
                "num_predict": self._cfg.max_output_tokens,
            },
        }
        if json_mode:
            payload["format"] = "json"

        last_exc: Exception | None = None
        for attempt in range(self._cfg.retry_attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=self._cfg.request_timeout) as client:
                    resp = await client.post(f"{self._base}/api/chat", json=payload)
                if resp.status_code == 404:
                    raise LLMUnavailable(
                        f"Model '{self._cfg.model}' not found in Ollama: {resp.text[:200]}",
                        f"{self.label}: configured model is not available in Ollama.",
                    )
                if resp.status_code >= 400:
                    raise LLMBadResponse(
                        f"Ollama HTTP {resp.status_code}: {resp.text[:200]}",
                        f"{self.label} returned an error. Please try again.",
                    )
                try:
                    content = resp.json()["message"]["content"]
                except (ValueError, KeyError, TypeError) as exc:
                    raise LLMBadResponse(f"Malformed Ollama payload: {exc}") from exc
                if not isinstance(content, str):
                    raise LLMBadResponse("Ollama content is not a string")
                content = strip_think(content)
                if not content:
                    raise LLMBadResponse("Ollama returned an empty message")
                return content
            except httpx.TimeoutException as exc:
                last_exc = LLMTimeout(
                    f"Ollama request timed out after {self._cfg.request_timeout}s",
                    f"{self.label} took too long to respond. Please try again.",
                )
                last_exc.__cause__ = exc
            except httpx.HTTPError as exc:
                last_exc = LLMUnavailable(
                    f"Ollama connection failed: {exc.__class__.__name__}",
                    f"{self.label} is unavailable. Ensure Ollama is running.",
                )
                last_exc.__cause__ = exc
            log.warning("Ollama request failed (attempt %d/%d): %s", attempt + 1, self._cfg.retry_attempts + 1, last_exc)
        assert last_exc is not None
        raise last_exc
