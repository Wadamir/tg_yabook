"""
Application entry point.

Responsible for starting the Telegram bot process.
Initializes the event loop and runs the bot polling.
"""

import asyncio
import sys
import time
import platform

import aiohttp

from aiogram.exceptions import TelegramNetworkError
from loguru import logger

from bot.db.db import Database
from bot.handlers.callbacks import configure_callbacks
from bot.handlers.commands import configure_commands
from bot.handlers.messages import configure_database
from bot.handlers.groups import configure_groups
from bot.i18n.helpers import configure_i18n
from bot.utils.access import configure_access
from bot.setup import setup_bot
from bot.config.settings import settings
from bot.workers.download_worker import download_worker
from bot.utils.startup import StartupCheckError, verify_startup_dependencies
from bot.services.yabooks_client import YabooksApiClient


async def main() -> None:
    started_at = time.perf_counter()
    logger.remove()
    logger.add(
        sys.stderr,
        level="DEBUG" if settings.app_debug else "INFO",
        format="{time:YYYY-MM-DD HH:mm:ss,SSS} | {level:<8} | {name} | {message}",
        backtrace=settings.app_debug,
        diagnose=settings.app_debug,
    )
    logger.info("Application configuration loaded [success]")
    logger.info(
        "Yabook configuration: env={} debug={} db={} api={}",
        settings.app_env,
        settings.app_debug,
        settings.db_path,
        settings.yabook_api_url,
    )
    logger.info(
        "Application runtime: python={} platform={}",
        platform.python_version(),
        platform.platform(),
    )
    bot, dispatcher = setup_bot()
    logger.info("Bot dispatcher and routers initialized [success]")
    database = Database(settings.db_path)
    reset_processing = database.reset_processing_jobs()
    if reset_processing:
        logger.warning(
            "Reset {} stale processing jobs to queued",
            reset_processing,
        )
    logger.info("Database initialized at {} [success]", settings.db_path)
    api_timeout = aiohttp.ClientTimeout(
        total=None,
        connect=15,
        sock_connect=15,
        sock_read=120,
    )
    api_session = aiohttp.ClientSession(timeout=api_timeout)
    yabooks_client = YabooksApiClient(api_session)
    configure_database(database, yabooks_client)
    configure_groups(database)
    configure_i18n(database)
    configure_commands(database)
    configure_callbacks(database, yabooks_client)
    configure_access(database)

    try:
        await verify_startup_dependencies()
    except StartupCheckError as exc:
        logger.warning(
            "Yabook startup check failed; continuing in polling mode and worker reconnects will retry: {}",
            exc,
        )

    try:
        telegram_started = time.perf_counter()
        bot_user = await bot.get_me()
        logger.info(
            "Telegram startup check: direct getMe OK "
            "(bot=@{}, id={}, name={}, duration_ms={:.0f}) [success]",
            bot_user.username or "unknown",
            bot_user.id,
            bot_user.full_name,
            (time.perf_counter() - telegram_started) * 1000,
        )
    except Exception as exc:
        logger.exception("[telegram-startup] getMe failed: {}", exc)

    download_task = asyncio.create_task(
        download_worker(bot, database, yabooks_client)
    )
    logger.info("Yabook download worker started [success]")
    logger.info(
        "[startup] Background workers started startup_ms={:.0f}",
        (time.perf_counter() - started_at) * 1000,
    )
    logger.info("Starting Telegram polling [success]")

    try:
        while True:
            try:
                await dispatcher.start_polling(bot)
                break
            except TelegramNetworkError as exc:
                logger.warning(
                    "Telegram polling network error; retrying in 5 seconds: {}",
                    exc,
                )
                await asyncio.sleep(5)
    finally:
        download_task.cancel()
        await asyncio.gather(download_task, return_exceptions=True)
        await api_session.close()
        await bot.session.close()
        database.close()


if __name__ == "__main__":
    asyncio.run(main())
