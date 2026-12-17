from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from bot.i18n.helpers import tr_user
from bot.i18n.service import LANGS
from bot.utils.access import get_user_role, is_admin_user
from bot.admin.keyboards import admin_reply_keyboard


def is_admin(user_id: int) -> bool:
    return is_admin_user(user_id)


def newbie_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=tr_user(user_id, "btn_registration_request"))],
        ],
        resize_keyboard=True,
    )


def language_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{meta['flag']} {meta['label']}",
                    callback_data=f"lang_{code}",
                )
                for code, meta in LANGS.items()
            ]
        ]
    )


def main_keyboard(user_id: int, admin_mode: bool = False) -> ReplyKeyboardMarkup:
    role = get_user_role(user_id)
    if role in {"newbie", "pending"}:
        return newbie_keyboard(user_id)
    keyboard = [
        [
            KeyboardButton(text=tr_user(user_id, "btn_language")),
            KeyboardButton(text=tr_user(user_id, "btn_help")),
        ],
        [
            KeyboardButton(text=tr_user(user_id, "btn_donate")),
            KeyboardButton(text=tr_user(user_id, "btn_plan")),
        ],
        [
            KeyboardButton(text=tr_user(user_id, "btn_user_downloads")),
        ],
    ]
    if is_admin(user_id):
        keyboard.append(
            [
                KeyboardButton(
                    text=tr_user(
                        user_id,
                        "btn_user_mode" if admin_mode else "btn_admin_mode",
                    )
                )
            ]
        )
        if admin_mode:
            return admin_reply_keyboard(user_id)
    return ReplyKeyboardMarkup(
        keyboard=keyboard,
        resize_keyboard=True,
    )


def donate_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=tr_user(user_id, "donate_10_stars"),
                    callback_data="donate_10",
                ),
                InlineKeyboardButton(
                    text=tr_user(user_id, "donate_100_stars"),
                    callback_data="donate_100",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=tr_user(user_id, "donate_300_stars"),
                    callback_data="donate_300",
                ),
                InlineKeyboardButton(
                    text=tr_user(user_id, "donate_500_stars"),
                    callback_data="donate_500",
                ),
            ],
        ]
    )