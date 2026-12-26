import tempfile
from pathlib import Path
from typing import cast
from unittest.mock import patch

from bot.db.db import Database
from bot.i18n import helpers as i18n_helpers
from bot.utils.library import (
    TELEGRAM_PHOTO_CAPTION_LIMIT,
    _truncate_library_description,
    build_library_card,
)


def test_next_available_at_uses_active_job_started_and_available_times():
    with tempfile.TemporaryDirectory() as temp_dir:
        database = Database(str(Path(temp_dir) / "bot.sqlite3"))
        database.connection.execute(
            """
            INSERT INTO download_jobs (
                user_id, url, status, created_at, started_at, available_at
            )
            VALUES (?, ?, 'processing', 10, 300, 250),
                   (?, ?, 'queued', 20, NULL, 500)
            """,
            (42, "https://example.com/one", 42, "https://example.com/two"),
        )
        database.connection.commit()

        with patch("bot.db.db.time.time", return_value=1000), patch(
            "bot.db.db.random.randint", return_value=3600
        ):
            available_at = database.get_next_available_at(42, 3600, 3600)

        assert available_at == 4100
        database.close()


def test_library_description_truncation_escapes_complete_source():
    caption = "Library card"
    result = _truncate_library_description(
        caption,
        "&" * 2000,
        "Description",
    )

    assert len(result) <= TELEGRAM_PHOTO_CAPTION_LIMIT
    assert "<b>Description</b>" in result
    assert "&amp;" in result


def test_admin_registration_notification_uses_admin_language():
    class FakeDatabase:
        def get_user_language(self, user_id: int) -> str:
            return "ru" if user_id == 100 else "en"

    i18n_helpers.configure_i18n(cast(Database, FakeDatabase()))

    admin_text = i18n_helpers.tr_user(
        100,
        "registration_request_admin",
        name="Test",
        username="@test",
        target_user_id=200,
    )
    assert "Новая заявка" in admin_text


def test_library_card_shows_duration_pages_year_and_genres():
    class FakeDatabase:
        def get_user_language(self, user_id: int) -> str:
            return "ru"

    i18n_helpers.configure_i18n(cast(Database, FakeDatabase()))

    audiobook = {
        "object_id": "audio-1",
        "title": "Аудиокнига",
        "content_type": "audiobook",
        "original_year": 2024,
        "genres": ["Фэнтези"],
        "metadata": {
            "duration_seconds": 9000,
            "narrators": ["Чтец"],
        },
    }
    _, audiobook_caption, _ = build_library_card(100, audiobook, 0)
    assert "2 ч." in audiobook_caption
    assert "30 мин." in audiobook_caption
    assert "2024" in audiobook_caption
    assert "Жанр" in audiobook_caption
    assert "Фэнтези" in audiobook_caption

    book = {
        "object_id": "book-1",
        "title": "Книга",
        "content_type": "book",
        "year": 2023,
        "metadata": {
            "page_count": 320,
            "genres": ["Роман"],
        },
    }
    _, book_caption, _ = build_library_card(100, book, 0)
    assert "Кол-во страниц" in book_caption
    assert "320" in book_caption
    assert "2023" in book_caption
    assert "Жанр" in book_caption
    assert "Роман" in book_caption


def test_library_card_shows_delete_button_for_admin_only():
    class FakeDatabase:
        def get_user_language(self, user_id: int) -> str:
            return "ru"

    i18n_helpers.configure_i18n(cast(Database, FakeDatabase()))
    item = {"object_id": "book-1", "title": "Book"}

    with patch("bot.utils.library.is_admin_user", return_value=True):
        _, _, admin_keyboard = build_library_card(100, item, 0)

    admin_action_texts = [
        button.text
        for row in admin_keyboard.inline_keyboard
        for button in row
    ]
    assert "Скачать" in admin_action_texts
    assert "Удалить" in admin_action_texts

    with patch("bot.utils.library.is_admin_user", return_value=False):
        _, _, user_keyboard = build_library_card(200, item, 0)

    user_action_texts = [
        button.text
        for row in user_keyboard.inline_keyboard
        for button in row
    ]
    assert "Скачать" in user_action_texts
    assert "Удалить" not in user_action_texts
