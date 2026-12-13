import asyncio
import random
import time
from pathlib import Path

from aiogram import Bot
from aiogram.types import FSInputFile
from loguru import logger

from bot.config.settings import settings
from bot.db.db import Database
from bot.i18n.en import DOWNLOAD_FAILED
from bot.services.downloader import YabookDownloaderService


async def download_worker(bot: Bot, database: Database) -> None:
    while True:
        job = database.next_job()
        if job is None:
            await asyncio.sleep(2)
            continue

        if not database.mark_processing(int(job["id"])):
            continue

        try:
            audiobook_path = await asyncio.to_thread(
                YabookDownloaderService().download_book,
                str(job["url"]),
            )
            database.mark_completed(int(job["id"]), str(audiobook_path))

            await bot.send_document(
                chat_id=int(job["user_id"]),
                document=FSInputFile(
                    audiobook_path,
                    filename=Path(audiobook_path).name,
                ),
            )
        except Exception as exc:
            logger.exception("Download job {} failed: {}", job["id"], exc)
            database.mark_failed(int(job["id"]), str(exc))
            try:
                await bot.send_message(
                    chat_id=int(job["user_id"]),
                    text=DOWNLOAD_FAILED,
                )
            except Exception:
                logger.exception("Could not notify user {}", job["user_id"])

        next_job = database.get_next_user_job(int(job["user_id"]))
        if next_job is not None:
            interval = random.randint(
                max(3600, settings.download_interval_min_seconds),
                max(
                    max(3600, settings.download_interval_min_seconds),
                    settings.download_interval_max_seconds,
                ),
            )
            database.set_job_available_at(
                int(next_job["id"]),
                time.time() + interval,
            )


async def retention_worker(database: Database) -> None:
    while True:
        for row in database.files_to_expire(settings.file_retention_seconds):
            file_path = Path(str(row["file_path"]))
            try:
                file_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.exception("Could not remove expired file {}: {}", file_path, exc)
                continue
            database.mark_expired(int(row["id"]))
        await asyncio.sleep(60)
