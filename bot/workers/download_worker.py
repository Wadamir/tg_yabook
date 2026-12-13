import asyncio
import random
import time
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramEntityTooLarge
from aiogram.types import FSInputFile
from loguru import logger

from bot.config.settings import settings
from bot.db.db import Database
from bot.i18n.en import DOWNLOAD_FAILED
from bot.i18n.helpers import tr_user
from bot.services.downloader import YabookDownloaderService


async def download_worker(bot: Bot, database: Database) -> None:
    while True:
        job = database.next_job()
        if job is None:
            await asyncio.sleep(2)
            continue
        logger.info(
            "[worker] job received job_id={} user_id={} url={}",
            job["id"],
            job["user_id"],
            job["url"],
        )

        if not database.mark_processing(int(job["id"])):
            continue
        logger.info(
            "[worker] download started job_id={} user_id={} url={}",
            job["id"],
            job["user_id"],
            job["url"],
        )

        audiobook_path: Path | None = None
        try:
            audiobook_path = await asyncio.to_thread(
                YabookDownloaderService().download_book,
                str(job["url"]),
            )
            audiobook_path = Path(audiobook_path)
            file_size = audiobook_path.stat().st_size
            limit_bytes = settings.telegram_document_limit_mb * 1024 * 1024
            logger.info(
                "[worker] download completed job_id={} user_id={} file={} size_bytes={} size_mb={:.1f}",
                job["id"],
                job["user_id"],
                audiobook_path,
                file_size,
                file_size / 1024 / 1024,
            )

            if file_size > limit_bytes:
                logger.warning(
                    "[worker] Telegram delivery skipped: file too large job_id={} size_bytes={} limit_bytes={}",
                    job["id"],
                    file_size,
                    limit_bytes,
                )
                database.mark_delivery_failed(
                    int(job["id"]),
                    "Telegram Bot API document limit exceeded",
                    str(audiobook_path),
                )
                await bot.send_message(
                    chat_id=int(job["user_id"]),
                    text=tr_user(
                        int(job["user_id"]),
                        "large_file",
                    ),
                )
            else:
                await bot.send_document(
                    chat_id=int(job["user_id"]),
                    document=FSInputFile(
                        audiobook_path,
                        filename=audiobook_path.name,
                    ),
                )
                database.mark_completed(int(job["id"]), str(audiobook_path))
                logger.info(
                    "[worker] delivery completed job_id={} user_id={} file={}",
                    job["id"],
                    job["user_id"],
                    audiobook_path,
                )
        except Exception as exc:
            logger.exception(
                "[worker] job failed job_id={} user_id={} error={}",
                job["id"],
                job["user_id"],
                exc,
            )
            if audiobook_path is not None:
                database.mark_delivery_failed(
                    int(job["id"]),
                    str(exc),
                    str(audiobook_path),
                )
            else:
                database.mark_failed(int(job["id"]), str(exc))
            try:
                if isinstance(exc, TelegramEntityTooLarge):
                    text = tr_user(int(job["user_id"]), "large_file")
                else:
                    text = DOWNLOAD_FAILED
                await bot.send_message(
                    chat_id=int(job["user_id"]),
                    text=text,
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
