import re
import time
import random
from datetime import datetime
from html import escape
from urllib.parse import urlparse

from aiogram import F, Router
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from loguru import logger

from bot.config.settings import settings
from bot.db.db import Database
from bot.i18n.helpers import tr_user
from bot.keyboards.main import (
    donate_keyboard,
    is_admin,
    language_keyboard,
    main_keyboard,
)
from bot.utils.yandex_url import (
    add_parameter_to_url,
    canonicalize_yandex_url,
    extract_url_parameters,
    check_audio_url,
    build_download_url_candidate,
    extract_yandex_slug,
)
from bot.utils.formatting import format_duration
from bot.utils.access import is_allowed_user
from bot.admin.stats import (
    build_admin_stats_text,
    build_downloads_stats_text,
    build_system_info_text,
    build_users_stats_text,
)
from bot.utils.files import list_m4b_files
from bot.services.download import YabookDownloadService

router = Router(name="messages")

URL_PATTERN = re.compile(r"https?://[^\s]+")
database: Database | None = None
admin_modes: set[int] = set()


def configure_database(db: Database) -> None:
    global database
    database = db


def send_queue_full_message(database: Database, user_id: int) -> str:
    reset_seconds = database.get_recent_limit_reset_seconds(user_id, 86400)
    language = database.get_user_language(user_id) or "en"
    reset_text = format_duration(language, reset_seconds, tr_user)
    return tr_user(
        user_id,
        "queue_full",
        reset_in=reset_text,
    )


def extract_yandex_books_url(text: str) -> str | None:
    for match in URL_PATTERN.findall(text):
        url = match.rstrip(".,!?;:)]")
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        path = parsed.path.rstrip("/")
        if (
            hostname == "books.yandex.ru"
            or hostname.endswith(".books.yandex.ru")
        ) and (
            path.startswith("/audiobooks/")
            or path.startswith("/audio/")
            or path.startswith("/books/")
        ):
            return url
    return None


@router.message(F.text)
async def handle_text(message: Message) -> None:
    if message.from_user is None:
        return
    if message.chat.type != "private":
        return

    user_id = message.from_user.id
    logger.info(
        "[message] received user_id={} kind=telegram_message text_length={}",
        user_id,
        len(message.text or ""),
    )
    if not is_allowed_user(user_id):
        await message.answer(tr_user(user_id, "access_denied"))
        return

    language_text = tr_user(user_id, "btn_language")
    help_text = tr_user(user_id, "btn_help")
    donate_text = tr_user(user_id, "btn_donate")
    plan_text = tr_user(user_id, "btn_plan")
    user_downloads_text = tr_user(user_id, "btn_user_downloads")
    admin_mode_text = tr_user(user_id, "btn_admin_mode")
    user_mode_text = tr_user(user_id, "btn_user_mode")
    stats_text = tr_user(user_id, "btn_stats")
    users_text = tr_user(user_id, "btn_users")
    downloads_text = tr_user(user_id, "btn_downloads")
    system_status_text = tr_user(user_id, "btn_system_status")
    files_text = tr_user(user_id, "btn_files")
    reset_queue_text = tr_user(user_id, "btn_reset_queue")
    text = (message.text or "").strip()

    if is_admin(user_id) and text == admin_mode_text:
        admin_modes.add(user_id)
        await message.answer(
            tr_user(user_id, "admin_mode_enabled"),
            reply_markup=main_keyboard(user_id, admin_mode=True),
        )
        return
    if is_admin(user_id) and text == user_mode_text:
        admin_modes.discard(user_id)
        await message.answer(
            tr_user(user_id, "user_mode_enabled"),
            reply_markup=main_keyboard(user_id),
        )
        return
    if is_admin(user_id) and text == reset_queue_text:
        if database is None:
            await message.answer(tr_user(user_id, "internal_error"))
            return
        reset_count = database.reset_queue()
        try:
            await YabookDownloadService().cancel_downloads()
        except Exception as exc:
            logger.warning(
                "[queue-reset] downloader cancellation failed error={}",
                exc,
            )
        await message.answer(
            tr_user(user_id, "queue_reset", count=reset_count),
            reply_markup=main_keyboard(user_id, admin_mode=True),
        )
        return
    if is_admin(user_id) and text in {
        stats_text,
        users_text,
        downloads_text,
        system_status_text,
        files_text,
    }:
        if database is None:
            await message.answer(tr_user(user_id, "internal_error"))
            return
        language = database.get_user_language(user_id) or "en"
        if text == stats_text:
            report = build_admin_stats_text(database, language)
        elif text == users_text:
            if message.bot is not None:
                for missing_user_id in database.get_users_missing_profile():
                    try:
                        chat = await message.bot.get_chat(missing_user_id)
                        database.update_user_profile(
                            missing_user_id,
                            first_name=getattr(chat, "first_name", None),
                            last_name=getattr(chat, "last_name", None),
                            username=getattr(chat, "username", None),
                        )
                    except Exception as exc:
                        logger.warning(
                            "[profile-sync] unavailable user_id={} error={}",
                            missing_user_id,
                            exc,
                        )
            report = build_users_stats_text(database, language)
        elif text == downloads_text:
            report = build_downloads_stats_text(database, language)
        elif text == files_text:
            files = list_m4b_files(limit=20)
            if not files:
                report = tr_user(user_id, "files_empty")
                keyboard = None
            else:
                lines = [tr_user(user_id, "files_title")]
                table_rows = [tr_user(user_id, "files_table_header")]
                keyboard_rows: list[list[InlineKeyboardButton]] = []
                for index, item in enumerate(files, start=1):
                    created = datetime.fromtimestamp(
                        item["created_at"],
                    ).strftime("%Y-%m-%d %H:%M")
                    relative = escape(str(item["relative_path"]))
                    table_rows.append(f"{index}. {relative} - {created}")
                    keyboard_rows.append([
                        InlineKeyboardButton(
                            text=f"🔗 {tr_user(user_id, 'file_get_link')} {index}",
                            url=item["signed_url"],
                        ),
                        InlineKeyboardButton(
                            text=f"🗑 {tr_user(user_id, 'file_delete_disk')} {index}",
                            callback_data=f"file_delete_request:{index}",
                        ),
                    ])
                lines.append("<pre>")
                lines.extend(table_rows)
                lines.append("</pre>")
                report = "\n".join(lines)
                keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)
        else:
            report = build_system_info_text()
        await message.answer(
            report,
            parse_mode="HTML",
            reply_markup=(
                keyboard
                if text == files_text and "keyboard" in locals() and keyboard is not None
                else main_keyboard(user_id, admin_mode=True)
            ),
        )
        return

    if text == language_text:
        logger.info("[telegram-menu] language request user_id={}", user_id)
        await message.answer(
            tr_user(user_id, "start_choose_language"),
            reply_markup=language_keyboard(),
        )
        return
    if text == help_text:
        logger.info("[telegram-menu] help request user_id={}", user_id)
        await message.answer(
            tr_user(user_id, "help_text"),
            parse_mode="HTML",
        )
        return
    if text == donate_text:
        logger.info("[telegram-menu] donate request user_id={}", user_id)
        await message.answer(
            tr_user(user_id, "donate_prompt"),
            reply_markup=donate_keyboard(user_id),
        )
        return

    if text == plan_text:
        if database is None:
            await message.answer(tr_user(user_id, "internal_error"))
            return
        used = database.count_recent_jobs(user_id, 86400)
        limit = settings.daily_download_limit
        reset_seconds = database.get_recent_limit_reset_seconds(user_id, 86400)
        language = database.get_user_language(user_id) or "en"
        reset_text = format_duration(
            language,
            reset_seconds,
            tr_user,
        )
        plan_name = tr_user(user_id, "plan_info_name")
        reset_line = (
            tr_user(
                user_id,
                "plan_reset_line",
                reset_in=reset_text,
            )
            if reset_seconds > 0
            else ""
        )
        text_answer = tr_user(
            user_id,
            "plan_info",
            plan_name=plan_name,
            limit=limit,
            used=used,
            reset_line=reset_line,
        )
        if used >= limit:
            text_answer += tr_user(user_id, "plan_limit_reached")
        await message.answer(
            text_answer,
            parse_mode="HTML",
        )
        return

    if text == user_downloads_text:
        if database is None:
            await message.answer(tr_user(user_id, "internal_error"))
            return

        recent = database.get_user_downloads_last_24h(user_id)
        queued = database.get_user_queue(user_id)
        lines = [
            tr_user(user_id, "user_downloads_title"),
            "",
            tr_user(user_id, "downloads_last_24h"),
        ]

        if not recent:
            lines.append(tr_user(user_id, "downloads_empty"))
        else:
            for row in recent:
                title = str(row["title"] or row["slug"] or "Unknown")
                status_key = f"download_status_{str(row['status'])}"
                status = tr_user(user_id, status_key)
                metadata = []
                author = str(row["author"] or "").strip()
                rating = str(row["rating"] or "").strip()
                if author:
                    metadata.append(author)
                if rating:
                    metadata.append(f"★ {rating}")
                series = str(row["series"] or "").strip()
                publisher = str(row["publisher"] or "").strip()
                year = str(row["year"] or "").strip()
                duration = str(row["duration"] or "").strip()
                narrator = str(row["narrator"] or "").strip()
                isbn = str(row["isbn"] or "").strip()
                genres = str(row["genres"] or "").strip()
                for extra in (series, publisher, year, duration, narrator, isbn, genres):
                    if extra:
                        metadata.append(extra)
                suffix = f" ({', '.join(metadata)})" if metadata else ""
                line = f"• <b>{escape(title)}</b>{escape(suffix)} — <b>{escape(status)}</b>"
                cover_url = str(row["cover_url"] or "").strip()
                if cover_url:
                    line += (
                        f'\n  <a href="{escape(cover_url, quote=True)}">'
                        f'{escape(tr_user(user_id, "cover_label"))}</a>'
                    )
                description = str(row["description"] or "").strip()
                if description:
                    line += f"\n  <i>{escape(description[:300])}</i>"
                lines.append(line)

        lines.extend([
            "",
            tr_user(user_id, "downloads_queue"),
        ])
        if not queued:
            lines.append(tr_user(user_id, "downloads_queue_empty"))
        else:
            for index, row in enumerate(queued, start=1):
                title = str(row["title"] or row["slug"] or "Unknown")
                status_key = f"download_status_{str(row['status'])}"
                status = tr_user(user_id, status_key)
                wait_seconds = max(
                    0,
                    int(float(row["available_at"]) - time.time()),
                )
                wait_text = format_duration(
                    database.get_user_language(user_id) or "en",
                    wait_seconds,
                    tr_user,
                )
                lines.append(
                    f"{index}. <b>{escape(title)}</b> — "
                    f"<b>{escape(status)}</b>, "
                    f"<b>{escape(wait_text)}</b>"
                )

        await message.answer(
            "\n".join(lines),
            parse_mode="HTML",
        )
        return

    url = extract_yandex_books_url(message.text or "")
    if url is None:
        logger.warning("[message] received user_id={} kind=unsupported_link", user_id)
        await message.answer(tr_user(user_id, "unsupported_platform"))
        return
    logger.info(
        "[message] received user_id={} kind=download_request url={}",
        user_id,
        url,
    )

    if database is None:
        await message.answer(tr_user(user_id, "failed_download"))
        return

    user_id = message.from_user.id
    canonical_url = canonicalize_yandex_url(url)
    original_url = canonical_url
    candidate_url, source_kind = build_download_url_candidate(canonical_url)

    initial_progress = await message.answer(
        tr_user(user_id, "reading_info")
    )

    if source_kind == "audiobooks":
        audiobooks_available, audiobooks_status, audiobooks_final = await check_audio_url(candidate_url)
        logger.info(
            "[audio-check] /audiobooks result user_id={} url={} status={} final_url={}",
            user_id,
            candidate_url,
            audiobooks_status,
            audiobooks_final,
        )
        if not audiobooks_available:
            logger.warning(
                "[audio-check] unavailable /audiobooks user_id={} url={}",
                user_id,
                candidate_url,
            )
            database.create_unavailable_job(
                user_id=user_id,
                url=original_url,
                parameter_url=url,
                slug=extract_yandex_slug(original_url),
            )
            unavailable_text = tr_user(user_id, "no_audio_available")
            try:
                await initial_progress.edit_text(unavailable_text)
            except Exception:
                await message.answer(unavailable_text)
            return
        available_url = candidate_url
    elif source_kind == "audio":
        audio_available, audio_status, audio_final = await check_audio_url(canonical_url)
        logger.info(
            "[audio-check] /audio result user_id={} url={} status={} final_url={}",
            user_id,
            canonical_url,
            audio_status,
            audio_final,
        )
        if not audio_available:
            logger.warning(
                "[audio-check] unavailable /audio virtual narrator user_id={} url={}",
                user_id,
                canonical_url,
            )
            database.create_unavailable_job(
                user_id=user_id,
                url=original_url,
                parameter_url=url,
                slug=extract_yandex_slug(original_url),
            )
            unavailable_text = tr_user(user_id, "no_audio_available")
            try:
                await initial_progress.edit_text(unavailable_text)
            except Exception:
                await message.answer(unavailable_text)
            return

        audiobooks_available, audiobooks_status, audiobooks_final = await check_audio_url(candidate_url)
        logger.info(
            "[audio-check] /audiobooks result user_id={} url={} status={} final_url={}",
            user_id,
            candidate_url,
            audiobooks_status,
            audiobooks_final,
        )
        if not audiobooks_available:
            logger.info(
                "[audio-check] virtual narrator user_id={} audio_url={} audiobooks_url={}",
                user_id,
                canonical_url,
                candidate_url,
            )
            database.create_unavailable_job(
                user_id=user_id,
                url=original_url,
                parameter_url=url,
                slug=extract_yandex_slug(original_url),
            )
            virtual_text = tr_user(user_id, "virtual_narrator")
            try:
                await initial_progress.edit_text(virtual_text)
            except Exception:
                await message.answer(virtual_text)
            return
        available_url = candidate_url
    else:
        logger.info(
            "[audio-check] /books link rejected user_id={} url={} reason=not_audiobook",
            user_id,
            original_url,
        )
        database.create_not_audiobook_job(
            user_id=user_id,
            url=original_url,
            slug=extract_yandex_slug(original_url),
        )
        not_audiobook_text = tr_user(user_id, "not_audiobook_link")
        try:
            await initial_progress.edit_text(not_audiobook_text)
        except Exception:
            await message.answer(not_audiobook_text)
        return

    if available_url is None:
        logger.warning(
            "[audio-check] unavailable in /audio and /audiobooks user_id={} url={}",
            user_id,
            original_url,
        )
        database.create_unavailable_job(
            user_id=user_id,
            url=original_url,
            parameter_url=url,
            slug=extract_yandex_slug(original_url),
        )
        unavailable_text = tr_user(user_id, "no_audio_available")
        try:
            await initial_progress.edit_text(unavailable_text)
        except Exception:
            await message.answer(unavailable_text)
        return

    canonical_url = available_url
    slug = extract_yandex_slug(canonical_url)
    metadata_title = None
    parameters = extract_url_parameters(url)
    if parameters:
        database.save_download_parameters(parameters)

    recent_jobs = database.count_recent_jobs(user_id, 86400)
    if recent_jobs >= settings.daily_download_limit:
        logger.warning(
            "[queue-limit] user_id={} daily_limit={} recent_jobs={}",
            user_id,
            settings.daily_download_limit,
            recent_jobs,
        )
        limit_text = send_queue_full_message(database, user_id)
        try:
            await initial_progress.edit_text(limit_text, parse_mode="HTML")
        except Exception:
            await message.answer(limit_text, parse_mode="HTML")
        return

    inflight = (
        database.find_inflight_job_by_slug(slug)
        if slug is not None
        else None
    )
    if inflight is not None:
        if int(inflight["user_id"]) == user_id:
            inflight_text = tr_user(user_id, "already_inflight")
            try:
                await initial_progress.edit_text(inflight_text)
            except Exception:
                await message.answer(inflight_text)
            return

        subscriber_message_id = initial_progress.message_id
        database.add_job_subscriber(
            int(inflight["id"]),
            user_id,
            subscriber_message_id,
        )
        return

    active_download = database.get_active_download(
        canonical_url,
        slug=slug,
    )
    if active_download is not None:
        cached_job_id = database.create_cached_job(
            user_id=user_id,
            url=canonical_url,
            slug=slug,
            file_path=str(active_download["file_path"]),
            daily_limit=settings.daily_download_limit,
        )
        if cached_job_id is None:
            limit_text = send_queue_full_message(database, user_id)
            try:
                await initial_progress.edit_text(limit_text, parse_mode="HTML")
            except Exception:
                await message.answer(limit_text, parse_mode="HTML")
            return
        language = database.get_user_language(user_id) or "en"
        remaining_seconds = max(
            0,
            int(float(active_download["expires_at"]) - time.time()),
        )
        hours = remaining_seconds / 3600
        if language == "ru":
            if remaining_seconds < 3600:
                retention = f"{max(1, remaining_seconds // 60)} мин"
            else:
                retention = f"{hours:.1f} ч"
        else:
            if remaining_seconds < 3600:
                retention = f"{max(1, remaining_seconds // 60)} min"
            else:
                retention = f"{hours:.1f} hours"
        link_text = tr_user(
            user_id,
            "download_link_ready",
            url=str(active_download["public_url"]),
            retention=retention,
        )
        try:
            await initial_progress.edit_text(
                link_text,
                disable_web_page_preview=True,
            )
        except Exception:
            await message.answer(
                link_text,
                disable_web_page_preview=True,
            )
        logger.info(
            "[cache] active download returned user_id={} url={} file={}",
            user_id,
            canonical_url,
            active_download["file_path"],
        )
        return

    downloader_url = canonical_url
    if parameters:
        selected_parameter = random.choice(list(parameters.items()))
    else:
        selected_parameter = database.get_random_parameter()

    parameter_target = random.randint(
        settings.min_download_parameter_percent,
        settings.max_download_parameter_percent,
    )
    use_parameter = random.random() * 100 < parameter_target
    if use_parameter and selected_parameter is not None:
        downloader_url = add_parameter_to_url(
            canonical_url,
            selected_parameter[0],
            selected_parameter[1],
        )

    now = time.time()
    last_download_started_at = database.get_last_download_started_at(user_id)
    if last_download_started_at is None:
        available_at = now
    else:
        interval = random.randint(
            max(3600, settings.download_interval_min_seconds),
            max(
                max(3600, settings.download_interval_min_seconds),
                settings.download_interval_max_seconds,
            ),
        )
        available_at = max(now, last_download_started_at + interval)

    job_id = database.create_job_if_allowed(
        user_id,
        canonical_url,
        available_at,
        parameter_url=downloader_url,
        slug=slug,
        daily_limit=settings.daily_download_limit,
        title=metadata_title,
    )
    if job_id is None:
        limit_text = send_queue_full_message(database, user_id)
        try:
            await initial_progress.edit_text(limit_text, parse_mode="HTML")
        except Exception:
            await message.answer(limit_text, parse_mode="HTML")
        return
    logger.info(
        "[parameter-policy] job_id={} canonical_url={} downloader_url={} target_percent={}",
        job_id,
        canonical_url,
        downloader_url,
        parameter_target,
    )
    position, eta_seconds = database.get_queue_eta(job_id)
    hours, remainder = divmod(eta_seconds, 3600)
    minutes = remainder // 60
    delay_apology = (
        tr_user(user_id, "queue_delay_apology")
        if eta_seconds > 3600
        else ""
    )
    logger.info(
        "[queue] job queued job_id={} user_id={} position={} eta_seconds={} url={}",
        job_id,
        user_id,
        position,
        eta_seconds,
        url,
    )
    queue_text = tr_user(
        user_id,
        "queue_position_eta",
        position=position,
        hours=hours,
        minutes=minutes,
        delay_apology=delay_apology,
    )
    try:
        await initial_progress.edit_text(
            queue_text,
            parse_mode="HTML",
        )
        queue_message = initial_progress
    except Exception:
        queue_message = await message.answer(
            queue_text,
            parse_mode="HTML",
        )
    if database is not None:
        database.set_progress_message_id(job_id, queue_message.message_id)