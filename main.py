"""Entry point: starts the Telegram bot."""
from __future__ import annotations

import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from src.bot.handlers import router
from src.storage.db import init_db
from src.utils.config import get_settings
from src.utils.logging import configure_logging, get_logger


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    log = get_logger("main")

    await init_db()
    log.info("startup.db_ready")

    bot = Bot(
        token=settings.telegram_bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)

    log.info("startup.polling")
    try:
        # Drop pending updates so we don't reply to a backlog from earlier runs.
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        log.info("shutdown.complete")


if __name__ == "__main__":
    asyncio.run(main())
