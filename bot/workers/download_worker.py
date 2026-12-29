import asyncio
import time

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from loguru import logger

from bot.config.settings import settings
from bot.db.db import Database
from bot.i18n.helpers import tr_user
from bot.services.download_result import DownloadResult
from bot.services.yabooks_client import YabooksApiClient, YabooksApiError
from bot.utils.yandex_url import content_type_for_url


def _format_bytes(value: object) -> str:
    if not isinstance(value, (int, float)) or value < 0:
        return "?"
    if value >= 1024 * 1024:
        return f"{value / 1024 / 1024:.1f} MB"
    if value >= 1024:
        return f"{value / 1024:.1f} KB"
    return f"{int(value)} B"


def _format_elapsed(value: object) -> str:
    if not isinstance(value, (int, float)) or value < 0:
        return "?"
    seconds = int(round(value))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


async def _download_worker_loop(
    bot: Bot,
    database: Database,
    yabooks_client: YabooksApiClient,
) -> None:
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
        progress_message_id = job["progress_message_id"]
        progress_text = tr_user(int(job["user_id"]), "reading_info")
        loop = asyncio.get_running_loop()
        progress_variant = 0
        progress_status = "reading_info"
        progress_title = ""
        progress_extra = ""
        progress_updates_enabled = True
        last_progress_at = 0.0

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

        async def replace_queue_with_download_started() -> None:
            nonlocal progress_message_id, progress_text

            recipients = [(user_id, progress_message_id)]
            seen_recipients = {int(user_id)}
            for subscriber in database.get_job_subscribers(job_id):
                subscriber_user_id = int(subscriber["user_id"])
                if subscriber_user_id in seen_recipients:
                    continue
                seen_recipients.add(subscriber_user_id)
                recipients.append(
                    (
                        subscriber_user_id,
                        subscriber["progress_message_id"],
                    )
                )

            for recipient_user_id, queue_message_id in recipients:
                if queue_message_id is not None:
                    try:
                        await bot.delete_message(
                            chat_id=recipient_user_id,
                            message_id=int(queue_message_id),
                        )
                    except TelegramBadRequest:
                        pass

                start_text = tr_user(
                    recipient_user_id,
                    "download_started",
                )
                try:
                    replacement = await bot.send_message(
                        chat_id=recipient_user_id,
                        text=start_text,
                    )
                except TelegramBadRequest as exc:
                    logger.warning(
                        "[worker] download start message create failed "
                        "job_id={} user_id={} error={}",
                        job_id,
                        recipient_user_id,
                        exc,
                    )
                    continue

                if recipient_user_id == user_id:
                    progress_message_id = replacement.message_id
                    progress_text = start_text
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

        await replace_queue_with_download_started()
        if progress_message_id is None:
            try:
                progress_message = await bot.send_message(
                    chat_id=user_id,
                    text=tr_user(user_id, "download_started"),
                )
                progress_message_id = progress_message.message_id
                progress_text = tr_user(user_id, "download_started")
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
                base = tr_user(user_id, progress_status)
                await edit_progress(
                    f"{base}{progress_extra}\n\n{variant}"
                )

        heartbeat_task = asyncio.create_task(heartbeat())
        await edit_progress(progress_text)

        def downloader_progress(
            stage: str = "reading_info",
            data: dict | None = None,
        ) -> None:
            nonlocal progress_status, progress_extra, last_progress_at
            data = data or {}
            now = time.monotonic()
            if stage == progress_status and now - last_progress_at < 1.7:
                return
            last_progress_at = now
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
            elif event_name == "merge_progress":
                progress_status = "merging_audiobook"
                phase = str(event.get("phase") or "")
                if phase == "probe_durations":
                    done = event.get("completed")
                    total = event.get("total")
                    elapsed = event.get("elapsed_seconds")
                    progress_extra = "\n" + tr_user(
                        user_id,
                        "probe_durations_progress",
                        done=done if isinstance(done, int) else 0,
                        total=total if isinstance(total, int) else 0,
                        elapsed=_format_elapsed(elapsed),
                    )
                else:
                    percent = event.get("percent")
                    size_bytes = event.get("output_size_bytes")
                    elapsed = event.get("elapsed_seconds")
                    progress_extra = "\n" + tr_user(
                        user_id,
                        "merge_progress",
                        percent=(
                            f"{float(percent):.1f}"
                            if isinstance(percent, (int, float))
                            else "?"
                        ),
                        size=_format_bytes(size_bytes),
                        elapsed=_format_elapsed(elapsed),
                    )
                asyncio.run_coroutine_threadsafe(
                    edit_progress(
                        tr_user(user_id, "merging_audiobook") + progress_extra
                    ),
                    loop,
                )
            elif event_name == "merge_completed":
                size_bytes = event.get("size_bytes")
                progress_extra = "\n" + tr_user(
                    user_id,
                    "merge_completed",
                    size=_format_bytes(size_bytes),
                )
                asyncio.run_coroutine_threadsafe(
                    edit_progress(
                        tr_user(user_id, "merging_audiobook") + progress_extra
                    ),
                    loop,
                )
            elif event_name == "chapter_speed":
                speed = event.get("average_bytes_per_second")
                if not isinstance(speed, (int, float)):
                    speed = event.get("bytes_per_second")
                if isinstance(speed, (int, float)):
                    progress_extra = "\n" + tr_user(
                        user_id,
                        "chapter_speed",
                        speed=_format_bytes(speed) + "/s",
                    )
                    asyncio.run_coroutine_threadsafe(
                        edit_progress(
                            tr_user(user_id, progress_status) + progress_extra
                        ),
                        loop,
                    )
            elif event_name == "storage_uploading":
                progress_status = "storage_uploading"
                progress_extra = ""
                asyncio.run_coroutine_threadsafe(
                    edit_progress(tr_user(user_id, "storage_uploading")),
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

        download_completed = False
        try:
            language = database.get_user_language(user_id) or "en"
            download_result = await yabooks_client.download_book(
                str(job["parameter_url"] or job["url"]),
                language,
                task_id=(
                    str(job["remote_task_id"])
                    if job["remote_task_id"]
                    else None
                ),
                task_id_callback=lambda task_id: database.set_remote_task_id(
                    job_id,
                    task_id,
                ),
                progress_callback=downloader_progress,
                metadata_callback=metadata_progress,
                event_callback=downloader_event,
            )
            download_url = download_result.download_url
            if not download_url:
                raise YabooksApiError(
                    "Downloader completed without a usable download link.",
                    error_code="result_missing",
                )
            if not database.mark_completed(
                int(job["id"]),
                None,
            ):
                logger.warning(
                    "[worker] job was cancelled while downloading; job_id={}",
                    job["id"],
                )
                progress_updates_enabled = False
                heartbeat_task.cancel()
                return
            download_completed = True
            progress_updates_enabled = False
            progress_code = download_result.progress_code
            if progress_code in {
                "downloading_chapters",
                "merging_audiobook",
                "reading_info",
            }:
                progress_status = str(progress_code)
            logger.info(
                "[timing] stage=yabook_download "
                "duration_ms={:.0f} job_id={} user_id={} result=success",
                (time.perf_counter() - job_started) * 1000,
                job["id"],
                job["user_id"],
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
            library_object_id = str(download_result.object_id or "").strip()
            job_slug = str(job["slug"] or "").strip()
            if library_object_id and job_slug:
                library_content_type = content_type_for_url(
                    str(job["parameter_url"] or job["url"])
                )
                if library_content_type is not None:
                    database.upsert_library_index(
                        job_slug,
                        library_content_type,
                        library_object_id,
                    )
            title = str(download_result.title or "").strip()
            author = str(download_result.author or "").strip()
            if author and title:
                book_label = f" «{author} • {title}»"
            elif title:
                book_label = f" «{title}»"
            elif author:
                book_label = f" «{author}»"
            else:
                book_label = ""
            final_text = tr_user(
                int(job["user_id"]),
                "download_link_ready",
                url=download_url,
                book_label=book_label,
            )
            if progress_message_id is not None:
                delivery_started = time.perf_counter()
                try:
                    await bot.delete_message(
                        chat_id=int(job["user_id"]),
                        message_id=int(progress_message_id),
                    )
                except TelegramAPIError as exc:
                    logger.warning(
                        "[worker] could not delete owner progress message "
                        "job_id={} user_id={} error={}",
                        job["id"],
                        job["user_id"],
                        exc,
                    )
                try:
                    await bot.send_message(
                        chat_id=int(job["user_id"]),
                        text=final_text,
                        disable_web_page_preview=True,
                    )
                except TelegramAPIError as exc:
                    logger.warning(
                        "[worker] could not deliver link to owner "
                        "job_id={} user_id={} error={}",
                        job["id"],
                        job["user_id"],
                        exc,
                    )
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
                    except TelegramAPIError as exc:
                        logger.warning(
                            "[worker] could not delete subscriber progress message "
                            "job_id={} user_id={} error={}",
                            job["id"],
                            subscriber_user_id,
                            exc,
                        )
                    try:
                        await bot.send_message(
                            chat_id=subscriber_user_id,
                            text=tr_user(
                                subscriber_user_id,
                                "download_link_ready",
                                url=download_url,
                                book_label=book_label,
                            ),
                            disable_web_page_preview=True,
                        )
                    except TelegramAPIError as exc:
                        logger.warning(
                            "[worker] could not deliver link to subscriber "
                            "job_id={} user_id={} error={}",
                            job["id"],
                            subscriber_user_id,
                            exc,
                        )
                logger.info(
                    "[timing] stage=telegram_delivery "
                    "duration_ms={:.0f} job_id={} user_id={} method=download_link result=success",
                    (time.perf_counter() - delivery_started) * 1000,
                    job["id"],
                    job["user_id"],
                )
            else:
                try:
                    await bot.send_message(
                        chat_id=int(job["user_id"]),
                        text=final_text,
                        disable_web_page_preview=True,
                    )
                except TelegramAPIError as exc:
                    logger.warning(
                        "[worker] could not deliver link to owner "
                        "job_id={} user_id={} error={}",
                        job["id"],
                        job["user_id"],
                        exc,
                    )
            logger.info(
                "[worker] download link delivered job_id={} user_id={}",
                job["id"],
                job["user_id"],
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
            if download_completed:
                logger.warning(
                    "[worker] post-completion delivery error ignored "
                    "job_id={} user_id={} error={}",
                    job["id"],
                    job["user_id"],
                    exc,
                )
                heartbeat_task.cancel()
                await asyncio.gather(heartbeat_task, return_exceptions=True)
                return
            downloader_error_code = exc.error_code if isinstance(exc, YabooksApiError) else "unexpected_error"
            logger.exception(
                "[worker] job failed job_id={} user_id={} error_code={} error={}",
                job["id"],
                job["user_id"],
                downloader_error_code,
                exc,
            )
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
                    except TelegramAPIError as exc:
                        logger.warning(
                            "[worker] could not delete owner failure progress "
                            "job_id={} user_id={} error={}",
                            job["id"],
                            job["user_id"],
                            exc,
                        )
                    try:
                        await bot.send_message(
                            chat_id=int(job["user_id"]),
                            text=failed_text,
                        )
                    except TelegramAPIError as exc:
                        logger.warning(
                            "[worker] could not deliver failure to owner "
                            "job_id={} user_id={} error={}",
                            job["id"],
                            job["user_id"],
                            exc,
                        )
                else:
                    try:
                        await bot.send_message(
                            chat_id=int(job["user_id"]),
                            text=failed_text,
                        )
                    except TelegramAPIError as exc:
                        logger.warning(
                            "[worker] could not deliver failure to owner "
                            "job_id={} user_id={} error={}",
                            job["id"],
                            job["user_id"],
                            exc,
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
                        except TelegramAPIError as exc:
                            logger.warning(
                                "[worker] could not delete subscriber failure progress "
                                "job_id={} user_id={} error={}",
                                job["id"],
                                subscriber_user_id,
                                exc,
                            )
                    try:
                        await bot.send_message(
                            chat_id=subscriber_user_id,
                            text=failed_text,
                        )
                    except TelegramAPIError as exc:
                        logger.warning(
                            "[worker] could not deliver failure to subscriber "
                            "job_id={} user_id={} error={}",
                            job["id"],
                            subscriber_user_id,
                            exc,
                        )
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



async def download_worker(
    bot: Bot,
    database: Database,
    yabooks_client: YabooksApiClient,
) -> None:
    while True:
        try:
            await _download_worker_loop(bot, database, yabooks_client)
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
