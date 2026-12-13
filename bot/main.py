"""
Application entry point.

Responsible for starting the Telegram bot process.
Initializes the event loop and runs the bot polling.
"""

import asyncio
import sys
import time

from loguru import logger

from bot.db.db import Database
from bot.handlers.callbacks import configure_callbacks
from bot.handlers.commands import configure_commands
from bot.handlers.messages import configure_database
from bot.i18n.helpers import configure_i18n
from bot.setup import setup_bot
from bot.config.settings import settings
from bot.workers.download_worker import download_worker, retention_worker


async def main() -> None:
    started_at = time.perf_counter()
    logger.remove()
    logger.add(
        sys.stderr,
        level="DEBUG" if settings.app_debug else "INFO",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS Z} | {level:<8} | {name}:{function}:{line} | {message}",
        backtrace=settings.app_debug,
        diagnose=settings.app_debug,
    )
    logger.info(
        "[startup] Starting Yabook bot env={} debug={} db={} yabook_dir={} image={}",
        settings.app_env,
        settings.app_debug,
        settings.db_path,
        settings.yabook_dir,
        settings.yabook_image,
    )
    bot, dispatcher = setup_bot()
    database = Database(settings.db_path)
    logger.info("[startup] SQLite database initialized: {}", settings.db_path)
    configure_database(database)
    configure_i18n(database)
    configure_commands(database)
    configure_callbacks(database)

    try:
        bot_user = await bot.get_me()
        logger.info(
            "[telegram-startup] getMe OK bot=@{} id={} name={}",
            bot_user.username or "unknown",
            bot_user.id,
            bot_user.full_name,
        )
    except Exception as exc:
        logger.exception("[telegram-startup] getMe failed: {}", exc)

    download_task = asyncio.create_task(download_worker(bot, database))
    retention_task = asyncio.create_task(retention_worker(database))
    logger.info(
        "[startup] Background workers started startup_ms={:.0f}",
        (time.perf_counter() - started_at) * 1000,
    )
    logger.info("[telegram] Polling started")

    try:
        await dispatcher.start_polling(bot)
    finally:
        download_task.cancel()
        retention_task.cancel()
        await asyncio.gather(download_task, retention_task, return_exceptions=True)
        await bot.session.close()
        database.close()


if __name__ == "__main__":
    asyncio.run(main())
