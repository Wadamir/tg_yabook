from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from bot.i18n.helpers import tr_user


def admin_reply_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr_user(user_id, "btn_stats")),
                KeyboardButton(text=tr_user(user_id, "btn_users")),
            ],
            [
                KeyboardButton(text=tr_user(user_id, "btn_downloads")),
                KeyboardButton(text=tr_user(user_id, "btn_system_status")),
            ],
            [
                KeyboardButton(text=tr_user(user_id, "btn_files")),
            ],
            [
                KeyboardButton(text=tr_user(user_id, "btn_reset_queue")),
            ],
            [
                KeyboardButton(text=tr_user(user_id, "btn_user_mode")),
            ],
        ],
        resize_keyboard=True,
    )
