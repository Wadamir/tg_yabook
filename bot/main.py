"""
Application entry point.

Responsible for starting the Telegram bot process.
Initializes the event loop and runs the bot polling.
"""

import asyncio
import sys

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
    logger.remove()
    logger.add(
        sys.stderr,
        level="DEBUG" if settings.app_debug else "INFO",
    )
    bot, dispatcher = setup_bot()
    database = Database(settings.db_path)
    configure_database(database)
    configure_i18n(database)
    configure_commands(database)
    configure_callbacks(database)

    download_task = asyncio.create_task(download_worker(bot, database))
    retention_task = asyncio.create_task(retention_worker(database))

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
