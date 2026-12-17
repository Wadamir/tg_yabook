import tempfile
from pathlib import Path
from unittest.mock import patch

from bot.db.db import Database
from bot.utils.library import (
    TELEGRAM_PHOTO_CAPTION_LIMIT,
    _truncate_library_description,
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
