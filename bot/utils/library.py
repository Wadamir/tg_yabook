from html import escape

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.i18n.helpers import tr_user


LIBRARY_PAGE_SIZE = 5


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


def _library_author(item: dict) -> str:
    authors = item.get("authors")
    if isinstance(authors, list) and authors:
        return ", ".join(str(author).strip() for author in authors if str(author).strip())
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        metadata_authors = metadata.get("authors")
        if isinstance(metadata_authors, list) and metadata_authors:
            return ", ".join(
                str(author).strip()
                for author in metadata_authors
                if str(author).strip()
            )
        author_entities = metadata.get("author_entities")
        if isinstance(author_entities, list) and author_entities:
            names = [
                str(author.get("name") or "").strip()
                for author in author_entities
                if isinstance(author, dict)
            ]
            if names:
                return ", ".join(name for name in names if name)
    return str(item.get("author") or "—").strip() or "—"


def _library_cover(item: dict) -> str:
    for key in ("cover_url", "cover", "image_url", "poster_url"):
        cover = str(item.get(key) or "").strip()
        if cover:
            return cover
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in ("cover_url", "cover", "image_url", "poster_url"):
            cover = str(metadata.get(key) or "").strip()
            if cover:
                return cover
    return ""


def _library_description(item: dict) -> str:
    for key in ("description", "annotation", "short_description"):
        value = str(item.get(key) or "").strip()
        if value:
            return value
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in ("description", "annotation", "short_description"):
            value = str(metadata.get(key) or "").strip()
            if value:
                return value
    return ""


def _library_narrators(item: dict) -> str:
    narrators = item.get("narrators")
    if isinstance(narrators, list) and narrators:
        return ", ".join(
            str(narrator).strip()
            for narrator in narrators
            if str(narrator).strip()
        )
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        metadata_narrators = metadata.get("narrators")
        if isinstance(metadata_narrators, list) and metadata_narrators:
            return ", ".join(
                str(narrator).strip()
                for narrator in metadata_narrators
                if str(narrator).strip()
            )
        narrator_entities = metadata.get("narrator_entities")
        if isinstance(narrator_entities, list) and narrator_entities:
            names = [
                str(narrator.get("name") or "").strip()
                for narrator in narrator_entities
                if isinstance(narrator, dict)
            ]
            if names:
                return ", ".join(name for name in names if name)
    return ""


def build_library_card(
    user_id: int,
    item: dict,
    offset: int,
) -> tuple[str, str, InlineKeyboardMarkup]:
    name = str(item.get("title") or "—").strip() or "—"
    cover_url = _library_cover(item)
    author = _library_author(item)
    content_type_value = item.get("content_type")
    content_type = _library_type(user_id, content_type_value)
    year = item.get("original_year")
    if not isinstance(year, int):
        metadata = item.get("metadata")
        if isinstance(metadata, dict):
            year = metadata.get("original_year")
    if not isinstance(year, int):
        for key in ("year", "publication_year", "published_year"):
            candidate = item.get(key)
            if isinstance(candidate, int):
                year = candidate
                break
    year_text = str(year) if isinstance(year, int) else "—"
    details = f"{_library_icon(content_type_value)} {escape(content_type)}"
    if str(content_type_value or "").strip().lower() == "audiobook":
        narrators = _library_narrators(item)
        if narrators:
            details += (
                f" • {escape(tr_user(user_id, 'library_narrator'))}: "
                f"{escape(narrators)}"
            )
    details += f" • {escape(year_text)}"
    description = _library_description(item) or "—"
    if len(description) > 800:
        description = f"{description[:797].rstrip()}..."

    cover_line = (
        f'📷 <a href="{escape(cover_url)}">{escape(tr_user(user_id, "library_cover"))}</a>\n'
        if cover_url
        else ""
    )
    caption = (
        f"<b>{escape(name)}</b>\n"
        f"{cover_line}"
        f"👤 {escape(author)}\n"
        f"{details}\n\n"
        f"<b>{escape(tr_user(user_id, 'library_description'))}</b>\n"
        f"<blockquote expandable>{escape(description)}</blockquote>"
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=tr_user(user_id, "library_download"),
                    callback_data=f"library_link:{str(item.get('object_id') or '').strip()}",
                )
            ],
            [
                InlineKeyboardButton(
                    text=tr_user(user_id, "library_back"),
                    callback_data=f"library_page:{offset}",
                )
            ],
        ]
    )
    return _library_cover(item), caption, keyboard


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
        author = _library_author(item)
        content_type_value = item.get("content_type")
        content_type = _library_type(user_id, content_type_value)
        icon = _library_icon(content_type_value)
        year = item.get("original_year")
        year_text = f" ({year})" if isinstance(year, int) else ""
        details = f"{icon} {escape(content_type)}"
        if str(content_type_value or "").strip().lower() == "audiobook":
            narrators = _library_narrators(item)
            if narrators:
                details += (
                    f" • {escape(tr_user(user_id, 'library_narrator'))}: "
                    f"{escape(narrators)}"
                )
        lines.append(
            f"<b>{number}. {escape(name)}</b>\n"
            f"👤 {escape(author)} • {details}{escape(year_text)}"
        )

    text = "\n\n".join(lines)
    keyboard_rows: list[list[InlineKeyboardButton]] = []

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
                callback_data=f"library_card:{offset}:{object_id}",
            )
        )
        if len(number_row) == 5:
            keyboard_rows.append(number_row)
            number_row = []
    if number_row:
        keyboard_rows.append(number_row)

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

    return text, InlineKeyboardMarkup(inline_keyboard=keyboard_rows) if keyboard_rows else None
