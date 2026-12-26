"""
Application bootstrap and composition root.

Responsible for initializing and wiring together
all core components such as:
- configuration
- database
- services
- Telegram handlers

This module defines the setup_bot() function,
which returns fully configured bot and dispatcher instances.
"""

from aiogram import Bot, Dispatcher

from bot.config.settings import settings
from bot.handlers import callbacks_router, commands_router, messages_router
from bot.handlers.groups import router as groups_router


def setup_bot() -> tuple[Bot, Dispatcher]:
    bot = Bot(token=settings.bot_token)
    dispatcher = Dispatcher()
    dispatcher.include_router(groups_router)
    dispatcher.include_router(commands_router)
    dispatcher.include_router(callbacks_router)
    dispatcher.include_router(messages_router)
    return bot, dispatcher
