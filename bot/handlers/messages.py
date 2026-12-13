import re
import time
from urllib.parse import urlparse

from aiogram import F, Router
from aiogram.types import Message

from bot.i18n.en import (
    DOWNLOAD_FAILED,
    DOWNLOAD_STARTED,
    ACCESS_DENIED,
    QUEUE_FULL,
    QUEUED,
    SEND_YANDEX_BOOKS_LINK,
)
from bot.config.settings import settings
from bot.db.db import Database

router = Router(name="messages")

URL_PATTERN = re.compile(r"https?://[^\s]+")
database: Database | None = None


def configure_database(db: Database) -> None:
    global database
    database = db


def is_allowed(user_id: int) -> bool:
    allowed = {
        int(value.strip())
        for value in settings.allowed_user_ids.replace(",", " ").split()
        if value.strip().isdigit()
    }
    return user_id in allowed


def extract_yandex_books_url(text: str) -> str | None:
    for match in URL_PATTERN.findall(text):
        url = match.rstrip(".,!?;:)]")
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if hostname == "books.yandex.ru" or hostname.endswith(".books.yandex.ru"):
            return url
    return None


@router.message(F.text)
async def handle_text(message: Message) -> None:
    if message.from_user is None or not is_allowed(message.from_user.id):
        await message.answer(ACCESS_DENIED)
        return

    url = extract_yandex_books_url(message.text or "")
    if url is None:
        await message.answer(SEND_YANDEX_BOOKS_LINK)
        return

    if database is None:
        await message.answer(DOWNLOAD_FAILED)
        return

    user_id = message.from_user.id
    recent_jobs = database.count_recent_jobs(user_id, 86400)
    if recent_jobs >= settings.daily_download_limit:
        await message.answer(QUEUE_FULL)
        return

    job_id = database.create_job(user_id, url, time.time())
    position_row = database.connection.execute(
        """
        SELECT COUNT(*) AS position
        FROM download_jobs
        WHERE status = 'queued'
          AND (
              created_at < (SELECT created_at FROM download_jobs WHERE id = ?)
              OR (
                  created_at = (SELECT created_at FROM download_jobs WHERE id = ?)
                  AND id <= ?
              )
          )
        """,
        (job_id, job_id, job_id),
    ).fetchone()
    position = int(position_row["position"])
    await message.answer(QUEUED.format(position=position))