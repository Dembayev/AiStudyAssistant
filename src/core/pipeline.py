"""Pipeline orchestrator: classify → solve+explain.

Phase 1 keeps this simple (single Sonnet call). Phase 2 will split solver
and verifier into separate cold-start calls.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src.core.intent import IntentResult, classify_intent
from src.core.prompts import TUTOR_SYSTEM_PROMPT, build_user_turn_prompt
from src.llm.client import LLMClient, LLMMessage
from src.storage.models import Interaction
from src.utils.logging import get_logger

log = get_logger(__name__)

Mode = Literal["auto", "hint", "solve", "explain", "check"]


@dataclass
class PipelineResult:
    """What the pipeline returns to the bot layer."""

    text: str
    intent: str
    subject: str | None
    mode: str
    needs_clarification: bool


class Pipeline:
    """High-level orchestrator. Pure function over LLM client + state."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def run(
        self,
        *,
        user_message: str,
        mode: Mode = "auto",
        user_level: str | None = None,
        history: list[Interaction] | None = None,
    ) -> PipelineResult:
        """Process one user message end-to-end."""

        # Step 1: classify (skipped if mode is forced via command)
        intent_result = await classify_intent(self._llm, user_message)

        # If the classifier asks for clarification AND we're in auto mode,
        # short-circuit: surface the question instead of trying to solve.
        if mode == "auto" and intent_result.needs_clarification and intent_result.clarification_question:
            return PipelineResult(
                text=intent_result.clarification_question,
                intent=intent_result.intent,
                subject=intent_result.subject,
                mode="clarify",
                needs_clarification=True,
            )

        # Step 2: assemble messages (history + current turn)
        messages = self._build_messages(
            history=history or [],
            user_message=user_message,
            mode=mode,
            intent=intent_result,
            user_level=user_level,
        )

        # Step 3: reasoning call (Sonnet)
        text = await self._llm.reason(
            system=TUTOR_SYSTEM_PROMPT,
            messages=messages,
            temperature=0.3,
        )

        return PipelineResult(
            text=text,
            intent=intent_result.intent,
            subject=intent_result.subject,
            mode=mode,
            needs_clarification=False,
        )

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    def _build_messages(
        self,
        *,
        history: list[Interaction],
        user_message: str,
        mode: Mode,
        intent: IntentResult,
        user_level: str | None,
    ) -> list[LLMMessage]:
        """Turn DB history into LLM messages, then append the current turn."""
        msgs: list[LLMMessage] = []
        for h in history:
            if h.role not in ("user", "assistant"):
                continue
            msgs.append(LLMMessage(role=h.role, content=h.content))

        # Final user turn carries the orchestration metadata.
        wrapped = build_user_turn_prompt(
            mode=mode,
            user_message=user_message,
            intent=intent.intent,
            subject=intent.subject,
            user_level=user_level,
        )
        msgs.append(LLMMessage(role="user", content=wrapped))
        return msgs
