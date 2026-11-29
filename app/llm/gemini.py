"""Google Gemini API provider adapter (Google AI Studio REST v1beta)."""
from __future__ import annotations

import logging
import os
from typing import Any

import httpx

from app.config_loader import GeminiProviderConfig
from app.llm.base import LLMProvider, ProviderStatus, strip_think
from app.llm.errors import LLMBadResponse, LLMTimeout, LLMUnavailable

log = logging.getLogger("llm.gemini")

_PLACEHOLDER_PREFIXES = ("your_", "replace_", "paste_", "enter_", "change_me")
_PLACEHOLDER_EXACT = {"placeholder", "changeme", "none", "null", "empty"}


def _is_placeholder_key(key: str) -> bool:
    cleaned = (key or "").strip()
    if not cleaned:
        return True
    lower = cleaned.lower()
    if lower in _PLACEHOLDER_EXACT or lower.startswith(_PLACEHOLDER_PREFIXES):
        return True
    if cleaned.startswith("<") and cleaned.endswith(">"):
        return True
    return False


class GeminiProvider(LLMProvider):
    id = "gemini"
    kind = "cloud"

    def __init__(self, cfg: GeminiProviderConfig) -> None:
        self._cfg = cfg
        self.label = cfg.label
        self.enabled = cfg.enabled
        self._base = cfg.api_base_url.rstrip("/")

    def _api_key(self) -> str:
        return os.environ.get(self._cfg.api_key_env, "").strip()

    def _has_valid_key_format(self) -> bool:
        return not _is_placeholder_key(self._api_key())

    def internal_strings(self) -> list[str]:
        vals = [self._base]
        key = self._api_key()
        if not _is_placeholder_key(key):
            vals.append(key)
        return vals

    @staticmethod
    def _convert_messages(messages: list[dict[str, str]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        """Convert OpenAI-style messages into Gemini system_instruction + alternating contents."""
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []

        for msg in messages:
            role = (msg.get("role") or "").strip().lower()
            text = str(msg.get("content") or "").strip()
            if not text:
                continue
            if role == "system":
                system_parts.append(text)
                continue

            gemini_role = "model" if role == "assistant" else "user"
            if contents and contents[-1]["role"] == gemini_role:
                contents[-1]["parts"].append({"text": text})
            else:
                contents.append({"role": gemini_role, "parts": [{"text": text}]})

        if contents and contents[0]["role"] != "user":
            contents.insert(0, {"role": "user", "parts": [{"text": "(Conversation started)"}]})
        if not contents:
            contents = [{"role": "user", "parts": [{"text": "Hello"}]}]

        system_instruction = {"parts": [{"text": "\n\n".join(system_parts)}]} if system_parts else None
        return system_instruction, contents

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
                detail="Gemini provider is disabled in config/ai.yaml.",
            )

        if not self._has_valid_key_format():
            return ProviderStatus(
                id=self.id,
                label=self.label,
                kind=self.kind,
                enabled=True,
                configured=False,
                available=False,
                message=f"API key not configured (set {self._cfg.api_key_env} in .env and restart).",
                detail=f"{self._cfg.api_key_env} is unset or still a placeholder.",
            )

        key = self._api_key()
        url = f"{self._base}/models/{self._cfg.model}"
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(url, headers={"x-goog-api-key": key})
        except httpx.HTTPError as exc:
            return ProviderStatus(
                id=self.id,
                label=self.label,
                kind=self.kind,
                enabled=True,
                configured=True,
                available=False,
                message="Cannot reach Google Gemini API.",
                detail=f"Gemini status check failed ({exc.__class__.__name__}).",
            )

        if resp.status_code == 200:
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
        if resp.status_code in (400, 401, 403):
            return ProviderStatus(
                id=self.id,
                label=self.label,
                kind=self.kind,
                enabled=True,
                configured=True,
                available=False,
                message=f"Gemini API key was rejected. Check {self._cfg.api_key_env} in .env.",
                detail=f"Gemini model check HTTP {resp.status_code}.",
            )
        if resp.status_code == 404:
            return ProviderStatus(
                id=self.id,
                label=self.label,
                kind=self.kind,
                enabled=True,
                configured=True,
                available=False,
                message="Configured Gemini model was not found.",
                detail=f"Gemini model '{self._cfg.model}' returned HTTP 404.",
            )
        if resp.status_code == 429:
            return ProviderStatus(
                id=self.id,
                label=self.label,
                kind=self.kind,
                enabled=True,
                configured=True,
                available=False,
                message="Gemini API rate limit reached; please try again shortly.",
                detail="Gemini status check returned HTTP 429.",
            )
        return ProviderStatus(
            id=self.id,
            label=self.label,
            kind=self.kind,
            enabled=True,
            configured=True,
            available=False,
            message="Google Gemini API returned an error.",
            detail=f"Gemini status check HTTP {resp.status_code}.",
        )

    async def chat(self, messages: list[dict[str, str]], json_mode: bool = False) -> str:
        if not self._cfg.enabled:
            raise LLMUnavailable(
                "Gemini provider is disabled",
                f"{self.label} is disabled in configuration.",
            )
        if not self._has_valid_key_format():
            raise LLMUnavailable(
                f"{self._cfg.api_key_env} is missing or placeholder",
                f"{self.label} is not configured. Add {self._cfg.api_key_env} in .env and restart the server.",
            )

        key = self._api_key()
        url = f"{self._base}/models/{self._cfg.model}:generateContent"
        system_instruction, contents = self._convert_messages(messages)
        gen_cfg: dict[str, Any] = {
            "temperature": self._cfg.temperature,
            "maxOutputTokens": self._cfg.max_output_tokens,
        }
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if system_instruction is not None:
            payload["system_instruction"] = system_instruction

        last_exc: Exception | None = None
        for attempt in range(self._cfg.retry_attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=self._cfg.request_timeout) as client:
                    resp = await client.post(
                        url,
                        headers={
                            "x-goog-api-key": key,
                            "Content-Type": "application/json",
                        },
                        json=payload,
                    )
                if resp.status_code in (401, 403):
                    raise LLMUnavailable(
                        f"Gemini auth failed (HTTP {resp.status_code})",
                        f"{self.label} rejected the API key. Check {self._cfg.api_key_env} in .env.",
                    )
                if resp.status_code == 404:
                    raise LLMUnavailable(
                        f"Gemini model '{self._cfg.model}' not found (HTTP 404)",
                        f"{self.label}: configured model was not found.",
                    )
                if resp.status_code == 429:
                    last_exc = LLMUnavailable(
                        "Gemini rate limit reached (HTTP 429)",
                        f"{self.label} rate limit reached. Please wait a moment and try again.",
                    )
                    log.warning("Gemini rate limit (attempt %d/%d)", attempt + 1, self._cfg.retry_attempts + 1)
                    continue
                if resp.status_code >= 500:
                    last_exc = LLMUnavailable(
                        f"Gemini upstream error HTTP {resp.status_code}",
                        f"{self.label} is temporarily unavailable. Please try again.",
                    )
                    log.warning("Gemini HTTP %d (attempt %d/%d)", resp.status_code, attempt + 1, self._cfg.retry_attempts + 1)
                    continue
                if resp.status_code >= 400:
                    raise LLMBadResponse(
                        f"Gemini rejected request HTTP {resp.status_code}: {resp.text[:200]}",
                        f"{self.label} rejected the request. Check configuration and try again.",
                    )

                return self._parse_response_payload(resp)
            except httpx.TimeoutException as exc:
                last_exc = LLMTimeout(
                    f"Gemini request timed out after {self._cfg.request_timeout}s",
                    f"{self.label} took too long to respond. Please try again.",
                )
                last_exc.__cause__ = exc
            except httpx.HTTPError as exc:
                last_exc = LLMUnavailable(
                    f"Gemini connection failed: {exc.__class__.__name__}",
                    f"Cannot reach {self.label}. Check internet connectivity and try again.",
                )
                last_exc.__cause__ = exc
            log.warning("Gemini request failed (attempt %d/%d): %s", attempt + 1, self._cfg.retry_attempts + 1, last_exc)

        assert last_exc is not None
        raise last_exc

    @staticmethod
    def _parse_response_payload(resp: httpx.Response) -> str:
        try:
            body = resp.json()
        except ValueError as exc:
            raise LLMBadResponse(f"Malformed Gemini JSON payload: {exc}") from exc

        candidates = body.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            block_reason = (body.get("promptFeedback") or {}).get("blockReason")
            raise LLMBadResponse(
                f"Gemini returned no candidates (blockReason={block_reason})",
                "The AI service did not return a response. Please rephrase and try again.",
            )

        first = candidates[0] or {}
        parts = (first.get("content") or {}).get("parts") or []
        texts = [
            str(p.get("text", ""))
            for p in parts
            if isinstance(p, dict) and not p.get("thought") and isinstance(p.get("text"), str)
        ]
        combined = strip_think("".join(texts))
        if not combined:
            finish = first.get("finishReason")
            raise LLMBadResponse(
                f"Gemini returned empty text parts (finishReason={finish})",
                "The AI service returned an empty response. Please try again.",
            )
        return combined
