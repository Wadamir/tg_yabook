from html import escape

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.i18n.helpers import tr_user
from bot.utils.access import is_admin_user
from bot.utils.formatting import truncate_text_by_words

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
    return str(item.get("author") or "").strip()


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


def _library_genres(item: dict) -> str:
    genres = item.get("genres")
    if isinstance(genres, list) and genres:
        return ", ".join(
            str(genre).strip()
            for genre in genres
            if str(genre).strip()
        )
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        metadata_genres = metadata.get("genres")
        if isinstance(metadata_genres, list) and metadata_genres:
            return ", ".join(
                str(genre).strip()
                for genre in metadata_genres
                if str(genre).strip()
            )
        genre_entities = metadata.get("genre_entities")
        if isinstance(genre_entities, list) and genre_entities:
            names = [
                str(genre.get("name") or "").strip()
                for genre in genre_entities
                if isinstance(genre, dict)
            ]
            if names:
                return ", ".join(name for name in names if name)
    return ""


def _library_duration(item: dict) -> tuple[int, int] | None:
    def find(
        value: object,
        *,
        milliseconds: bool = False,
        duration_in_minutes: bool = False,
    ) -> tuple[int, int] | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            seconds = int(value) * 60 if duration_in_minutes else int(value)
            if milliseconds:
                seconds //= 1000
            if seconds <= 0:
                return None
            hours, remainder = divmod(seconds, 3600)
            minute_count = remainder // 60
            return hours, minute_count
        if isinstance(value, str):
            text = value.strip().lower()
            if ":" in text:
                parts = [int(part) for part in text.split(":") if part.isdigit()]
                if len(parts) == 2:
                    seconds = parts[0] * 60 + parts[1]
                    hours, remainder = divmod(seconds, 3600)
                    return hours, remainder // 60
                if len(parts) == 3:
                    seconds = parts[0] * 3600 + parts[1] * 60 + parts[2]
                    hours, remainder = divmod(seconds, 3600)
                    return hours, remainder // 60
            digits = "".join(character for character in text if character.isdigit())
            if digits:
                seconds = int(digits)
                if milliseconds:
                    seconds //= 1000
                elif duration_in_minutes:
                    seconds *= 60
                if seconds > 0:
                    hours, remainder = divmod(seconds, 3600)
                    return hours, remainder // 60
        return None

    keys = (
        ("duration", False, False),
        ("duration_seconds", False, False),
        ("duration_sec", False, False),
        ("duration_ms", True, False),
        ("duration_minutes", False, True),
        ("length", False, False),
        ("length_seconds", False, False),
    )
    for key, milliseconds, duration_in_minutes in keys:
        result = find(
            item.get(key),
            milliseconds=milliseconds,
            duration_in_minutes=duration_in_minutes,
        )
        if result is not None:
            return result
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key, milliseconds, duration_in_minutes in keys:
            result = find(
                metadata.get(key),
                milliseconds=milliseconds,
                duration_in_minutes=duration_in_minutes,
            )
            if result is not None:
                return result
    return None


def _library_page_count(item: dict) -> int | None:
    def find(value: object) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value > 0 else None
        if isinstance(value, dict):
            for key in ("count", "total", "pages", "value"):
                found = find(value.get(key))
                if found is not None:
                    return found
            return None
        if isinstance(value, str):
            digits = "".join(character for character in value if character.isdigit())
            if digits:
                result = int(digits)
                return result if result > 0 else None
        return None

    keys = (
        "page_count",
        "pages_count",
        "pages",
        "paper_page_count",
        "paper_pages",
        "total_pages",
        "number_of_pages",
        "page_amount",
        "printed_pages",
        "page_total",
        "pagination",
    )
    for key in keys:
        result = find(item.get(key))
        if result is not None:
            return result
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in keys:
            result = find(metadata.get(key))
            if result is not None:
                return result
    return None


def _library_format_duration(user_id: int, duration: tuple[int, int]) -> str:
    hours, minutes = duration
    parts: list[str] = []
    if hours > 0:
        parts.append(f"{hours} {tr_user(user_id, 'library_hours')}")
    if minutes > 0:
        parts.append(f"{minutes} {tr_user(user_id, 'library_minutes')}")
    return " ".join(parts)


TELEGRAM_PHOTO_CAPTION_LIMIT = 1024


def _truncate_library_description(
    base_caption: str,
    description: str,
    description_label: str,
) -> str:
    if not description:
        return base_caption

    prefix = (
        f"\n\n<b>{escape(description_label)}</b>\n"
        "<blockquote expandable>"
    )
    suffix = "</blockquote>"
    fixed_length = len(base_caption) + len(prefix) + len(suffix)
    available_length = TELEGRAM_PHOTO_CAPTION_LIMIT - fixed_length
    if available_length <= 0:
        return base_caption

    source_length = available_length
    truncated_description = truncate_text_by_words(description, source_length)
    escaped_description = escape(truncated_description)
    while len(escaped_description) > available_length and source_length > 0:
        source_length -= 1
        truncated_description = truncate_text_by_words(description, source_length)
        escaped_description = escape(truncated_description)

    if not escaped_description:
        return base_caption

    result = f"{base_caption}{prefix}{escaped_description}{suffix}"
    if len(result) > TELEGRAM_PHOTO_CAPTION_LIMIT:
        return base_caption
    return result


def build_library_download_text(
    user_id: int,
    item: dict | None,
    download_url: str,
) -> str:
    title = ""
    author = ""
    if item is not None:
        title = str(item.get("title") or "").strip()
        author = _library_author(item)

    if author and title:
        book_label = f" «{author} • {title}»"
    elif title:
        book_label = f" «{title}»"
    elif author:
        book_label = f" «{author}»"
    else:
        book_label = ""

    return tr_user(
        user_id,
        "download_link_ready",
        url=escape(download_url),
        book_label=escape(book_label),
    )


def _library_year(item: dict) -> int | None:
    def find(value: object) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if 1000 <= value <= 2100 else None
        if isinstance(value, float):
            year = int(value)
            return year if 1000 <= year <= 2100 else None
        if isinstance(value, str):
            value = value.strip()
            if len(value) >= 4 and value[:4].isdigit():
                year = int(value[:4])
                return year if 1000 <= year <= 2100 else None
        return None

    keys = (
        "original_year",
        "publication_year",
        "published_year",
        "year",
        "publication_date",
        "published_at",
    )
    for key in keys:
        year = find(item.get(key))
        if year is not None:
            return year
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in keys:
            year = find(metadata.get(key))
            if year is not None:
                return year
    return None


def build_library_card(
    user_id: int,
    item: dict,
    offset: int,
) -> tuple[str, str, InlineKeyboardMarkup]:
    name = str(item.get("title") or "").strip()
    author = _library_author(item)
    content_type_value = item.get("content_type")
    content_type = _library_type(user_id, content_type_value)
    year = _library_year(item)
    details = f"{_library_icon(content_type_value)} {escape(content_type)}"
    if str(content_type_value or "").strip().lower() == "audiobook":
        narrators = _library_narrators(item)
        if narrators:
            details += (
                f" • {escape(tr_user(user_id, 'library_narrator'))}: "
                f"{escape(narrators)}"
            )
        duration = _library_duration(item)
        if duration is not None:
            duration_text = _library_format_duration(user_id, duration)
            if duration_text:
                details = (
                    f"{_library_icon(content_type_value)} {escape(content_type)}"
                    f" • {escape(duration_text)}"
                )
                if narrators:
                    details += (
                        f" • {escape(tr_user(user_id, 'library_narrator'))}: "
                        f"{escape(narrators)}"
                    )
    elif str(content_type_value or "").strip().lower() == "book":
        page_count = _library_page_count(item)
        if page_count is not None:
            details += (
                f" • {escape(tr_user(user_id, 'library_page_count'))}: "
                f"{page_count}"
            )
    genres = _library_genres(item)
    if genres:
        details += f" • {escape(tr_user(user_id, 'library_genre'))}: {escape(genres)}"
    if isinstance(year, int):
        details += f" • {escape(str(year))}"
    description = _library_description(item)
    caption_lines = [f"<b>{escape(name)}</b>"] if name else []
    if author:
        caption_lines.append(f"👤 {escape(author)}")
    caption_lines.append(details)
    caption = "\n".join(caption_lines)
    if description:
        caption = _truncate_library_description(
            caption,
            description,
            tr_user(user_id, "library_description"),
        )
    object_id = str(item.get("object_id") or "").strip()
    action_buttons = [
        InlineKeyboardButton(
            text=tr_user(user_id, "library_download"),
            callback_data=f"library_link:{object_id}",
        )
    ]
    if is_admin_user(user_id):
        action_buttons.append(
            InlineKeyboardButton(
                text=tr_user(user_id, "library_delete"),
                callback_data=f"library_delete:{offset}:{object_id}",
            )
        )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            action_buttons,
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
        name = str(item.get("title") or "").strip()
        author = _library_author(item)
        content_type_value = item.get("content_type")
        content_type = _library_type(user_id, content_type_value)
        icon = _library_icon(content_type_value)
        year = _library_year(item)
        year_text = f" ({year})" if isinstance(year, int) else ""
        details = f"{icon} {escape(content_type)}"
        if str(content_type_value or "").strip().lower() == "audiobook":
            narrators = _library_narrators(item)
            duration = _library_duration(item)
            if duration is not None:
                duration_text = _library_format_duration(user_id, duration)
                if duration_text:
                    details = f"{icon} {escape(content_type)} • {escape(duration_text)}"
            if narrators:
                details += (
                    f" • {escape(tr_user(user_id, 'library_narrator'))}: "
                    f"{escape(narrators)}"
                )
        elif str(content_type_value or "").strip().lower() == "book":
            page_count = _library_page_count(item)
            if page_count is not None:
                details += (
                    f" • {escape(tr_user(user_id, 'library_page_count'))}: "
                    f"{page_count}"
                )
        genres = _library_genres(item)
        if genres:
            details += f" • {escape(tr_user(user_id, 'library_genre'))}: {escape(genres)}"
        item_lines = [f"<b>{number}. {escape(name)}</b>"] if name else [f"<b>{number}.</b>"]
        item_details = details + escape(year_text)
        if author:
            item_details = f"👤 {escape(author)} • {item_details}"
        item_lines.append(item_details)
        lines.append("\n".join(item_lines))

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
