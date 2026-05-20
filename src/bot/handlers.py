"""Aiogram message and command handlers."""
from __future__ import annotations

from aiogram import Bot, Router, F
from aiogram.enums import ChatAction, ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from src.bot.formatters import join_lines, to_telegram_html
from src.core.pipeline import Mode, Pipeline
from src.llm.client import LLMClient
from src.storage.db import session_scope
from src.storage.repository import (
    add_interaction,
    clear_history,
    get_or_create_user,
    recent_history,
)
from src.utils.config import get_settings
from src.utils.logging import get_logger

log = get_logger(__name__)

router = Router(name="study_bot")


# Shared pipeline instance — Anthropic client is thread-safe / async-safe.
_pipeline = Pipeline(LLMClient())


# ---------------------------------------------------------------------- #
# Commands
# ---------------------------------------------------------------------- #


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    text = join_lines(
        "👋 Привет! Я твой AI-репетитор.",
        "",
        "Я помогаю <b>понять</b> учебный материал, а не просто выдаю ответы.",
        "Работаю с математикой, программированием, английским, теорией CS и др.",
        "",
        "<b>Команды:</b>",
        "• <code>/hint</code> — подсказка, без полного решения",
        "• <code>/solve</code> — полное пошаговое решение",
        "• <code>/explain</code> — объяснение темы с нуля",
        "• <code>/check</code> — проверить твоё решение",
        "• <code>/reset</code> — очистить контекст",
        "• <code>/help</code> — подробнее",
        "",
        "Или просто напиши задачу/вопрос — я сам пойму, что нужно.",
    )
    await message.answer(text, parse_mode=ParseMode.HTML)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = join_lines(
        "<b>Философия</b>",
        "Я работаю как репетитор 1-на-1, а не как «решатель домашки».",
        "По умолчанию я даю <i>подсказку</i> — чтобы ты решил сам.",
        "Если нужно полное решение — используй <code>/solve</code>.",
        "",
        "<b>Как лучше задавать вопросы</b>",
        "• Опиши задачу полностью (условие, что не получается).",
        "• Если есть твой код или твоё решение — приложи его, я разберу.",
        "• Скажи, если что-то непонятно после ответа — я объясню иначе.",
        "",
        "<b>Поддержка форматов (Phase 1)</b>",
        "• ✅ Текст (включая код и формулы в обычной нотации: ^, sqrt, /, ∫, Σ)",
        "• ⏳ Фото и PDF — скоро (Phase 3)",
        "",
        "<b>Команды</b>",
        "• <code>/hint</code> [текст] — подсказка",
        "• <code>/solve</code> [текст] — полное решение",
        "• <code>/explain</code> [тема] — объяснение с нуля",
        "• <code>/check</code> [решение] — проверка твоего ответа",
        "• <code>/reset</code> — очистить контекст беседы",
    )
    await message.answer(text, parse_mode=ParseMode.HTML)


@router.message(Command("reset"))
async def cmd_reset(message: Message) -> None:
    if not message.from_user:
        return
    async with session_scope() as session:
        user = await get_or_create_user(
            session,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
        )
        removed = await clear_history(session, user_id=user.id)
    await message.answer(
        f"🧹 Контекст очищен ({removed} сообщений удалено). Начнём заново.",
        parse_mode=ParseMode.HTML,
    )


# Mode commands: /hint /solve /explain /check
@router.message(Command("hint"))
async def cmd_hint(message: Message) -> None:
    await _handle_with_mode(message, mode="hint")


@router.message(Command("solve"))
async def cmd_solve(message: Message) -> None:
    await _handle_with_mode(message, mode="solve")


@router.message(Command("explain"))
async def cmd_explain(message: Message) -> None:
    await _handle_with_mode(message, mode="explain")


@router.message(Command("check"))
async def cmd_check(message: Message) -> None:
    await _handle_with_mode(message, mode="check")


# Catch-all for plain text — auto mode
@router.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: Message) -> None:
    await _handle_with_mode(message, mode="auto")


# Non-text fallback (Phase 1: photos / PDFs not yet supported)
@router.message()
async def handle_unsupported(message: Message) -> None:
    await message.answer(
        "⏳ Пока я понимаю только <b>текст</b>. Поддержка фото и PDF появится в "
        "следующей фазе разработки. Перепиши задачу текстом — и я решу.",
        parse_mode=ParseMode.HTML,
    )


# ---------------------------------------------------------------------- #
# Core handler
# ---------------------------------------------------------------------- #


async def _handle_with_mode(message: Message, *, mode: Mode) -> None:
    if not message.from_user:
        return

    # Extract the actual user content (strip command if present)
    user_text = _extract_text(message)
    if not user_text:
        await message.answer(
            f"Напиши, что разобрать. Например: <code>/{mode} реши уравнение x²-5x+6=0</code>"
            if mode != "auto"
            else "Напиши задачу или вопрос текстом.",
            parse_mode=ParseMode.HTML,
        )
        return

    bot: Bot = message.bot  # type: ignore[assignment]
    settings = get_settings()

    # Show typing indicator while we wait for the LLM
    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)

    try:
        async with session_scope() as session:
            user = await get_or_create_user(
                session,
                telegram_id=message.from_user.id,
                username=message.from_user.username,
                first_name=message.from_user.first_name,
                language=message.from_user.language_code or "ru",
            )
            history = await recent_history(
                session, user_id=user.id, limit=settings.max_context_messages
            )

            result = await _pipeline.run(
                user_message=user_text,
                mode=mode,
                user_level=user.level,
                history=history,
            )

            await add_interaction(
                session,
                user_id=user.id,
                role="user",
                content=user_text,
                intent=result.intent,
                subject=result.subject,
                mode=mode,
            )
            await add_interaction(
                session,
                user_id=user.id,
                role="assistant",
                content=result.text,
                intent=result.intent,
                subject=result.subject,
                mode=result.mode,
            )

    except Exception as exc:  # noqa: BLE001 — top-level handler
        log.exception("handler.failed", err=str(exc))
        await message.answer(
            "😕 Что-то пошло не так на моей стороне. Попробуй ещё раз через секунду — "
            "если повторится, напиши <code>/reset</code> и начни заново.",
            parse_mode=ParseMode.HTML,
        )
        return

    # Send response (split if needed for 4096-char limit)
    for chunk in to_telegram_html(result.text):
        await message.answer(chunk, parse_mode=ParseMode.HTML)


def _extract_text(message: Message) -> str:
    """Get user content stripped of the leading command, if any."""
    text = (message.text or message.caption or "").strip()
    if text.startswith("/"):
        # remove the command itself (and bot username if @-mentioned)
        parts = text.split(maxsplit=1)
        text = parts[1].strip() if len(parts) > 1 else ""
    return text
