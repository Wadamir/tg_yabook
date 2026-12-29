import re
import time
import random
from html import escape
from urllib.parse import urlparse

from aiogram import F, Router
from aiogram.types import Message
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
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
    check_download_url,
    build_download_url_candidate,
    build_books_url_candidate,
    extract_yandex_slug,
    content_type_for_url,
)
from bot.utils.formatting import format_duration
from bot.utils.access import is_allowed_user, parse_user_ids
from bot.admin.stats import (
    build_admin_stats_text,
    build_downloads_stats_text,
    build_system_info_text,
    build_users_stats_text,
)
from bot.services.yabooks_client import YabooksApiClient, YabooksApiError
from bot.utils.library import build_library_page

router = Router(name="messages")

URL_PATTERN = re.compile(r"https?://[^\s]+")
database: Database | None = None
yabooks_client: YabooksApiClient | None = None
link_request_times: dict[int, float] = {}
LINK_REQUEST_COOLDOWN_SECONDS = 2.0


def configure_database(db: Database, client: YabooksApiClient) -> None:
    global database, yabooks_client
    database = db
    yabooks_client = client


def send_queue_full_message(database: Database, user_id: int) -> str:
    reset_seconds = database.get_recent_limit_reset_seconds(user_id, 86400)
    language = database.get_user_language(user_id) or "en"
    reset_text = format_duration(language, reset_seconds, tr_user)
    return tr_user(
        user_id,
        "queue_full",
        reset_in=reset_text,
    )


async def resolve_library_hit(
    *,
    database: Database,
    client: YabooksApiClient | None,
    user_id: int,
    url: str,
) -> tuple[str, str] | None:
    """Return (object_id, download_url) when the book is already in the library."""
    if client is None:
        return None
    canonical_url = canonicalize_yandex_url(url)
    slug = extract_yandex_slug(canonical_url)
    if not slug:
        return None
    content_type = content_type_for_url(canonical_url)
    object_id = database.get_library_object_id(slug, content_type)
    if not object_id:
        return None
    try:
        payload = await client.get_download_link(object_id)
    except YabooksApiError as exc:
        logger.warning(
            "[library-hit] link failed user_id={} slug={} object_id={} error={}",
            user_id,
            slug,
            object_id,
            exc,
        )
        if "HTTP 404" in str(exc):
            database.drop_library_index_entry(object_id=object_id)
        return None
    download_url = str(payload.get("download_url") or "").strip()
    if not download_url:
        return None
    return object_id, download_url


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
            or path.startswith("/comicbooks/")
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
    text = (message.text or "").strip()
    registration_request_text = tr_user(user_id, "btn_registration_request")
    if not is_allowed_user(user_id) and text != registration_request_text:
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
    reset_queue_text = tr_user(user_id, "btn_reset_queue")
    reset_limits_text = tr_user(user_id, "btn_reset_limits")
    text = (message.text or "").strip()

    registration_request_text = tr_user(user_id, "btn_registration_request")
    if text == registration_request_text:
        if database is None:
            await message.answer(tr_user(user_id, "internal_error"))
            return
        role = database.get_user_role(user_id)
        if role == "pending":
            await message.answer(
                tr_user(user_id, "registration_request_pending"),
                reply_markup=main_keyboard(user_id),
            )
            return
        if role in {"newbie"}:
            database.set_user_role(user_id, "pending")
            name = " ".join(
                part
                for part in (
                    message.from_user.first_name,
                    message.from_user.last_name,
                )
                if part
            ) or "—"
            username = (
                f"@{message.from_user.username}"
                if message.from_user.username
                else "—"
            )
            for admin_id in parse_user_ids(settings.bot_admin_id):
                bot = message.bot
                if bot is not None:
                    try:
                        admin_text = tr_user(
                            admin_id,
                            "registration_request_admin",
                            name=name,
                            username=username,
                            target_user_id=user_id,
                        )
                        request_keyboard = InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text=tr_user(
                                            admin_id,
                                            "registration_approve",
                                        ),
                                        callback_data=f"registration_approve:{user_id}",
                                    ),
                                    InlineKeyboardButton(
                                        text=tr_user(
                                            admin_id,
                                            "registration_reject",
                                        ),
                                        callback_data=f"registration_reject:{user_id}",
                                    ),
                                ]
                            ]
                        )
                        await bot.send_message(
                            chat_id=admin_id,
                            text=admin_text,
                            parse_mode="HTML",
                            reply_markup=request_keyboard,
                        )
                    except Exception as exc:
                        logger.warning(
                            "[registration] failed to notify admin_id={} user_id={} error={}",
                            admin_id,
                            user_id,
                            exc,
                        )
        await message.answer(
            tr_user(user_id, "registration_request_sent"),
            reply_markup=main_keyboard(user_id),
        )
        return

    if is_admin(user_id) and text == admin_mode_text:
        await message.answer(
            tr_user(user_id, "admin_mode_enabled"),
            reply_markup=main_keyboard(user_id, admin_mode=True),
        )
        return
    if is_admin(user_id) and text == user_mode_text:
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
        await message.answer(
            tr_user(user_id, "queue_reset", count=reset_count),
            reply_markup=main_keyboard(user_id, admin_mode=True),
        )
        return
    if is_admin(user_id) and text == reset_limits_text:
        if database is None:
            await message.answer(tr_user(user_id, "internal_error"))
            return
        database.reset_all_limits()
        await message.answer(
            tr_user(user_id, "limits_reset"),
            reply_markup=main_keyboard(user_id, admin_mode=True),
        )
        return
    if is_admin(user_id) and text in {
        stats_text,
        users_text,
        downloads_text,
        system_status_text,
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
        else:
            report = build_system_info_text(language)
        await message.answer(
            report,
            parse_mode="HTML",
            reply_markup=main_keyboard(user_id, admin_mode=True),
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
        queue = database.get_user_queue(user_id)
        queued_jobs = [job for job in queue if job["status"] == "queued"]
        processing_jobs = [job for job in queue if job["status"] == "processing"]
        text_answer += tr_user(
            user_id,
            "queue_count_line",
            count=len(queued_jobs),
        )
        if processing_jobs:
            text_answer += tr_user(
                user_id,
                "queue_processing_line",
                status=tr_user(user_id, "queue_processing"),
            )
        elif queued_jobs:
            eta_seconds = max(
                0,
                int(float(queued_jobs[0]["available_at"]) - time.time()),
            )
            if eta_seconds <= 600:
                minutes = max(1, (eta_seconds + 59) // 60)
                eta_text = tr_user(
                    user_id,
                    "queue_less_than_minutes",
                    minutes=minutes,
                )
            else:
                hours, remainder = divmod(eta_seconds, 3600)
                minutes = remainder // 60
                if hours == 0:
                    eta_text = tr_user(
                        user_id,
                        "queue_eta_minutes",
                        minutes=minutes,
                    )
                elif minutes == 0:
                    eta_text = tr_user(
                        user_id,
                        "queue_eta_hours",
                        hours=hours,
                    )
                else:
                    eta_text = tr_user(
                        user_id,
                        "queue_eta_hours_minutes",
                        hours=hours,
                        minutes=minutes,
                    )
            text_answer += tr_user(
                user_id,
                "queue_eta_line",
                eta=eta_text,
            )
        if used >= limit:
            text_answer += tr_user(user_id, "plan_limit_reached")
        await message.answer(
            text_answer,
            parse_mode="HTML",
        )
        return

    if text == user_downloads_text:
        if yabooks_client is None:
            await message.answer(tr_user(user_id, "internal_error"))
            return
        try:
            payload = await yabooks_client.get_library(limit=5, offset=0)
        except YabooksApiError as exc:
            logger.warning("[library] page failed user_id={} error={}", user_id, exc)
            await message.answer(tr_user(user_id, "library_link_error"))
            return
        text, keyboard = build_library_page(user_id, payload, offset=0)
        await message.answer(
            text,
            parse_mode="HTML",
            reply_markup=keyboard,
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

    library_hit = await resolve_library_hit(
        database=database,
        client=yabooks_client,
        user_id=user_id,
        url=url,
    )
    if library_hit is not None:
        object_id, download_url = library_hit
        logger.info(
            "[library-hit] user_id={} url={} object_id={}",
            user_id,
            url,
            object_id,
        )
        await message.answer(
            tr_user(
                user_id,
                "library_hit_link_ready",
                url=escape(download_url),
            ),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
        return

    recent_jobs = database.count_recent_jobs(user_id, 86400)
    if recent_jobs >= settings.daily_download_limit:
        logger.warning(
            "[queue-limit] early user_id={} daily_limit={} recent_jobs={}",
            user_id,
            settings.daily_download_limit,
            recent_jobs,
        )
        limit_text = send_queue_full_message(database, user_id)
        await message.answer(limit_text, parse_mode="HTML")
        return

    now_request = time.time()
    previous_request = link_request_times.get(user_id)
    if (
        previous_request is not None
        and now_request - previous_request < LINK_REQUEST_COOLDOWN_SECONDS
    ):
        await message.answer(tr_user(user_id, "warning_patient"))
        return
    link_request_times[user_id] = now_request

    user_id = message.from_user.id
    canonical_url = canonicalize_yandex_url(url)
    original_url = canonical_url
    candidate_url, source_kind = build_download_url_candidate(canonical_url)

    initial_progress = await message.answer(
        tr_user(user_id, "reading_info")
    )
    try:
        await initial_progress.edit_text(
            tr_user(user_id, "link_received_loading_info"),
            parse_mode="HTML",
        )
    except Exception:
        pass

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
            audio_available = False

        books_url = build_books_url_candidate(canonical_url)
        books_available = False
        if books_url is not None:
            books_available, books_status, books_final = await check_download_url(books_url)
            logger.info(
                "[books-check] /books result user_id={} url={} status={} final_url={}",
                user_id,
                books_url,
                books_status,
                books_final,
            )

        if not audio_available:
            if books_available and books_url is not None:
                slug = extract_yandex_slug(books_url)
                text = tr_user(user_id, "normal_download_available")
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(
                        text=tr_user(user_id, "normal_download_button"),
                        callback_data=f"download_normal:{slug}",
                    )
                ]])
                try:
                    await initial_progress.edit_text(text, reply_markup=keyboard)
                except Exception:
                    await message.answer(text, reply_markup=keyboard)
            else:
                unavailable_text = tr_user(user_id, "no_audio_available")
                try:
                    await initial_progress.edit_text(unavailable_text)
                except Exception:
                    await message.answer(unavailable_text)
            return

        logger.warning(
            "[audio-check] virtual narrator user_id={} url={}",
            user_id,
            canonical_url,
        )
        if books_available and books_url is not None:
            slug = extract_yandex_slug(books_url)
            text = tr_user(user_id, "normal_download_available")
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(
                    text=tr_user(user_id, "normal_download_button"),
                    callback_data=f"download_normal:{slug}",
                )
            ]])
            try:
                await initial_progress.edit_text(text, reply_markup=keyboard)
            except Exception:
                await message.answer(text, reply_markup=keyboard)
        else:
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
    elif source_kind in {"books", "comicbooks"}:
        available_url = canonical_url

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

    request_url = canonical_url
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
        request_url = add_parameter_to_url(
            canonical_url,
            selected_parameter[0],
            selected_parameter[1],
        )

    available_at = database.get_next_available_at(
        user_id,
        settings.download_interval_min_seconds,
        settings.download_interval_max_seconds,
    )

    job_id = database.create_job_if_allowed(
        user_id,
        canonical_url,
        available_at,
        parameter_url=request_url,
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
        "[parameter-policy] job_id={} canonical_url={} request_url={} target_percent={}",
        job_id,
        canonical_url,
        request_url,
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


@router.message()
async def handle_unsupported_media(message: Message) -> None:
    if message.from_user is None or message.chat.type != "private":
        return
    user_id = message.from_user.id
    if not is_allowed_user(user_id):
        await message.answer(tr_user(user_id, "access_denied"))
        return
    logger.warning(
        "[message] received user_id={} kind=unsupported_media",
        user_id,
    )
    await message.answer(tr_user(user_id, "unsupported_media"))
