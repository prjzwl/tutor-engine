"""Ollama communication (native /api/chat, non-streaming)."""
from __future__ import annotations

import logging
import re

import httpx

from app.config_loader import Settings

log = logging.getLogger("llm")

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class LLMError(Exception):
    """Base class. `public_message` is safe to show users; `args[0]` is for logs."""

    status_code = 502
    public_message = "The AI service returned an error. Please try again."


class LLMUnavailable(LLMError):
    status_code = 503
    public_message = "The AI service is currently unavailable. Please contact the administrator."


class LLMTimeout(LLMError):
    status_code = 504
    public_message = "The AI service took too long to respond. Please try again."


class LLMBadResponse(LLMError):
    status_code = 502
    public_message = "The AI service returned an unusable response. Please try again."


class OllamaClient:
    def __init__(self, settings: Settings) -> None:
        self._model = settings.model
        self._timeout = settings.llm.request_timeout
        self._retries = settings.llm.retry_attempts
        self._base = self._model.base_url.rstrip("/")

    async def list_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{self._base}/api/tags")
            resp.raise_for_status()
            return [m.get("name", "") for m in resp.json().get("models", [])]

    async def status(self) -> tuple[bool, bool, str]:
        """(server_reachable, model_available, developer-facing detail)."""
        try:
            names = await self.list_models()
        except (httpx.HTTPError, ValueError) as exc:
            return False, False, (
                f"Cannot reach Ollama at {self._base} ({exc.__class__.__name__}). "
                "Start it with `ollama serve`."
            )
        wanted = self._model.name
        candidates = {wanted, wanted if ":" in wanted else f"{wanted}:latest"}
        if candidates & set(names):
            return True, True, "ok"
        return True, False, (
            f"Model '{wanted}' is not installed in Ollama. Run `ollama pull {wanted}` "
            f"or change llm.models in config/config.yaml (installed: {', '.join(names) or 'none'})."
        )

    async def chat(self, messages: list[dict[str, str]], json_mode: bool = False) -> str:
        payload: dict = {
            "model": self._model.name,
            "messages": messages,
            "stream": False,
            "options": {
                "num_ctx": self._model.context_length,
                "temperature": self._model.temperature,
                "num_predict": self._model.num_predict,
            },
        }
        if json_mode:
            payload["format"] = "json"

        last_exc: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(f"{self._base}/api/chat", json=payload)
                if resp.status_code == 404:
                    raise LLMUnavailable(f"Model '{self._model.name}' not found in Ollama: {resp.text[:200]}")
                if resp.status_code >= 400:
                    raise LLMBadResponse(f"Ollama HTTP {resp.status_code}: {resp.text[:200]}")
                try:
                    content = resp.json()["message"]["content"]
                except (ValueError, KeyError, TypeError) as exc:
                    raise LLMBadResponse(f"Malformed Ollama payload: {exc}") from exc
                if not isinstance(content, str):
                    raise LLMBadResponse("Ollama content is not a string")
                content = _THINK_RE.sub("", content).strip()
                if not content:
                    raise LLMBadResponse("Ollama returned an empty message")
                return content
            except httpx.TimeoutException as exc:
                last_exc = LLMTimeout(f"Ollama request timed out after {self._timeout}s")
                last_exc.__cause__ = exc
            except httpx.HTTPError as exc:
                last_exc = LLMUnavailable(f"Ollama connection failed: {exc.__class__.__name__}")
                last_exc.__cause__ = exc
            log.warning("LLM request failed (attempt %d/%d): %s", attempt + 1, self._retries + 1, last_exc)
        assert last_exc is not None
        raise last_exc
