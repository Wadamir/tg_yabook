from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message
from loguru import logger

from bot.i18n.helpers import tr_user
from bot.keyboards.main import language_keyboard, main_keyboard
from bot.db.db import Database
from bot.utils.access import is_allowed_user

router = Router(name="commands")
database: Database | None = None


def configure_commands(db: Database) -> None:
    global database
    database = db


@router.message(CommandStart())
async def start(message: Message) -> None:
    if message.from_user is None:
        return
    if message.chat.type != "private":
        return

    user_id = message.from_user.id
    if not is_allowed_user(user_id):
        await message.answer(tr_user(user_id, "access_denied"))
        return
    logger.info(
        "[message] received user_id={} kind=start_command username={}",
        user_id,
        message.from_user.username or "",
    )
    if database is not None:
        is_new = database.register_user(
            user_id,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            username=message.from_user.username,
        )
    else:
        is_new = True

    if is_new or (database is not None and database.get_user_language(user_id) is None):
        await message.answer(
            tr_user(user_id, "start_welcome_new"),
            reply_markup=language_keyboard(),
        )
        return

    await message.answer(
        tr_user(user_id, "start_welcome_back"),
        reply_markup=main_keyboard(
            user_id,
            admin_mode=False,
        ),
    )
