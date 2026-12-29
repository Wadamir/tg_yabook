from typing import cast

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (
    CallbackQuery,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from loguru import logger

from bot.config.settings import settings
from bot.db.db import Database
from bot.i18n.helpers import tr_user
from bot.i18n.service import is_supported_lang
from bot.keyboards.main import main_keyboard
from bot.services.yabooks_client import YabooksApiClient, YabooksApiError
from bot.utils.access import is_admin_user, is_allowed_user
from bot.utils.library import (
    build_library_card,
    build_library_download_text,
    build_library_page,
)

router = Router(name="callbacks")
database: Database | None = None
yabooks_client: YabooksApiClient | None = None


def configure_callbacks(db: Database, client: YabooksApiClient) -> None:
    global database, yabooks_client
    database = db
    yabooks_client = client


@router.callback_query(F.data.startswith("library_page:"))
async def library_page(callback: CallbackQuery) -> None:
    if not is_allowed_user(callback.from_user.id):
        await callback.answer(tr_user(callback.from_user.id, "access_denied"))
        return
    if yabooks_client is None:
        await callback.answer(tr_user(callback.from_user.id, "internal_error"), show_alert=True)
        return
    try:
        offset = int((callback.data or "").split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer()
        return
    if offset < 0:
        await callback.answer()
        return

    try:
        payload = await yabooks_client.get_library(limit=5, offset=offset)
    except YabooksApiError as exc:
        logger.warning(
            "[library] page failed user_id={} offset={} error={}",
            callback.from_user.id,
            offset,
            exc,
        )
        await callback.answer(
            tr_user(callback.from_user.id, "library_link_error"),
            show_alert=True,
        )
        return
    await callback.answer()
    text, keyboard = build_library_page(callback.from_user.id, payload, offset)
    if callback.message is not None:
        accessible_message = cast(Message, callback.message)
        if getattr(accessible_message, "photo", None):
            await accessible_message.delete()
            await accessible_message.answer(
                text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        else:
            await accessible_message.edit_text(
                text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )


@router.callback_query(F.data.startswith("library_card:"))
async def library_card(callback: CallbackQuery) -> None:
    if not is_allowed_user(callback.from_user.id):
        await callback.answer(tr_user(callback.from_user.id, "access_denied"))
        return
    if yabooks_client is None:
        await callback.answer(tr_user(callback.from_user.id, "internal_error"), show_alert=True)
        return

    parts = (callback.data or "").split(":", 2)
    if len(parts) != 3:
        await callback.answer()
        return
    try:
        offset = int(parts[1])
    except ValueError:
        await callback.answer()
        return
    object_id = parts[2].strip()
    if offset < 0 or not object_id:
        await callback.answer()
        return

    try:
        payload = await yabooks_client.get_library(limit=5, offset=offset)
    except YabooksApiError as exc:
        logger.warning(
            "[library] card failed user_id={} offset={} error={}",
            callback.from_user.id,
            offset,
            exc,
        )
        await callback.answer(
            tr_user(callback.from_user.id, "library_link_error"),
            show_alert=True,
        )
        return

    items = payload.get("items")
    item = next(
        (
            entry
            for entry in items
            if isinstance(entry, dict)
            and str(entry.get("object_id") or "").strip() == object_id
        ),
        None,
    ) if isinstance(items, list) else None
    if item is None:
        await callback.answer(
            tr_user(callback.from_user.id, "library_card_not_found"),
            show_alert=True,
        )
        return
    await callback.answer()

    cover_url, caption, keyboard = build_library_card(
        callback.from_user.id,
        item,
        offset,
    )
    if callback.message is not None:
        accessible_message = cast(Message, callback.message)
        if cover_url:
            await accessible_message.delete()
            try:
                await accessible_message.answer_photo(
                    cover_url,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            except TelegramAPIError as exc:
                logger.warning(
                    "[library] card photo failed user_id={} object_id={} error={}",
                    callback.from_user.id,
                    object_id,
                    exc,
                )
                await accessible_message.answer(
                    caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                    disable_web_page_preview=True,
                )
        else:
            await accessible_message.edit_text(
                caption,
                parse_mode="HTML",
                reply_markup=keyboard,
                disable_web_page_preview=True,
            )


@router.callback_query(F.data.startswith("library_delete:"))
async def library_delete(callback: CallbackQuery) -> None:
    user_id = callback.from_user.id
    if not is_admin_user(user_id):
        await callback.answer(tr_user(user_id, "access_denied"), show_alert=True)
        return
    if yabooks_client is None:
        await callback.answer(tr_user(user_id, "internal_error"), show_alert=True)
        return

    parts = (callback.data or "").split(":", 2)
    if len(parts) != 3:
        await callback.answer()
        return
    try:
        offset = int(parts[1])
    except ValueError:
        await callback.answer()
        return
    object_id = parts[2].strip()
    if offset < 0 or not object_id:
        await callback.answer()
        return

    try:
        await yabooks_client.delete_library_item(object_id)
    except YabooksApiError as exc:
        logger.warning(
            "[library] delete failed user_id={} object_id={} error={}",
            user_id,
            object_id,
            exc,
        )
        await callback.answer(
            tr_user(user_id, "library_delete_error"),
            show_alert=True,
        )
        return

    if database is not None:
        database.drop_library_index_entry(object_id=object_id)
    await callback.answer(tr_user(user_id, "library_deleted"))
    try:
        payload = await yabooks_client.get_library(limit=5, offset=offset)
    except YabooksApiError as exc:
        logger.warning(
            "[library] page after delete failed user_id={} offset={} error={}",
            user_id,
            offset,
            exc,
        )
        if callback.message is not None:
            await cast(Message, callback.message).edit_reply_markup(reply_markup=None)
        return

    text, keyboard = build_library_page(user_id, payload, offset)
    if callback.message is not None:
        accessible_message = cast(Message, callback.message)
        if getattr(accessible_message, "photo", None):
            await accessible_message.delete()
            await accessible_message.answer(
                text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        else:
            await accessible_message.edit_text(
                text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )


@router.callback_query(F.data.startswith("library_link:"))
async def library_link(callback: CallbackQuery) -> None:
    if not is_allowed_user(callback.from_user.id):
        await callback.answer(tr_user(callback.from_user.id, "access_denied"))
        return
    if yabooks_client is None:
        await callback.answer(tr_user(callback.from_user.id, "internal_error"), show_alert=True)
        return
    object_id = (callback.data or "").split(":", 1)[1]
    if not object_id:
        await callback.answer()
        return
    try:
        payload = await yabooks_client.get_download_link(object_id)
    except YabooksApiError as exc:
        logger.warning(
            "[library] link failed user_id={} object_id={} error={}",
            callback.from_user.id,
            object_id,
            exc,
        )
        await callback.answer(
            tr_user(callback.from_user.id, "library_link_error"),
            show_alert=True,
        )
        return
    download_url = str(payload.get("download_url") or "").strip()
    if not download_url:
        await callback.answer(
            tr_user(callback.from_user.id, "library_link_error"),
            show_alert=True,
        )
        return

    library_item: dict | None = None
    try:
        offset = 0
        while True:
            library_payload = await yabooks_client.get_library(limit=200, offset=offset)
            items = library_payload.get("items")
            if not isinstance(items, list) or not items:
                break
            library_item = next(
                (
                    item
                    for item in items
                    if isinstance(item, dict)
                    and str(item.get("object_id") or "").strip() == object_id
                ),
                None,
            )
            if library_item is not None:
                break
            total = library_payload.get("total")
            offset += len(items)
            if not isinstance(total, int) or offset >= total:
                break
    except YabooksApiError as exc:
        logger.warning(
            "[library] item metadata failed user_id={} object_id={} error={}",
            callback.from_user.id,
            object_id,
            exc,
        )

    await callback.answer(tr_user(callback.from_user.id, "library_link"))
    if callback.message is not None:
        accessible_message = cast(Message, callback.message)
        await accessible_message.answer(
            build_library_download_text(
                callback.from_user.id,
                library_item,
                download_url,
            ),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )


@router.callback_query(F.data.startswith("download_normal:"))
async def download_normal(callback: CallbackQuery) -> None:
    user_id = callback.from_user.id
    if not is_allowed_user(user_id):
        await callback.answer(tr_user(user_id, "access_denied"))
        return
    if database is None:
        await callback.answer(tr_user(user_id, "internal_error"), show_alert=True)
        return

    slug = (callback.data or "").split(":", 1)[1].strip("/")
    if not slug:
        await callback.answer()
        return

    normal_url = f"https://books.yandex.ru/books/{slug}"
    recent_jobs = database.count_recent_jobs(user_id, 86400)
    if recent_jobs >= settings.daily_download_limit:
        await callback.answer(tr_user(user_id, "queue_full"), show_alert=True)
        return

    inflight = database.find_inflight_job_by_slug(slug)
    if inflight is not None:
        if int(inflight["user_id"]) == user_id:
            await callback.answer(tr_user(user_id, "already_inflight"), show_alert=True)
        else:
            await callback.answer(tr_user(user_id, "already_inflight"))
            if callback.message is not None:
                accessible_message = cast(Message, callback.message)
                progress_message = await accessible_message.answer(
                    tr_user(user_id, "reading_info"),
                )
                database.add_job_subscriber(
                    int(inflight["id"]),
                    user_id,
                    progress_message.message_id,
                )
        return

    available_at = database.get_next_available_at(
        user_id,
        settings.download_interval_min_seconds,
        settings.download_interval_max_seconds,
    )

    job_id = database.create_job_if_allowed(
        user_id,
        normal_url,
        available_at,
        parameter_url=normal_url,
        slug=slug,
        daily_limit=settings.daily_download_limit,
    )
    if job_id is None:
        await callback.answer(tr_user(user_id, "queue_full"), show_alert=True)
        return

    position, eta_seconds = database.get_queue_eta(job_id)
    hours, remainder = divmod(eta_seconds, 3600)
    minutes = remainder // 60
    queue_text = tr_user(
        user_id,
        "queue_position_eta",
        position=position,
        hours=hours,
        minutes=minutes,
        delay_apology=(
            tr_user(user_id, "queue_delay_apology")
            if eta_seconds > 3600
            else ""
        ),
    )
    await callback.answer()
    if callback.message is not None:
        accessible_message = cast(Message, callback.message)
        queue_message = await accessible_message.answer(queue_text, parse_mode="HTML")
        database.set_progress_message_id(job_id, queue_message.message_id)


@router.callback_query(F.data.startswith("registration_approve:"))
async def approve_registration(callback: CallbackQuery) -> None:
    if not is_admin_user(callback.from_user.id):
        await callback.answer(tr_user(callback.from_user.id, "access_denied"))
        return
    if database is None or callback.data is None:
        await callback.answer(tr_user(callback.from_user.id, "internal_error"))
        return
    target_user_id = int(callback.data.rsplit(":", 1)[1])
    database.set_user_role(target_user_id, "user")
    await callback.answer(tr_user(callback.from_user.id, "registration_approved"))
    bot = callback.bot
    if bot is not None:
        try:
            await bot.send_message(
                chat_id=target_user_id,
                text=tr_user(target_user_id, "registration_approved"),
                reply_markup=main_keyboard(target_user_id),
            )
        except TelegramAPIError as exc:
            logger.warning(
                "[registration] failed to notify approved user_id={} error={}",
                target_user_id,
                exc,
            )
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data.startswith("registration_reject:"))
async def reject_registration(callback: CallbackQuery) -> None:
    if not is_admin_user(callback.from_user.id):
        await callback.answer(tr_user(callback.from_user.id, "access_denied"))
        return
    if database is None or callback.data is None:
        await callback.answer(tr_user(callback.from_user.id, "internal_error"))
        return
    target_user_id = int(callback.data.rsplit(":", 1)[1])
    database.set_user_role(target_user_id, "newbie")
    await callback.answer(tr_user(callback.from_user.id, "registration_rejected"))
    bot = callback.bot
    if bot is not None:
        try:
            await bot.send_message(
                chat_id=target_user_id,
                text=tr_user(target_user_id, "registration_rejected"),
                reply_markup=main_keyboard(target_user_id),
            )
        except TelegramAPIError as exc:
            logger.warning(
                "[registration] failed to notify rejected user_id={} error={}",
                target_user_id,
                exc,
            )
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data.startswith("lang_"))
async def set_language(callback: CallbackQuery) -> None:
    logger.info(
        "[telegram-callback] language user_id={} data={}",
        callback.from_user.id,
        callback.data,
    )
    language = callback.data.removeprefix("lang_") if callback.data else ""
    if not is_supported_lang(language) or callback.from_user is None:
        await callback.answer()
        return

    if database is not None:
        database.set_user_language(callback.from_user.id, language)

    await callback.answer(tr_user(callback.from_user.id, "language_set"))
    message = callback.message
    if message is not None:
        accessible_message = cast(Message, message)
        await accessible_message.edit_text(tr_user(callback.from_user.id, "language_set"))
        await accessible_message.answer(
            tr_user(callback.from_user.id, "after_language_set"),
            reply_markup=main_keyboard(callback.from_user.id),
        )


INVOICE_OPTIONS = {
    "donate_10": 10,
    "donate_100": 100,
    "donate_300": 300,
    "donate_500": 500,
}


@router.callback_query(F.data.startswith("donate_"))
async def donate(callback: CallbackQuery) -> None:
    if not is_allowed_user(callback.from_user.id):
        await callback.answer(tr_user(callback.from_user.id, "access_denied"))
        return
    logger.info(
        "[telegram-callback] donate user_id={} data={}",
        callback.from_user.id,
        callback.data,
    )
    if callback.data not in INVOICE_OPTIONS or callback.from_user is None:
        await callback.answer()
        return

    stars = INVOICE_OPTIONS[callback.data]
    await callback.answer()
    message = callback.message
    if message is None:
        return
    accessible_message = cast(Message, message)
    await accessible_message.answer_invoice(
        title=tr_user(callback.from_user.id, "donation_title"),
        description=tr_user(callback.from_user.id, "donation_description"),
        payload=callback.data,
        currency="XTR",
        prices=[LabeledPrice(label=f"{stars} Stars", amount=stars)],
        provider_token="",
    )


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    if not is_allowed_user(query.from_user.id):
        await query.answer(
            ok=False,
            error_message=tr_user(query.from_user.id, "access_denied"),
        )
        return
    logger.info(
        "[telegram-payment] pre-checkout user_id={} payload={} amount={} currency={}",
        query.from_user.id,
        query.invoice_payload,
        query.total_amount,
        query.currency,
    )
    expected = INVOICE_OPTIONS.get(query.invoice_payload)
    valid = expected is not None and query.currency == "XTR" and query.total_amount == expected
    await query.answer(
        ok=valid,
        error_message=(
            tr_user(query.from_user.id, "payment_invalid_invoice")
            if not valid
            else None
        ),
    )


@router.message(F.successful_payment)
async def successful_payment(message: Message) -> None:
    payment = message.successful_payment
    if payment is None or message.from_user is None:
        return
    logger.info(
        "[telegram-payment] successful user_id={} payload={} amount={} currency={}",
        message.from_user.id,
        payment.invoice_payload,
        payment.total_amount,
        payment.currency,
    )

    expected = INVOICE_OPTIONS.get(payment.invoice_payload)
    if (
        expected is None
        or payment.currency != "XTR"
        or payment.total_amount != expected
    ):
        await message.answer(tr_user(message.from_user.id, "payment_rejected"))
        bot = message.bot
        if bot is not None:
            try:
                await bot.refund_star_payment(
                    user_id=message.from_user.id,
                    telegram_payment_charge_id=payment.telegram_payment_charge_id,
                )
            except TelegramAPIError as exc:
                logger.error(
                    "[telegram-payment] refund failed user_id={} charge_id={} error={}",
                    message.from_user.id,
                    payment.telegram_payment_charge_id,
                    exc,
                )
        return

    if database is not None:
        database.log_donation(
            user_id=message.from_user.id,
            stars=payment.total_amount,
            payload=payment.invoice_payload,
            telegram_charge_id=payment.telegram_payment_charge_id,
            provider_charge_id=payment.provider_payment_charge_id,
        )

    await message.answer(
        tr_user(message.from_user.id, "donation_thanks", stars=payment.total_amount)
    )