"""
Telegram handlers layer.

Contains message, command and callback handlers.
Handlers should be thin and delegate logic to services.
"""

from bot.handlers.commands import router as commands_router
from bot.handlers.messages import router as messages_router

__all__ = ["commands_router", "messages_router"]
