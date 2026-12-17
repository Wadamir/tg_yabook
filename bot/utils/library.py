from html import escape

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.i18n.helpers import tr_user


LIBRARY_PAGE_SIZE = 10


def _library_type(user_id: int, content_type: object) -> str:
    value = str(content_type or "").strip().lower()
    key = f"library_type_{value}" if value in {"audiobook", "book", "comicbook"} else "library_type_unknown"
    return tr_user(user_id, key)


def _library_icon(content_type: object) -> str:
    value = str(content_type or "").strip().lower()
    if value == "audiobook":
        return "🎧"
    if value == "comicbook":
        return "📚"
    return "📖"


def build_library_page(
    user_id: int,
    payload: dict,
    offset: int,
) -> tuple[str, InlineKeyboardMarkup | None]:
    items = payload.get("items")
    if not isinstance(items, list):
        items = []
    total = payload.get("total")
    total = total if isinstance(total, int) else len(items)

    title = tr_user(user_id, "user_downloads_title")
    if not items:
        return (
            f"{title}\n\n{tr_user(user_id, 'library_empty')}",
            None,
        )

    page = offset // LIBRARY_PAGE_SIZE + 1
    pages = max(1, (total + LIBRARY_PAGE_SIZE - 1) // LIBRARY_PAGE_SIZE)
    lines = [
        f"{title} ({tr_user(user_id, 'library_page', page=page, pages=pages)})\n"
    ]
    for page_index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        number = offset + page_index
        name = str(item.get("title") or "—").strip() or "—"
        authors = item.get("authors")
        if isinstance(authors, list) and authors:
            author = ", ".join(str(author) for author in authors)
        else:
            author = str(item.get("author") or "—").strip() or "—"
        content_type_value = item.get("content_type")
        content_type = _library_type(user_id, content_type_value)
        icon = _library_icon(content_type_value)
        year = item.get("original_year")
        year_text = f" ({year})" if isinstance(year, int) else ""
        lines.append(
            f"<b>{number}. {escape(name)}</b>\n"
            f"👤 {escape(author)} • {icon} {escape(content_type)}{escape(year_text)}"
        )

    text = "\n\n".join(lines)
    keyboard_rows: list[list[InlineKeyboardButton]] = []

    pagination: list[InlineKeyboardButton] = []
    if offset > 0:
        pagination.append(
            InlineKeyboardButton(
                text=tr_user(user_id, "library_prev"),
                callback_data=f"library_page:{max(0, offset - LIBRARY_PAGE_SIZE)}",
            )
        )
    if offset + len(items) < total:
        pagination.append(
            InlineKeyboardButton(
                text=tr_user(user_id, "library_next"),
                callback_data=f"library_page:{offset + LIBRARY_PAGE_SIZE}",
            )
        )
    if pagination:
        keyboard_rows.append(pagination)

    number_row: list[InlineKeyboardButton] = []
    for page_index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        object_id = str(item.get("object_id") or "").strip()
        if not object_id:
            continue
        number = offset + page_index
        number_row.append(
            InlineKeyboardButton(
                text=str(number),
                callback_data=f"library_link:{object_id}",
            )
        )
        if len(number_row) == 5:
            keyboard_rows.append(number_row)
            number_row = []
    if number_row:
        keyboard_rows.append(number_row)

    return text, InlineKeyboardMarkup(inline_keyboard=keyboard_rows) if keyboard_rows else None
