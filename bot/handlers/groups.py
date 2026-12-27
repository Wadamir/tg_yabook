"""Group frontend for explicitly approved chats. Existing private downloader stays unchanged."""

from __future__ import annotations

import re
import time
from html import escape

from aiogram import F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
)

from bot.config.settings import settings
from bot.db.db import Database
from bot.db.group_access import GroupAccess
from bot.i18n.helpers import tr_user
from bot.services.public_catalog import (
    Card,
    CatalogueUnavailable,
    detail,
    official_card,
    search,
    valid_search_query,
)
from bot.utils.access import is_admin_user, is_allowed_user, parse_user_ids

router = Router(name="approved_groups")
gate: GroupAccess | None = None
last_request: dict[int, float] = {}
last_chat_request: dict[int, float] = {}
GROUPS = {ChatType.GROUP, ChatType.SUPERGROUP}


def configure_groups(db: Database) -> None:
    """Attach the approval store; create the table only in the enabled mode.

    The store is attached even when the feature is off, so membership events
    still revoke an existing approval: otherwise switching
    ENABLE_APPROVED_GROUPS off and on again resurrected a group that had
    already removed the bot.
    """
    global gate
    gate = GroupAccess(db, create=settings.enable_approved_groups)


def human(message: Message) -> bool:
    return bool(message.from_user and not message.from_user.is_bot and message.sender_chat is None)


def enabled() -> bool:
    return settings.enable_approved_groups and gate is not None and gate.available


async def group_admin(message: Message) -> bool:
    if not human(message) or message.bot is None:
        return False
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except TelegramAPIError:
        return False
    return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


@router.message(Command("request_group"), F.chat.type.in_(GROUPS))
async def request_group(message: Message) -> None:
    if not enabled() or not human(message):
        return
    now = time.monotonic()
    if now - last_chat_request.get(message.chat.id, float("-inf")) < 30:
        # Cheap spam guard: one get_chat_member call per group per 30 seconds.
        return
    last_chat_request[message.chat.id] = now
    uid = message.from_user.id
    if not is_allowed_user(uid) or not await group_admin(message):
        await message.answer("Запрос может подать зарегистрированный администратор группы.")
        return
    created = gate.request(message.chat.id, uid)
    state = gate.status(message.chat.id)
    if state == "approved":
        await message.answer("Группа уже одобрена. Используйте /book название или ссылку.")
        return
    admin_ids = parse_user_ids(settings.bot_admin_id)
    if created and message.bot is not None:
        for admin_id in admin_ids:
            try:
                # No group's title, member list, or unrelated conversation transmitted.
                await message.bot.send_message(
                    admin_id,
                    f"Запрос книжной группы {message.chat.id}.\nПодтвердить: /approve_group {message.chat.id}\nОтклонить: /revoke_group {message.chat.id}",
                )
            except TelegramAPIError:
                pass
    await message.answer(
        f"Запрос сохранён. Передайте администратору сервера ID {message.chat.id} для одобрения."
    )


def group_id(raw: str | None) -> int | None:
    if raw is None or not re.fullmatch(r"-[1-9]\d{0,15}", raw.strip()):
        return None
    n = int(raw.strip())
    return n if -(2**52) < n < 0 else None


@router.message(Command("book", "request_group"), F.chat.type == ChatType.PRIVATE)
async def group_command_hint(message: Message) -> None:
    if not human(message):
        return
    if not is_allowed_user(message.from_user.id):
        # Same refusal as any other private message from an unknown user.
        await message.answer(tr_user(message.from_user.id, "access_denied"))
        return
    if not enabled():
        await message.answer(
            "Групповой поиск отключён. Администратор может включить ENABLE_APPROVED_GROUPS."
        )
        return
    await message.answer(
        "Команда работает в одобренной группе. Используйте /request_group или /book непосредственно там."
    )


@router.message(Command("pending_groups"), F.chat.type == ChatType.PRIVATE)
async def pending_groups(message: Message, command: CommandObject) -> None:
    if not human(message) or not is_admin_user(message.from_user.id):
        return
    if not enabled():
        await message.answer("Групповой режим отключён.")
        return
    before = group_id(command.args) if command.args else 0
    if before is None:
        await message.answer(
            "Используйте /pending_groups или /pending_groups с ID следующей страницы."
        )
        return
    ids = gate.pending_ids(before)
    if not ids:
        await message.answer("Ожидающих заявок нет.")
        return
    displayed = ids[:25]
    lines = [
        "Ожидающие заявки (ID группы):",
        *map(str, displayed),
        "",
        "Одобрить: /approve_group ID",
        "Отклонить: /revoke_group ID",
    ]
    if len(ids) > 25:
        lines.append(f"Следующая страница: /pending_groups {displayed[-1]}")
    await message.answer("\n".join(lines))


@router.message(Command("approve_group"), F.chat.type == ChatType.PRIVATE)
async def approve_group(message: Message, command: CommandObject) -> None:
    if not enabled() or not human(message) or not is_admin_user(message.from_user.id):
        return
    cid = group_id(command.args)
    if cid is None or not gate.approve(cid, message.from_user.id):
        await message.answer("Нет ожидающего запроса для этого ID группы.")
        return
    await message.answer(
        f"Группа {cid} одобрена. Только зарегистрированные пользователи могут искать книги."
    )


@router.message(Command("revoke_group"), F.chat.type == ChatType.PRIVATE)
async def revoke_group(message: Message, command: CommandObject) -> None:
    if not enabled() or not human(message) or not is_admin_user(message.from_user.id):
        return
    cid = group_id(command.args)
    if cid is None or not gate.revoke(cid):
        await message.answer("Нет действующего допуска или заявки для этого ID.")
        return
    await message.answer(f"Доступ группы {cid} отозван.")


@router.my_chat_member(F.chat.type.in_(GROUPS))
async def on_bot_membership(event: ChatMemberUpdated) -> None:
    # A lost LEFT/KICKED event must not be inherited: the next add is treated as
    # a fresh membership and the group has to be approved again.
    left = {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
    away = left | {ChatMemberStatus.RESTRICTED}
    new = event.new_chat_member.status
    old = getattr(getattr(event, "old_chat_member", None), "status", None)
    if gate is None:
        return
    # Revocation runs even while the feature is disabled: it only touches an
    # existing row and never creates the table. A membership transition back
    # from LEFT/KICKED/RESTRICTED also revokes, so a lost removal event cannot
    # keep a stale approval alive after the bot was re-added.
    if new in away or (
        new in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR} and old in away
    ):
        gate.revoke(event.chat.id)


KINDS = {
    "audio": "Аудиокнига (чтец)",
    "text": "Текстовая книга",
    "virtual": "Виртуальный рассказчик — не аудиокнига",
    "audio_unverified": "Аудиоверсия, чтец не подтверждён",
}


def display_duration(raw: str) -> str:
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", raw)
    if not m or not any(m.groups()):
        return raw
    h, minutes, seconds = (int(x or 0) for x in m.groups())
    return (
        " ".join(
            x
            for x in (
                f"{h} ч" if h else "",
                f"{minutes} мин" if minutes else "",
                f"{seconds} с" if seconds else "",
            )
            if x
        )
        or "0 с"
    )


def format_card(c: Card, *, full: bool = False) -> str:
    parts = [
        f"<b>{escape(c.title)}</b>",
        escape(c.author) if c.author else "",
        KINDS.get(c.kind, "Тип не подтверждён"),
    ]
    if c.kind == "audio" and c.narrator:
        parts.append("Чтец: " + escape(c.narrator))
    if c.kind == "text" and c.virtual_available:
        parts.append("Доступен виртуальный рассказчик (не аудиокнига)")
    if full:
        if c.duration:
            parts.append("Длительность: " + escape(display_duration(c.duration)))
        if c.publisher:
            parts.append("Издательство: " + escape(c.publisher))
        if c.pages:
            parts.append("Бумажных страниц: " + escape(c.pages))
        if c.translator:
            parts.append("Переводчик: " + escape(c.translator))
        if c.rights_holder:
            parts.append("Правообладатель: " + escape(c.rights_holder))
        if c.first_publication_year:
            parts.append("Первое издание: " + escape(c.first_publication_year))
        if c.isbn:
            parts.append("ISBN: " + escape(c.isbn))
        if c.genres:
            parts.append("Жанры: " + escape(", ".join(c.genres[:4])))
        if c.age:
            parts.append("Возраст: " + escape(c.age))
        if c.description:
            # Keep the publisher's description as short public metadata excerpt.
            words = c.description.split()
            excerpt = " ".join(words[:16])
            parts.append(escape(excerpt) + ("…" if len(words) > 16 else ""))
    parts.append(f'<a href="{escape(c.url, quote=True)}">Яндекс Книги</a>')
    return "\n".join(p for p in parts if p)


@router.message(Command("book"), F.chat.type.in_(GROUPS))
async def book(message: Message, command: CommandObject) -> None:
    if not enabled() or not human(message):
        return
    cid, uid = message.chat.id, message.from_user.id
    if gate.status(cid) != "approved":
        # Fail closed; do not perform any search or contact the server.
        return
    if not is_allowed_user(uid):
        return
    now = time.monotonic()
    if (
        now - last_request.get(uid, float("-inf")) < 5
        or now - last_chat_request.get(cid, float("-inf")) < 3
    ):
        return
    for cache, key in ((last_request, uid), (last_chat_request, cid)):
        # Returning keys move to the end; evict the least recently admitted request.
        cache.pop(key, None)
        if len(cache) >= 500:
            cache.pop(next(iter(cache)))
        cache[key] = now
    query = (command.args or "").strip()
    if not query and message.reply_to_message:
        reply = message.reply_to_message.text or message.reply_to_message.caption or ""
        links = re.findall(
            r"https://books\.yandex\.ru/(?:audiobooks|books|audio|comicbooks)/[A-Za-z0-9_-]+",
            reply,
        )
        query = next((x for x in links if official_card(x)), "")
    if not query or len(query) > 160:
        await message.answer("/book название и автор, или /book ссылка на Яндекс Книги.")
        return
    try:
        url = official_card(query) if query.startswith("https://") else None
        if url:
            if "/audio/" in url:
                await message.answer(
                    "Это версия с виртуальным рассказчиком, не полноценная аудиокнига.\n" + url,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
                return
            card = await detail(url)
            # Recheck access after the network request in case approval was revoked.
            if gate.status(cid) != "approved" or not is_allowed_user(uid):
                return
            if not card:
                await message.answer("Не удалось подтвердить метаданные карточки.")
                return
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="Открыть в Яндекс Книгах", url=card.url)]
                ]
            )
            await message.answer(
                format_card(card, full=True),
                parse_mode="HTML",
                reply_markup=keyboard,
                link_preview_options=LinkPreviewOptions(is_disabled=False),
            )
            return
        if not valid_search_query(query):
            await message.answer("Укажите название и автора, либо прямую карточку Яндекс Книг.")
            return
        cards = await search(query)
        if gate.status(cid) != "approved" or not is_allowed_user(uid):
            return
        if not cards:
            await message.answer("Подтверждённых результатов не нашла.")
            return
        # Preserve relevance order from the catalogue; do not truncate markup.
        text = "Результаты открытого каталога:"
        suffix = "\n\nПодробнее: /book и ссылка на нужную карточку."
        for card in cards[:5]:
            block = "\n\n" + format_card(card)
            if len(text) + len(block) + len(suffix) > 3900:
                break
            text += block
        await message.answer(
            text + suffix,
            parse_mode="HTML",
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
    except CatalogueUnavailable:
        if gate.status(cid) != "approved" or not is_allowed_user(uid):
            return
        await message.answer(
            "Открытый каталог сейчас недоступен. Не пытаюсь обходить ограничения или входить в аккаунт."
        )
