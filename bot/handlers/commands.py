from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from bot.i18n.en import START_MESSAGE

router = Router(name="commands")


@router.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(START_MESSAGE)