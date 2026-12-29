TEXTS = {
    "start_choose_language": "🌍 Выберите язык:",
    "language_set": "✅ Язык установлен: Русский 🇷🇺",
    "after_language_set": "Теперь отправьте мне ссылку на Yandex Books\nили используйте меню ниже 👇",
    "language_set_default": "Язык установлен: Русский 🇷🇺",

    "start_welcome_new": "Добро пожаловать, друг! 👋\nВыберите язык ниже 👇",
    "start_welcome_back": "С возвращением, друг! 👋",

    "queue": "⏳ Задача добавлена в общую очередь. Пожалуйста, подождите.",
    "queue_position_eta": (
        "⏳ <b>Ваша позиция в общей очереди: {position}</b>\n"
        "Ориентировочное время начала скачивания: через <b>{hours} ч {minutes} мин</b>"
        "{delay_apology}"
    ),
    "queue_delay_apology": (
        "\n\nПриносим извинение за задержку, но мы вынуждены ограничивать загрузку "
        "из-за требований Яндекс."
    ),
    "access_denied": "🚫 Вам запрещено использовать этого бота.",
    "queue_full": "🚫 Ваш лимит в общей очереди исчерпан. Попробуйте через <b>{reset_in}</b>.",
    "reading_info": "🔍 Получаю информацию о книге…",
    "link_received_loading_info": "✅ Ссылка получена\n🔍 Загружаю информацию о книге…",
    "download_started": "⬇️ Начинаю скачивание…",
    "metadata_ready": "📚 <b>{title}</b>\n{author}",
    "metadata_ready_details": (
        "📚 <b>{title}</b>\n"
        "Автор: {author}\n"
        "Издательство: {publisher}\n"
        "Рассказчик: {narrator}"
    ),
    "unknown_value": "не указано",
    "chapter_retry": "🔄 Повтор главы «{chapter}» (попытка {attempt})",
    "chapter_failed": "❌ Не удалось скачать главу «{chapter}»",
    "downloading_chapters": "⬇️ Скачиваю главы аудиокниги...",
    "chapters_downloaded": "Скачано глав: {done}/{total}",
    "chapter_speed": "⬇️ Скорость загрузки: {speed}",
    "merging_audiobook": "🧩 Объединяю главы в M4B...",
    "probe_durations_progress": "🔎 Проверяю длительность глав: {done}/{total}, прошло {elapsed}",
    "merge_progress": "🧩 Объединение: {percent}%, размер {size}, прошло {elapsed}",
    "merge_completed": "✅ Объединение завершено, размер {size}",
    "storage_uploading": "☁️ Загружаю готовую аудиокнигу в хранилище...",
    "downloading_file": "⬇️ Скачиваю аудио: {size}",

    "info_ready": "✅ Информация о книге готова. Длительность: {duration}\n⬇️ Начинаю загрузку...",

    "fast_mode": "⚡ Загрузка аудиокниги (быстрый режим). Длительность: {duration}...",
    "slow_mode": "⬇️ Загрузка аудиокниги (повторное кодирование). Длительность: {duration}... Пожалуйста, подождите...",
    "download_progress": "⬇️ Загружено: {amount}",
    "download_eta": "⏳ Примерное время до завершения: {eta}",
    "btn_admin_mode": "🛠 Администратор",
    "btn_user_mode": "👤 Пользователь",
    "btn_queue_status": "📥 Очередь",
    "btn_system_status": "⚙️ Система",
    "btn_stats": "📊 Статистика",
    "btn_users": "👥 Пользователи",
    "btn_downloads": "📥 Загрузки",
    "btn_files": "📁 Файлы",
    "btn_reset_queue": "⏩ Сдвинуть очередь",
    "btn_reset_limits": "🔄 Сбросить лимиты",
    "queue_reset": "✅ Очередь сдвинута ближе: ожидающих задач — {count}. Первая задача будет доступна через 2 минуты.",
    "limits_reset": "✅ Лимиты загрузок сброшены для всех пользователей.",
    "files_title": "📁 <b>Скачанные файлы</b>",
    "btn_user_downloads": "📚 Библиотека",
    "user_downloads_title": "📚 <b>Библиотека</b>",
    "library_empty": "Библиотека пуста.",
    "library_table_header": "№  Название  |  Автор  |  Тип  |  Год",
    "library_page": "Страница {page}/{pages}",
    "library_prev": "⬅️ Назад",
    "library_next": "Вперёд ➡️",
    "library_download": "Скачать",
    "library_delete": "Удалить",
    "library_deleted": "✅ Книга удалена.",
    "library_delete_error": "❌ Не удалось удалить книгу.",
    "library_back": "⬅️ Назад к списку",
    "library_description": "Краткое описание",
    "library_cover": "Обложка",
    "library_narrator": "Читает",
    "library_page_count": "Кол-во страниц",
    "library_genre": "Жанр",
    "library_hours": "ч.",
    "library_minutes": "мин.",
    "library_card_not_found": "Карточка книги больше недоступна.",
    "library_link": "🔗 Скачать",
    "library_link_error": "❌ Не удалось получить ссылку для скачивания.",
    "library_hit_link_ready": "📚 Книга уже есть в библиотеке — ссылка готова: {url}",
    "library_type_audiobook": "Аудиокнига",
    "library_type_book": "Книга",
    "library_type_comicbook": "Комикс",
    "library_type_unknown": "Другое",
    "downloads_last_24h": "📊 <b>Выполненные за последние 24 часа</b>",
    "downloads_queue": "⏳ <b>В общей очереди</b>",
    "downloads_empty": "Загрузок пока нет.",
    "downloads_queue_empty": "Очередь пуста.",
    "cover_label": "Обложка",
    "download_status_completed": "Завершено",
    "download_status_failed": "Ошибка",
    "download_status_unavailable": "Недоступно",
    "download_status_virtual_storyteller": "Виртуальный рассказчик",
    "download_status_not_audiobook": "Не аудиокнига",
    "download_status_queued": "В очереди",
    "download_status_processing": "Загружается",
    "download_status_expired": "Истёк срок",
    "admin_mode_enabled": "🛠 Режим администратора включён.",
    "user_mode_enabled": "👤 Пользовательский режим включён.",
    "main_keyboard_ready": "Меню обновлено.",
    "payment_invalid_invoice": "Неверный счёт или сумма.",
    "payment_rejected": "Оплата отклонена: неверный счёт.",
    "admin_stats": (
        "📊 <b>Состояние системы</b>\n\n"
        "👥 Пользователи: <b>{users}</b>\n"
        "⏳ В очереди: <b>{queued}</b>\n"
        "⚙️ Обрабатываются: <b>{processing}</b>\n"
        "✅ Завершено: <b>{completed}</b>\n"
        "❌ Ошибки: <b>{failed}</b>\n"
        "🌍 Окружение: <b>{environment}</b>"
    ),
    "admin_users": (
        "👥 <b>Статистика пользователей</b>\n\n"
        "Всего пользователей: <b>{users}</b>\n"
        "Новых сегодня: <b>{users_today}</b>\n"
        "Активных сегодня: <b>{active_today}</b>\n\n"
        "<b>Топ пользователей</b>\n{top_users}"
    ),
    "admin_downloads": (
        "📥 <b>Статистика загрузок</b>\n\n"
        "Всего: <b>{total}</b>\n"
        "Сегодня: <b>{today}</b>\n"
        "В очереди: <b>{queued}</b>\n"
        "Обрабатываются: <b>{processing}</b>\n"
        "Завершено: <b>{completed}</b>\n"
        "Ошибки: <b>{failed}</b>\n"
        "Процент ошибок: <b>{failure_rate}%</b>"
    ),
    "admin_overview_stats": (
        "📊 <b>Статистика администратора</b>\n\n"
        "👥 Пользователи: <b>{users}</b>\n"
        "🆕 Новых сегодня: <b>{users_today}</b>\n"
        "🟢 Активных сегодня: <b>{active_today}</b>\n"
        "📥 Сегодня задач: <b>{downloads_today}</b>\n"
        "⏳ В очереди: <b>{queued}</b>\n"
        "⚙️ Обрабатываются: <b>{processing}</b>\n"
        "✅ Завершено: <b>{completed}</b>\n"
        "❌ Ошибки: <b>{failed}</b>\n"
        "⭐ Пожертвования: <b>{stars} {stars_label}</b>"
    ),
    "admin_user_stats": (
        "👥 <b>Статистика пользователей</b>\n\n"
        "Всего пользователей: <b>{users}</b>\n"
        "Новых сегодня: <b>{users_today}</b>\n"
        "Активных сегодня: <b>{active_today}</b>\n\n"
        "<b>Топ пользователей</b>\n{top_users}"
    ),
    "admin_download_stats": (
        "📥 <b>Статистика загрузок</b>\n\n"
        "Всего: <b>{total}</b>\n"
        "Сегодня: <b>{today}</b>\n"
        "В очереди: <b>{queued}</b>\n"
        "Обрабатываются: <b>{processing}</b>\n"
        "Завершено: <b>{completed}</b>\n"
        "Ошибки: <b>{failed}</b>\n"
        "Процент ошибок: <b>{failure_rate}%</b>"
    ),
    "top_user_jobs": "{count} загрузок",
    "stars": "Stars",
    "system_uptime": "{days} дн. {hours} ч. {minutes} мин.",
    "system_info": (
        "⚙️ <b>Информация о системе</b>\n"
        "Время работы: {uptime}\n"
        "Загрузка CPU: {cpu:.1f}%\n"
        "Использование памяти: {memory:.1f}% "
        "(RSS бота: {rss:.1f} МБ)\n"
        "Диск: {disk:.1f}% занято ({disk_path})\n"
        "Окружение: {environment}"
    ),

    "job_completed": "✅ Ваша задача успешно выполнена.",
    "download_link_ready": (
        "✅ Ссылка на скачивание книги"
        "{book_label}:\n{url}"
    ),
    "duration_hours": "{hours} ч",
    "duration_minutes": "{minutes} мин",
    "duration_hours_minutes": "{hours} ч {minutes} мин",
    "queue_processing": "Задание в стадии скачивания",
    "queue_less_than_minutes": "менее чем через {minutes} мин.",
    "queue_eta_minutes": "через {minutes} мин.",
    "queue_eta_hours": "через {hours} ч.",
    "queue_eta_hours_minutes": "через {hours} ч. {minutes} мин.",
    "queue_count_line": "\n• Заданий в очереди: <b>{count}</b>",
    "queue_eta_line": "\n• Ближайшее скачивание начнется: <b>{eta}</b>",
    "queue_processing_line": "\n• Ближайшее скачивание: <b>{status}</b>",

    "unsupported_platform": "❌ Отправьте корректную ссылку Yandex Books.",
    "unsupported_media": "❌ Голосовые сообщения и файлы не поддерживаются. Отправьте ссылку Yandex Books.",
    "no_audio_available": "❌ Для этой ссылки Yandex Books аудиокнига недоступна.",
    "not_audiobook_link": "❌ Это ссылка не на аудиоверсию, пожалуйста пришлите верную ссылку.",
    "virtual_narrator": "❌ Виртуальный рассказчик невозможно скачать.",
    "normal_download_available": "❌ Виртуальный рассказчик недоступен для скачивания. Для этой книги доступна обычная версия.",
    "normal_download_button": "Скачать обычную книгу",
    "youtube_post_not_video": "❌ Это ссылка на публикацию YouTube, а не на видео.",
    "already_inflight": "⏳ Эта аудиокнига уже обрабатывается. Повторную загрузку я не запускаю.",

    "progress_1": "Ещё загружаю аудио — биты сами не скачиваются. 🎧",
    "progress_2": "Договариваюсь с Yandex Books. Кофе-пауза пока на паузе. 🤝",
    "progress_3": "Прокладываю путь через очередь загрузки. 🧭",
    "progress_4": "Превращаю звуковые волны в файл. 🌊",
    "progress_5": "Проверяю, что в аудиокнигу не попало лишнего. 🎬",
    "progress_6": "Трафик на цифровой трассе — провожу биты по одному. 🚦",
    "progress_7": "Упаковываю мегабайты, а не ваше терпение. 📦",
    "progress_8": "Аудиокнига выбрала живописный маршрут. 🏞️",
    "progress_9": "Проверяю, не восстают ли байты в саундтреке. 🔍",
    "progress_10": "Ещё работаю. Мои маленькие цифровые наушники на месте. 🎧",

    "video_unavailable": "❌ Аудиокнига недоступна.",
    "live_stream": "❌ Прямые трансляции не поддерживаются.",
    "long_video": "❌ К сожалению, длительность аудиокниги превышает допустимый максимум.",
    "info_unavailable": "❌ Не удалось получить информацию об аудиокниге.",
    "failed_download": "❌ Не удалось скачать аудиокнигу. Попробуйте позже.",
    "no_unencrypted_audio": "❌ Для этой аудиокниги нет доступного незашифрованного аудио.",

    "failed_processing": "❌ Не удалось обработать аудиокнигу. Попробуйте позже.",
    "no_duration": "❌ Не удалось определить длительность аудиокниги. Попробуйте позже.",
    "large_file": "❌ Итоговый файл слишком большой для загрузки в Telegram.",
    "failed_delivery": "❌ Не удалось отправить аудиокнигу. Попробуйте позже.",
    "failed_create_link": "❌ Не удалось создать ссылку для скачивания.",

    "internal_error": "❌ Произошла внутренняя ошибка. Попробуйте позже.",
    "failed_worker": "❌ Произошла ошибка при обработке. Попробуйте позже.",

    "daily_limit_reached": (
        "🚫 <b>Дневной лимит исчерпан</b>\n\n"
        "Тариф: <b>{plan}</b>\n"
        "Использовано сегодня: <b>{used} / {limit}</b>\n\n"
        "⏰ Лимит сбросится через <b>{reset_in}</b>"
    ),

    "supporter_info": (
        "🌟 <b>Поддержка бота!</b>\n"
        "Спасибо за поддержку! Ваш вклад помогает боту работать "
        "и развивать новые возможности.\n\n"
    ),

    "plan_info": (
        "📦 📥 <b>Ваши загрузки</b>\n\n"
        "• Тариф: <b>{plan_name}</b>\n"
        "• Дневной лимит: <b>{limit}</b>\n"
        "• Использовано сегодня: <b>{used} / {limit}</b>{reset_line}"
    ),
    "plan_reset_line": "\n• Сброс лимита через: <b>{reset_in}</b>",
    "plan_info_name": "Стандарт",

    "plan_limit_reached": "\n\n🚫 <b>Дневной лимит исчерпан</b>",
    "plan_info_upgrade": "\n\n✨ Повышайте тариф, чтобы увеличить лимиты.",

    "warning_patient": "\n\n⏰ Пожалуйста, подождите.",
    "warning_long_video": "\n\n⏰ Это длинная аудиокнига. Пожалуйста, подождите.",
    "warning_large_file": "\n\n⏰ Это большой файл. Пожалуйста, подождите.",

    "warning_max_seconds": (
        "⚠️ Эта аудиокнига длится больше 2 часов. Я создам ссылку для скачивания.\n\n"
        "⏰ Пожалуйста, подождите: обработка может занять некоторое время."
    ),

    "warning_too_large_file": (
        "⚠️ Эта аудиокнига слишком большая для загрузки в Telegram. Я создам ссылку для скачивания.\n\n"
        "⏰ Пожалуйста, подождите: обработка может занять некоторое время."
    ),

    "audio_ready_caption": "\n\n{bot_caption_prefix} <b>{bot_username}</b>",

    "help_text": (
        "❓ <b>Помощь и ответы на вопросы</b>\n\n"
        "• Чтобы скачать книгу, аудиокнигу или комикс, отправьте ссылку Yandex Books.\n"
        "• Посмотреть загрузки и лимит использования можно кнопкой «📥 Мои загрузки».\n"
        "• Сменить язык можно кнопкой «🌐 Язык».\n\n"
        "Если остались вопросы, задайте их!"
    ),

    "donate_prompt": (
        "⭐ Поддержите бота ⭐\n\n"
        "Если вам нравится этот бот, поддержите развитие проекта звёздами Telegram. "
        "Выберите сумму ниже:"
    ),

    "donate_10_stars": "⭐ Небольшая поддержка (10 ⭐)",
    "donate_100_stars": "⭐ Поддержка (100 ⭐)",
    "donate_300_stars": "⭐ Большое спасибо (300 ⭐)",
    "donate_500_stars": "⭐ Премиум-поддержка (500 ⭐)",

    "donation_title": "Поддержите бота ⭐",
    "donation_description": "Если вам нравится этот бот, поддержите развитие проекта ❤️",
    "donation_thanks": "❤️ Спасибо за поддержку!\nВы пожертвовали {stars} ⭐",

    "menu_hint": "Используйте меню ниже 👇",
    "btn_language": "🌐 Язык",
    "btn_plan": "📥 Мои загрузки",
    "btn_help": "❓ Помощь",
    "btn_donate": "⭐ Поддержать",
    "btn_registration_request": "📝 Подать заявку на регистрацию",
    "registration_request_sent": "✅ Заявка отправлена. Ожидайте подтверждения администратора.",
    "registration_request_pending": "⏳ Ваша заявка уже отправлена и ожидает решения администратора.",
    "registration_request_admin": (
        "📝 <b>Новая заявка на регистрацию</b>\n"
        "Имя: {name}\n"
        "Пользователь: {username}\n"
        "Telegram ID: <code>{target_user_id}</code>"
    ),
    "registration_approve": "✅ Одобрить",
    "registration_reject": "❌ Отклонить",
    "registration_approved": "✅ Регистрация одобрена. Теперь вам доступен бот.",
    "registration_rejected": "❌ В регистрации отказано. Вы можете отправить заявку повторно.",
}

START_MESSAGE = (
    TEXTS["start_welcome_back"]
    + "\n\n"
    + TEXTS["after_language_set"]
)
SEND_YANDEX_BOOKS_LINK = TEXTS["unsupported_platform"]
DOWNLOAD_STARTED = TEXTS["queue"]
DOWNLOAD_COMPLETE = "✅ Ссылка на скачивание книги:\n{url}"
DOWNLOAD_FAILED = TEXTS["failed_download"]
ACCESS_DENIED = "🚫 Вам запрещено использовать этого бота."
QUEUE_FULL = (
    "🚫 Ваша очередь на ближайшие 24 часа заполнена. "
    "Попробуйте позже."
)
QUEUED = "⏳ Задача добавлена в общую очередь."
