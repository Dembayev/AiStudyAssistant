"""Intent classification — fast Haiku call that routes the request."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.core.prompts import INTENT_CLASSIFIER_PROMPT
from src.llm.client import LLMClient
from src.utils.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class IntentResult:
    intent: str
    subject: str | None
    language: str
    complexity: str
    needs_clarification: bool
    clarification_question: str | None
    confidence: float

    @classmethod
    def from_raw(cls, data: dict[str, Any]) -> "IntentResult":
        return cls(
            intent=str(data.get("intent", "unclear")),
            subject=data.get("subject"),
            language=str(data.get("language", "ru")),
            complexity=str(data.get("complexity", "standard")),
            needs_clarification=bool(data.get("needs_clarification", False)),
            clarification_question=data.get("clarification_question"),
            confidence=float(data.get("confidence", 0.5)),
        )


async def classify_intent(llm: LLMClient, user_message: str) -> IntentResult:
    """Run the intent classifier. Always returns a result (never raises)."""
    try:
        data = await llm.quick_json(
            system=INTENT_CLASSIFIER_PROMPT,
            user=user_message,
            max_tokens=256,
        )
        result = IntentResult.from_raw(data)
        log.info(
            "intent.classified",
            intent=result.intent,
            subject=result.subject,
            language=result.language,
            confidence=result.confidence,
        )
        return result
    except Exception as exc:  # noqa: BLE001 — we DO want to swallow here
        log.warning("intent.classification_failed", err=str(exc))
        # Safe fallback: treat as a generic problem, no clarification needed.
        return IntentResult(
            intent="unclear",
            subject=None,
            language="ru",
            complexity="standard",
            needs_clarification=False,
            clarification_question=None,
            confidence=0.0,
        )
