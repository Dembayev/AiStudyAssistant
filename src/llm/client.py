"""Thin wrapper around the Anthropic SDK with retry and structured output helpers.

Why a wrapper?
- Centralizes model selection (Sonnet for reasoning, Haiku for fast/cheap calls).
- Adds retry with exponential backoff for transient errors.
- Hides SDK details from the rest of the codebase — easier to swap providers later.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterable

from anthropic import AsyncAnthropic, APIError, APIStatusError
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.utils.config import get_settings
from src.utils.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class LLMMessage:
    """Provider-agnostic message representation."""

    role: str  # "user" | "assistant"
    content: str


class LLMClient:
    """Async Anthropic client with retry + model presets."""

    def __init__(self) -> None:
        settings = get_settings()
        self._client = AsyncAnthropic(api_key=settings.anthropic_api_key)
        self._sonnet = settings.sonnet_model
        self._haiku = settings.haiku_model
        self._sonnet_max_tokens = settings.sonnet_max_tokens
        self._haiku_max_tokens = settings.haiku_max_tokens

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    async def reason(
        self,
        *,
        system: str,
        messages: Iterable[LLMMessage],
        max_tokens: int | None = None,
        temperature: float = 0.3,
    ) -> str:
        """Sonnet call — for solving / explaining / structured output."""
        return await self._call(
            model=self._sonnet,
            system=system,
            messages=list(messages),
            max_tokens=max_tokens or self._sonnet_max_tokens,
            temperature=temperature,
        )

    async def quick(
        self,
        *,
        system: str,
        messages: Iterable[LLMMessage],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> str:
        """Haiku call — for intent classification / fast checks."""
        return await self._call(
            model=self._haiku,
            system=system,
            messages=list(messages),
            max_tokens=max_tokens or self._haiku_max_tokens,
            temperature=temperature,
        )

    async def quick_json(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Haiku call expecting JSON. Returns parsed dict; raises on bad JSON."""
        raw = await self.quick(
            system=system,
            messages=[LLMMessage(role="user", content=user)],
            max_tokens=max_tokens,
            temperature=0.0,
        )
        return _extract_json(raw)

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #

    async def _call(
        self,
        *,
        model: str,
        system: str,
        messages: list[LLMMessage],
        max_tokens: int,
        temperature: float,
    ) -> str:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=10),
            retry=retry_if_exception_type((APIError, APIStatusError)),
            reraise=True,
        ):
            with attempt:
                resp = await self._client.messages.create(
                    model=model,
                    system=system,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    messages=[
                        {"role": m.role, "content": m.content} for m in messages
                    ],
                )
                # Concatenate text blocks (Anthropic returns list of content blocks)
                text_parts = [
                    block.text
                    for block in resp.content
                    if getattr(block, "type", None) == "text"
                ]
                return "".join(text_parts).strip()

        # tenacity reraise=True guarantees we never get here, but mypy needs it
        raise RuntimeError("unreachable")


def _extract_json(raw: str) -> dict[str, Any]:
    """Tolerant JSON extraction — strips code fences if model wrapped output."""
    text = raw.strip()
    if text.startswith("```"):
        # remove first line (```json or ```) and last fence
        lines = text.splitlines()
        if len(lines) >= 2:
            text = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        log.warning("llm.json_parse_failed", raw=raw[:500], err=str(exc))
        # last-ditch: find first {...} block
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise
