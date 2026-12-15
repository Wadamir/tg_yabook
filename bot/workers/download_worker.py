import asyncio
import time
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from loguru import logger

from bot.config.settings import settings
from bot.db.db import Database
from bot.i18n.helpers import tr_user
from bot.services.file_server import build_signed_download_url
from bot.services.download import (
    DownloaderLinkRecognitionError,
    DownloaderServiceError,
    YabookDownloadService,
)
from bot.services.download_result import DownloadResult
from bot.services.metadata import YabookMetadataService
from bot.utils.formatting import format_retention


def build_download_url(audiobook_path: Path) -> str:
    return build_signed_download_url(audiobook_path)


async def _download_worker_loop(bot: Bot, database: Database) -> None:
    while True:
        job = database.next_job()
        if job is None:
            await asyncio.sleep(2)
            continue
        job_started = time.perf_counter()
        logger.info(
            "[worker 1] processing job job_id={} user_id={} url={}",
            job["id"],
            job["user_id"],
            job["url"],
        )

        if not database.mark_processing(int(job["id"])):
            continue
        retry_count = int(job["retry_count"] or 0) + 1
        if retry_count > settings.worker_max_attempts:
            database.mark_failed(
                int(job["id"]),
                "Maximum retry attempts exceeded",
            )
            continue
        job_id = int(job["id"])
        user_id = int(job["user_id"])
        job_url = str(job["url"])
        logger.info(
            "[worker] received job job_id={} user_id={} url={}",
            job_id,
            user_id,
            job_url,
        )
        logger.info(
            "[worker] download started job_id={} user_id={} url={}",
            job_id,
            user_id,
            job_url,
        )

        download_result: DownloadResult | None = None
        audiobook_path: Path | None = None
        progress_message_id = job["progress_message_id"]
        progress_text = tr_user(int(job["user_id"]), "reading_info")
        loop = asyncio.get_running_loop()
        progress_variant = 0
        progress_status = "reading_info"
        progress_title = ""
        progress_extra = ""
        progress_updates_enabled = True

        before_files = {
            path.resolve()
            for path in (
                Path(settings.yabook_dir) / settings.yabook_books_dir_name
            ).rglob("*.m4b")
            if path.is_file()
        }

        async def edit_progress(text: str) -> None:
            nonlocal progress_text, progress_message_id
            if not progress_updates_enabled:
                return
            if progress_message_id is None or text == progress_text:
                return
            recipients = []
            seen_recipients = set()
            if progress_message_id is not None:
                recipients.append((user_id, int(progress_message_id)))
                seen_recipients.add((user_id, int(progress_message_id)))
            for subscriber in database.get_job_subscribers(job_id):
                subscriber_message_id = subscriber["progress_message_id"]
                if subscriber_message_id is not None:
                    recipient = (
                        int(subscriber["user_id"]),
                        int(subscriber_message_id),
                    )
                    if recipient not in seen_recipients:
                        recipients.append(recipient)
                        seen_recipients.add(recipient)
            for recipient_user_id, recipient_message_id in recipients:
                try:
                    await bot.edit_message_text(
                        chat_id=recipient_user_id,
                        message_id=recipient_message_id,
                        text=text,
                    )
                except TelegramBadRequest as exc:
                    error_text = str(exc).lower()
                    if "message is not modified" in error_text:
                        progress_text = text
                        continue
                    if any(
                        marker in error_text
                        for marker in (
                            "message to edit not found",
                            "message_id_invalid",
                            "message can't be edited",
                        )
                    ):
                        try:
                            replacement = await bot.send_message(
                                chat_id=recipient_user_id,
                                text=text,
                            )
                            if recipient_user_id == user_id:
                                progress_message_id = replacement.message_id
                                database.set_progress_message_id(
                                    job_id,
                                    replacement.message_id,
                                )
                            else:
                                database.set_job_subscriber_progress_message_id(
                                    job_id,
                                    recipient_user_id,
                                    replacement.message_id,
                                )
                        except TelegramBadRequest:
                            pass
                    else:
                        logger.warning(
                            "[worker] progress update failed job_id={} user_id={} error={}",
                            job_id,
                            recipient_user_id,
                            exc,
                        )
                progress_text = text

        if progress_message_id is not None:
            progress_text = ""
            await edit_progress(tr_user(user_id, "reading_info"))
        else:
            try:
                progress_message = await bot.send_message(
                    chat_id=user_id,
                    text=progress_text,
                )
                progress_message_id = progress_message.message_id
                database.set_progress_message_id(job_id, progress_message_id)
            except TelegramBadRequest as exc:
                logger.warning(
                    "[worker] progress message create failed job_id={} error={}",
                    job_id,
                    exc,
                )
                progress_message_id = None

        async def heartbeat() -> None:
            nonlocal progress_variant
            while True:
                await asyncio.sleep(15)
                progress_variant = (progress_variant + 1) % 10
                variant_key = f"progress_{progress_variant + 1}"
                variant = tr_user(user_id, variant_key)
                size_text = ""
                candidates = list(
                    (
                        Path(settings.yabook_dir)
                        / settings.yabook_books_dir_name
                    ).rglob("*.m4b")
                )
                if candidates:
                    latest = max(
                        (
                            path
                            for path in candidates
                            if path.is_file()
                            and path.resolve() not in before_files
                        ),
                        key=lambda path: path.stat().st_mtime,
                        default=None,
                    )
                    if latest is not None:
                        size_mb = latest.stat().st_size / 1024 / 1024
                        size_text = "\n" + tr_user(
                            user_id,
                            "downloading_file",
                            size=f"{size_mb:.1f} MB",
                        )
                base = tr_user(user_id, progress_status)
                await edit_progress(
                    f"{base}{progress_extra}{size_text}\n\n{variant}"
                )

        heartbeat_task = asyncio.create_task(heartbeat())
        await edit_progress(progress_text)

        def downloader_progress(
            stage: str = "reading_info",
            data: dict | None = None,
        ) -> None:
            nonlocal progress_status, progress_extra
            data = data or {}
            if stage in {
                "reading_info",
                "downloading_chapters",
                "merging_audiobook",
            }:
                progress_status = stage
            else:
                progress_status = "reading_info"
            text = tr_user(user_id, progress_status)
            progress_extra = ""
            done = data.get("done")
            total = data.get("total")
            if stage == "downloading_chapters" and done is not None and total:
                progress_extra += "\n" + tr_user(
                    user_id,
                    "chapters_downloaded",
                    done=done,
                    total=total,
                )
            downloaded_bytes = data.get("downloaded_bytes")
            if isinstance(downloaded_bytes, (int, float)) and downloaded_bytes > 0:
                progress_extra += "\n" + tr_user(
                    user_id,
                    "download_progress",
                    amount=f"{downloaded_bytes / 1024 / 1024:.1f} MB",
                )
            eta_seconds = data.get("eta_seconds")
            if isinstance(eta_seconds, (int, float)) and eta_seconds >= 0:
                eta = int(round(eta_seconds))
                eta_text = f"{eta // 60}:{eta % 60:02d}" if eta >= 60 else f"{eta}s"
                progress_extra += "\n" + tr_user(
                    user_id,
                    "download_eta",
                    eta=eta_text,
                )
            text += progress_extra
            asyncio.run_coroutine_threadsafe(edit_progress(text), loop)

        def metadata_progress(metadata: dict) -> None:
            nonlocal progress_title
            title = str(metadata.get("title") or "").strip()
            author = str(metadata.get("author") or "").strip()
            publisher = str(metadata.get("publisher") or "").strip()
            narrator = str(metadata.get("narrator") or "").strip()
            if title:
                progress_title = title
            if title:
                text = tr_user(
                    user_id,
                    "metadata_ready_details",
                    title=title,
                    author=author or tr_user(user_id, "unknown_value"),
                    publisher=publisher or tr_user(user_id, "unknown_value"),
                    narrator=narrator or tr_user(user_id, "unknown_value"),
                )
                asyncio.run_coroutine_threadsafe(edit_progress(text), loop)

        def downloader_event(event: dict) -> None:
            nonlocal progress_status, progress_extra
            event_name = str(event.get("event") or "")
            if event_name == "merge_started":
                progress_status = "merging_audiobook"
                progress_extra = ""
                asyncio.run_coroutine_threadsafe(
                    edit_progress(tr_user(user_id, "merging_audiobook")),
                    loop,
                )
            elif event_name == "chapter_retry":
                chapter = str(event.get("chapter") or "").strip()
                attempt = event.get("attempt")
                if chapter:
                    text = tr_user(
                        user_id,
                        "chapter_retry",
                        chapter=chapter,
                        attempt=attempt if isinstance(attempt, int) else "",
                    )
                    asyncio.run_coroutine_threadsafe(edit_progress(text), loop)
            elif event_name == "chapter_failed":
                chapter = str(event.get("chapter") or "").strip()
                if chapter:
                    text = tr_user(
                        user_id,
                        "chapter_failed",
                        chapter=chapter,
                    )
                    asyncio.run_coroutine_threadsafe(edit_progress(text), loop)

        try:
            try:
                metadata = await YabookMetadataService().get_metadata(job_url)
                if metadata:
                    metadata_progress(metadata)
            except Exception as exc:
                logger.warning(
                    "[worker] metadata lookup failed job_id={} error={}",
                    job_id,
                    exc,
                )

            download_result = await asyncio.to_thread(
                YabookDownloadService().download_book,
                str(job["parameter_url"] or job["url"]),
                downloader_progress,
                metadata_progress,
                downloader_event,
            )
            audiobook_path = download_result.file_path
            if not database.mark_completed(int(job["id"]), str(audiobook_path)):
                logger.warning(
                    "[worker] job was cancelled while downloading; file={} job_id={}",
                    audiobook_path,
                    job["id"],
                )
                progress_updates_enabled = False
                heartbeat_task.cancel()
                return
            progress_updates_enabled = False
            progress_code = download_result.progress_code
            if progress_code in {
                "downloading_chapters",
                "merging_audiobook",
                "reading_info",
            }:
                progress_status = str(progress_code)
            file_size = audiobook_path.stat().st_size
            logger.info(
                "[timing] stage=yabook_download "
                "duration_ms={:.0f} job_id={} user_id={} "
                "file={} size_bytes={} size_mb={:.1f} result=success",
                (time.perf_counter() - job_started) * 1000,
                job["id"],
                job["user_id"],
                audiobook_path,
                file_size,
                file_size / 1024 / 1024,
            )

            download_url = build_download_url(audiobook_path)
            language = database.get_user_language(int(job["user_id"])) or "en"
            retention_text = format_retention(
                language,
                settings.file_retention_seconds,
                tr_user,
            )

            database.set_job_metadata(
                job_id,
                title=download_result.title,
                author=download_result.author,
                rating=download_result.rating,
                description=download_result.description,
                cover_url=download_result.cover_url,
                series=download_result.series,
                publisher=download_result.publisher,
                isbn=download_result.isbn,
                genres=download_result.genres,
                year=download_result.year,
                duration=download_result.duration,
                narrator=download_result.narrator,
                reviews=download_result.reviews,
                metadata=download_result.metadata,
            )
            database.save_download_url(
                download_url=str(job["url"]),
                slug=str(job["slug"]) if job["slug"] else None,
                file_path=str(audiobook_path),
                public_url=download_url,
                retention_seconds=settings.file_retention_seconds,
                last_user_id=int(job["user_id"]),
            )
            final_text = tr_user(
                int(job["user_id"]),
                "download_link_ready",
                url=download_url,
                retention=retention_text,
            )
            if progress_message_id is not None:
                delivery_started = time.perf_counter()
                try:
                    await bot.delete_message(
                        chat_id=int(job["user_id"]),
                        message_id=int(progress_message_id),
                    )
                except TelegramBadRequest:
                    pass
                try:
                    await bot.send_message(
                        chat_id=int(job["user_id"]),
                        text=final_text,
                        disable_web_page_preview=True,
                    )
                except TelegramBadRequest:
                    pass
                for subscriber in database.get_job_subscribers(job_id):
                    subscriber_user_id = int(subscriber["user_id"])
                    subscriber_message_id = subscriber["progress_message_id"]
                    if subscriber_user_id == int(job["user_id"]):
                        continue
                    try:
                        if subscriber_message_id is not None:
                            await bot.delete_message(
                                chat_id=subscriber_user_id,
                                message_id=int(subscriber_message_id),
                            )
                    except TelegramBadRequest:
                        pass
                    try:
                        await bot.send_message(
                            chat_id=subscriber_user_id,
                            text=final_text,
                            disable_web_page_preview=True,
                        )
                    except TelegramBadRequest:
                        pass
                logger.info(
                    "[timing] stage=telegram_delivery "
                    "duration_ms={:.0f} job_id={} user_id={} method=download_link result=success",
                    (time.perf_counter() - delivery_started) * 1000,
                    job["id"],
                    job["user_id"],
                )
            else:
                await bot.send_message(
                    chat_id=int(job["user_id"]),
                    text=final_text,
                    disable_web_page_preview=True,
                )
            logger.info(
                "[worker] download link delivered job_id={} user_id={} file={} url={} retention_seconds={}",
                job["id"],
                job["user_id"],
                audiobook_path,
                download_url,
                settings.file_retention_seconds,
            )
            logger.info(
                "[timing] stage=job_total duration_ms={:.0f} "
                "job_id={} user_id={} result=success",
                (time.perf_counter() - job_started) * 1000,
                job["id"],
                job["user_id"],
            )
            logger.info(
                "[worker] job success for {} in {:.0f} ms",
                job["user_id"],
                (time.perf_counter() - job_started) * 1000,
            )
        except Exception as exc:
            progress_updates_enabled = False
            downloader_error_code = (
                exc.error_code
                if isinstance(exc, DownloaderServiceError)
                else "unexpected_error"
            )
            logger.exception(
                "[worker] job failed job_id={} user_id={} error_code={} error={}",
                job["id"],
                job["user_id"],
                downloader_error_code,
                exc,
            )
            if isinstance(exc, DownloaderLinkRecognitionError):
                database.mark_virtual_storyteller(job_id)
                try:
                    virtual_text = tr_user(
                        user_id,
                        "virtual_narrator",
                    )
                    if progress_message_id is not None:
                        try:
                            await bot.edit_message_text(
                                chat_id=user_id,
                                message_id=int(progress_message_id),
                                text=virtual_text,
                            )
                        except TelegramBadRequest:
                            await bot.send_message(
                                chat_id=user_id,
                                text=virtual_text,
                            )
                    else:
                        await bot.send_message(
                            chat_id=user_id,
                            text=virtual_text,
                        )
                except Exception:
                    logger.exception(
                        "Could not notify user {} about virtual narrator",
                        user_id,
                    )
                logger.info(
                    "[timing] stage=job_total duration_ms={:.0f} "
                    "job_id={} user_id={} result=virtual_storyteller",
                    (time.perf_counter() - job_started) * 1000,
                    job_id,
                    user_id,
                )
                heartbeat_task.cancel()
                await asyncio.gather(heartbeat_task, return_exceptions=True)
                continue
            if audiobook_path is not None:
                database.mark_delivery_failed(
                    int(job["id"]),
                    str(exc),
                    str(audiobook_path),
                )
            else:
                database.mark_failed(int(job["id"]), str(exc))
            try:
                failed_title = str(job["title"] or "").strip()
                if not failed_title:
                    failed_title = str(download_result.title or "").strip() if download_result else ""
                if not failed_title:
                    failed_title = progress_title
                failed_text = tr_user(int(job["user_id"]), "failed_download")
                if failed_title:
                    failed_text = f"{failed_text}\n\n• {failed_title}"
                if progress_message_id is not None:
                    try:
                        await bot.delete_message(
                            chat_id=int(job["user_id"]),
                            message_id=int(progress_message_id),
                        )
                    except TelegramBadRequest:
                        pass
                    try:
                        await bot.send_message(
                            chat_id=int(job["user_id"]),
                            text=failed_text,
                        )
                    except TelegramBadRequest:
                        pass
                else:
                    await bot.send_message(
                        chat_id=int(job["user_id"]),
                        text=failed_text,
                    )
                for subscriber in database.get_job_subscribers(job_id):
                    subscriber_user_id = int(subscriber["user_id"])
                    subscriber_message_id = subscriber["progress_message_id"]
                    if subscriber_user_id == int(job["user_id"]):
                        continue
                    if subscriber_message_id is not None:
                        try:
                            await bot.delete_message(
                                chat_id=subscriber_user_id,
                                message_id=int(subscriber_message_id),
                            )
                        except TelegramBadRequest:
                            pass
                    try:
                        await bot.send_message(
                            chat_id=subscriber_user_id,
                            text=failed_text,
                        )
                    except TelegramBadRequest:
                        pass
            except Exception:
                logger.exception("Could not notify user {}", job["user_id"])
            logger.info(
                "[timing] stage=job_total duration_ms={:.0f} "
                "job_id={} user_id={} result=failed",
                (time.perf_counter() - job_started) * 1000,
                job["id"],
                job["user_id"],
            )
            logger.info(
                "[worker] job failed for {}",
                job["user_id"],
            )

        heartbeat_task.cancel()
        await asyncio.gather(heartbeat_task, return_exceptions=True)



async def download_worker(bot: Bot, database: Database) -> None:
    while True:
        try:
            await _download_worker_loop(bot, database)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            reset_count = database.reset_processing_jobs(
                settings.worker_max_attempts,
            )
            logger.exception(
                "[worker] unexpected worker error; reset {} processing jobs and restart: {}",
                reset_count,
                exc,
            )
            await asyncio.sleep(5)


async def _retention_worker_loop(database: Database) -> None:
    while True:
        for row in database.get_expired_download_urls():
            file_path = Path(str(row["file_path"]))
            try:
                file_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.exception("Could not remove expired file {}: {}", file_path, exc)
                continue
            database.remove_download_url_by_file(str(file_path))
        for row in database.files_to_expire(settings.file_retention_seconds):
            file_path = Path(str(row["file_path"]))
            try:
                file_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.exception("Could not remove failed download file {}: {}", file_path, exc)
                continue
            database.mark_expired(int(row["id"]))
        await asyncio.sleep(60)


async def retention_worker(database: Database) -> None:
    while True:
        try:
            await _retention_worker_loop(database)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception(
                "[retention-worker] unexpected error; restarting: {}",
                exc,
            )
            await asyncio.sleep(5)
