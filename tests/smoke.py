"""Smoke test — runs the pipeline end-to-end without Telegram.

Use this to verify your API keys, DB, and prompt work before launching the bot.

    python -m tests.smoke
"""
from __future__ import annotations

import asyncio
from textwrap import shorten

from src.bot.formatters import to_telegram_html
from src.core.pipeline import Pipeline
from src.llm.client import LLMClient
from src.storage.db import init_db
from src.utils.config import get_settings
from src.utils.logging import configure_logging, get_logger


SMOKE_CASES: list[tuple[str, str]] = [
    ("hint", "Найди производную f(x) = x^3 - 4x + 2 sin(x). Я не понимаю, как начать."),
    ("solve", "Какая сложность у этого кода?\n```python\nfor i in range(n):\n    for j in range(i, n):\n        print(i, j)\n```"),
    ("explain", "Что такое big-O нотация и зачем она нужна?"),
    ("auto", "Помоги перевести и оценить: 'Despite the rain, the meeting went on as planned.'"),
    ("check", "Я решил x^2 - 5x + 6 = 0 как x = 2 и x = 4. Правильно?"),
]


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    log = get_logger("smoke")

    await init_db()
    pipeline = Pipeline(LLMClient())

    for i, (mode, prompt) in enumerate(SMOKE_CASES, 1):
        print(f"\n{'=' * 70}")
        print(f"CASE {i} | mode={mode}")
        print(f"USER: {shorten(prompt, 200)}")
        print("-" * 70)
        try:
            result = await pipeline.run(
                user_message=prompt,
                mode=mode,  # type: ignore[arg-type]
                user_level="advanced",
                history=[],
            )
            print(f"INTENT: {result.intent} | SUBJECT: {result.subject} | MODE: {result.mode}")
            print(f"NEEDS_CLARIFY: {result.needs_clarification}")
            print()
            print(result.text)
            print()
            chunks = to_telegram_html(result.text)
            print(f"[telegram render: {len(chunks)} message(s), {sum(len(c) for c in chunks)} chars]")
        except Exception as exc:  # noqa: BLE001
            log.exception("smoke.case_failed", case=i, err=str(exc))


if __name__ == "__main__":
    asyncio.run(main())
