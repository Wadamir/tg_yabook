TEXTS = {
    "start_choose_language": "🌍 Please choose your language:",
    "language_set": "✅ Language set: English 🇬🇧",
    "after_language_set": "Now send me a Yandex Books link\nor use the menu below 👇",
    "language_set_default": "Language set to English 🇬🇧",

    "start_welcome_new": "Welcome, friend! 👋\nPlease choose your language below 👇",
    "start_welcome_back": "Welcome back, my friend! 👋",

    "queue": "⏳ Task added to the common queue. Please wait.",
    "queue_position_eta": (
        "⏳ <b>Your position in the common queue: {position}</b>\n"
        "Estimated download start: in <b>{hours} h {minutes} min</b>"
        "{delay_apology}"
    ),
    "queue_delay_apology": (
        "\n\nWe apologize for the delay, but we have to limit downloads "
        "because of Yandex requirements."
    ),
    "access_denied": "🚫 You are not allowed to use this bot.",
    "queue_full": "🚫 Your limit in the common queue is reached. Please try again in <b>{reset_in}</b>.",
    "reading_info": "🔍 Reading audiobook information…",
    "link_received_loading_info": "✅ Link received\n🔍 Loading book information…",
    "download_started": "⬇️ Starting download…",
    "metadata_ready": "📚 <b>{title}</b>\n{author}",
    "metadata_ready_details": (
        "📚 <b>{title}</b>\n"
        "Author: {author}\n"
        "Publisher: {publisher}\n"
        "Narrator: {narrator}"
    ),
    "unknown_value": "not specified",
    "chapter_retry": "🔄 Retrying {chapter} (attempt {attempt})",
    "chapter_failed": "❌ Failed to download {chapter}",
    "downloading_chapters": "⬇️ Downloading audiobook chapters...",
    "chapters_downloaded": "Downloaded chapters: {done}/{total}",
    "chapter_speed": "⬇️ Download speed: {speed}",
    "merging_audiobook": "🧩 Merging chapters into M4B...",
    "probe_durations_progress": "🔎 Checking chapter durations: {done}/{total}, elapsed {elapsed}",
    "merge_progress": "🧩 Merging: {percent}%, size {size}, elapsed {elapsed}",
    "merge_completed": "✅ Merging completed, size {size}",
    "storage_uploading": "☁️ Uploading the completed audiobook...",
    "downloading_file": "⬇️ Downloading audio: {size}",

    "info_ready": "✅ Audiobook information ready. Duration: {duration}\n⬇️ Proceeding to download...",

    "fast_mode": "⚡ Downloading audiobook (fast mode). Duration: {duration}...",
    "slow_mode": "⬇️ Downloading audiobook (re-encoding). Duration: {duration}... Please be patient...",
    "download_progress": "⬇️ Downloaded: {amount}",
    "download_eta": "⏳ Estimated time remaining: {eta}",
    "btn_admin_mode": "🛠 Administrator",
    "btn_user_mode": "👤 User",
    "btn_queue_status": "📥 Queue",
    "btn_system_status": "⚙️ System",
    "btn_stats": "📊 Stats",
    "btn_users": "👥 Users",
    "btn_downloads": "📥 Downloads",
    "btn_files": "📁 Files",
    "btn_reset_queue": "⏩ Move queue closer",
    "btn_reset_limits": "🔄 Reset limits",
    "queue_reset": "✅ Queue moved closer: {count} waiting jobs. The first job will be available in 2 minutes.",
    "limits_reset": "✅ Download limits have been reset for all users.",
    "files_title": "📁 <b>Downloaded files</b>",
    "btn_user_downloads": "📚 Library",
    "user_downloads_title": "📚 <b>Library</b>",
    "library_empty": "The library is empty.",
    "library_table_header": "№  Title  |  Author  |  Type  |  Year",
    "library_page": "Page {page}/{pages}",
    "library_prev": "⬅️ Back",
    "library_next": "Next ➡️",
    "library_download": "Download",
    "library_delete": "Delete",
    "library_deleted": "✅ The book was deleted.",
    "library_delete_error": "❌ Could not delete the book.",
    "library_back": "⬅️ Back to list",
    "library_description": "Short description",
    "library_cover": "Cover",
    "library_narrator": "Narrated by",
    "library_page_count": "Pages",
    "library_genre": "Genre",
    "library_hours": "h",
    "library_minutes": "min",
    "library_card_not_found": "The book card is no longer available.",
    "library_link": "🔗 Download",
    "library_link_error": "❌ Could not get a download link.",
    "library_hit_link_ready": "📚 This book is already in the library — here is the link: {url}",
    "library_type_audiobook": "Audiobook",
    "library_type_book": "Book",
    "library_type_comicbook": "Comic",
    "library_type_unknown": "Other",
    "downloads_last_24h": "📊 <b>Completed in the last 24 hours</b>",
    "downloads_queue": "⏳ <b>In the common queue</b>",
    "downloads_empty": "No downloads yet.",
    "downloads_queue_empty": "The queue is empty.",
    "cover_label": "Cover",
    "download_status_completed": "Completed",
    "download_status_failed": "Failed",
    "download_status_unavailable": "Unavailable",
    "download_status_virtual_storyteller": "Virtual narrator",
    "download_status_not_audiobook": "Not an audiobook",
    "download_status_queued": "Queued",
    "download_status_processing": "Processing",
    "download_status_expired": "Expired",
    "admin_mode_enabled": "🛠 Administrator mode enabled.",
    "user_mode_enabled": "👤 User mode enabled.",
    "main_keyboard_ready": "Menu updated.",
    "payment_invalid_invoice": "Invalid invoice payload or amount.",
    "payment_rejected": "Payment rejected: invalid invoice.",
    "admin_stats": (
        "📊 <b>System status</b>\n\n"
        "👥 Users: <b>{users}</b>\n"
        "⏳ Queued: <b>{queued}</b>\n"
        "⚙️ Processing: <b>{processing}</b>\n"
        "✅ Completed: <b>{completed}</b>\n"
        "❌ Failed: <b>{failed}</b>\n"
        "🌍 Environment: <b>{environment}</b>"
    ),
    "admin_users": (
        "👥 <b>User statistics</b>\n\n"
        "Registered users: <b>{users}</b>\n"
        "New today: <b>{users_today}</b>\n"
        "Active today: <b>{active_today}</b>\n\n"
        "<b>Top users</b>\n{top_users}"
    ),
    "admin_downloads": (
        "📥 <b>Download statistics</b>\n\n"
        "Total: <b>{total}</b>\n"
        "Today: <b>{today}</b>\n"
        "Queued: <b>{queued}</b>\n"
        "Processing: <b>{processing}</b>\n"
        "Completed: <b>{completed}</b>\n"
        "Failed: <b>{failed}</b>\n"
        "Failure rate: <b>{failure_rate}%</b>"
    ),
    "admin_overview_stats": (
        "📊 <b>Administrator statistics</b>\n\n"
        "👥 Users: <b>{users}</b>\n"
        "🆕 New today: <b>{users_today}</b>\n"
        "🟢 Active today: <b>{active_today}</b>\n"
        "📥 Jobs today: <b>{downloads_today}</b>\n"
        "⏳ Queued: <b>{queued}</b>\n"
        "⚙️ Processing: <b>{processing}</b>\n"
        "✅ Completed: <b>{completed}</b>\n"
        "❌ Failed: <b>{failed}</b>\n"
        "⭐ Donations: <b>{stars} {stars_label}</b>"
    ),
    "admin_user_stats": (
        "👥 <b>User statistics</b>\n\n"
        "Registered users: <b>{users}</b>\n"
        "New today: <b>{users_today}</b>\n"
        "Active today: <b>{active_today}</b>\n\n"
        "<b>Top users</b>\n{top_users}"
    ),
    "admin_download_stats": (
        "📥 <b>Download statistics</b>\n\n"
        "Total: <b>{total}</b>\n"
        "Today: <b>{today}</b>\n"
        "Queued: <b>{queued}</b>\n"
        "Processing: <b>{processing}</b>\n"
        "Completed: <b>{completed}</b>\n"
        "Failed: <b>{failed}</b>\n"
        "Failure rate: <b>{failure_rate}%</b>"
    ),
    "top_user_jobs": "{count} jobs",
    "stars": "Stars",
    "system_uptime": "{days}d {hours}h {minutes}m",
    "system_info": (
        "⚙️ <b>System Information</b>\n"
        "Uptime: {uptime}\n"
        "CPU Usage: {cpu:.1f}%\n"
        "Memory Usage: {memory:.1f}% "
        "(Bot RSS: {rss:.1f} MB)\n"
        "Disk Space: {disk:.1f}% used ({disk_path})\n"
        "Environment: {environment}"
    ),

    "job_completed": "✅ Your job has been completed successfully.",
    "download_link_ready": (
        "✅ Download link for"
        "{book_label}:\n{url}"
    ),
    "duration_hours": "{hours} h",
    "duration_minutes": "{minutes} min",
    "duration_hours_minutes": "{hours} h {minutes} min",
    "queue_processing": "Download in progress",
    "queue_less_than_minutes": "less than {minutes} min.",
    "queue_eta_minutes": "in {minutes} min",
    "queue_eta_hours": "in {hours} h",
    "queue_eta_hours_minutes": "in {hours} h {minutes} min",
    "queue_count_line": "\n• Jobs in queue: <b>{count}</b>",
    "queue_eta_line": "\n• The next download will start: <b>{eta}</b>",
    "queue_processing_line": "\n• Next download: <b>{status}</b>",

    "unsupported_platform": "❌ Please send a valid Yandex Books link.",
    "unsupported_media": "❌ Voice messages and file attachments are not supported. Send a Yandex Books link.",
    "no_audio_available": "❌ No audiobook is available for this Yandex Books link.",
    "not_audiobook_link": "❌ This link is not for an audiobook. Please send a valid audiobook link.",
    "virtual_narrator": "❌ Virtual narrator cannot be downloaded.",
    "normal_download_available": "❌ The virtual narrator cannot be downloaded. A regular book version is available.",
    "normal_download_button": "Download the regular book",
    "youtube_post_not_video": "❌ This is a YouTube post link, not a video. Please check the link.",
    "already_inflight": "⏳ This audiobook is already being processed. I won't start a duplicate.",

    "progress_1": "Still fetching audio — bits don't download themselves. 🎧",
    "progress_2": "Negotiating with Yandex Books. The coffee break is still pending. 🤝",
    "progress_3": "Navigating the download queue. 🧭",
    "progress_4": "Turning sound waves into a file that fits in your pocket. 🌊",
    "progress_5": "Making sure no unwanted content sneaks into your audiobook. 🎬",
    "progress_6": "Traffic on the data highway — waving the bits through one by one. 🚦",
    "progress_7": "Packing megabytes, not your patience. 📦",
    "progress_8": "The audiobook picked the scenic route. 🏞️",
    "progress_9": "Checking whether any bytes are rebelling in the audiobook. 🔍",
    "progress_10": "Still on it. My tiny digital headphones are on. 🎧",

    "video_unavailable": "❌ Audiobook is unavailable.",
    "live_stream": "❌ Live streams are not supported.",
    "long_video": "❌ Sorry, the audiobook duration exceeds the allowed maximum length.",
    "info_unavailable": "❌ Sorry, failed to read audiobook information.",
    "failed_download": "❌ Failed to download the audiobook. Please try again later.",
    "no_unencrypted_audio": "❌ No unencrypted audio format is available for this audiobook.",

    "failed_processing": "❌ Failed to process the audiobook. Please try again later.",
    "no_duration": "❌ Unable to determine audiobook duration. Please try again later.",
    "large_file": "❌ The resulting file is too large for Telegram upload.",
    "failed_delivery": "❌ Failed to send the audiobook. Please try again later.",
    "failed_create_link": "❌ Failed to create download link.",

    "internal_error": "❌ An internal error occurred. Please try again later.",
    "failed_worker": "❌ An error occurred during processing. Please try again later.",

    "daily_limit_reached": (
        "🚫 <b>Daily limit reached</b>\n\n"
        "Plan: <b>{plan}</b>\n"
        "Used today: <b>{used} / {limit}</b>\n\n"
        "⏰ Limit resets in <b>{reset_in}</b>"
    ),

    "supporter_info": (
        "🌟 <b>Supporter!</b>\n"
        "Thank you for your support! Your contributions help keep the bot running "
        "and improve its features.\n\n"
    ),

    "plan_info": (
        "📦 📥 <b>Your downloads</b>\n\n"
        "• Plan: <b>{plan_name}</b>\n"
        "• Daily limit: <b>{limit}</b>\n"
        "• Used today: <b>{used} / {limit}</b>{reset_line}"
    ),
    "plan_reset_line": "\n• Limit resets in: <b>{reset_in}</b>",
    "plan_info_name": "Standard",

    "plan_limit_reached": "\n\n🚫 <b>Daily limit reached</b>",
    "plan_info_upgrade": "\n\n✨ Upgrade your plan to increase limits.",

    "warning_patient": "\n\n⏰ Please be patient.",
    "warning_long_video": "\n\n⏰ This is a long audiobook. Please be patient.",
    "warning_large_file": "\n\n⏰ This is a large file. Please be patient.",

    "warning_max_seconds": (
        "⚠️ This audiobook is longer than 2 hours. I will create a download link instead.\n\n"
        "⏰ Please wait, processing may take some time."
    ),

    "warning_too_large_file": (
        "⚠️ This audiobook is too large for Telegram upload. I can create a download link instead.\n\n"
        "⏰ Please wait, processing may take some time."
    ),

    "audio_ready_caption": "\n\n{bot_caption_prefix} <b>{bot_username}</b>",

    "help_text": (
        "❓ <b>Help & FAQ</b>\n\n"
        "• To download a book, audiobook, or comic, send me a Yandex Books link.\n"
        "• You can check your downloads and usage with the '📥 My Downloads' button.\n"
        "• To change the language, use the '🌐 Language' button.\n\n"
        "If you have other questions, feel free to ask!"
    ),

    "donate_prompt": (
        "⭐ Support the bot ⭐\n\n"
        "If you like this bot, you can support its development by donating stars! "
        "Choose a donation amount below:"
    ),

    "donate_10_stars": "⭐ Small tip (10 ⭐)",
    "donate_100_stars": "⭐ Supporter (100 ⭐)",
    "donate_300_stars": "⭐ Big thanks (300 ⭐)",
    "donate_500_stars": "⭐ Premium donation (500 ⭐)",

    "donation_title": "Support the bot ⭐",
    "donation_description": "If you like this bot, you can support development ❤️",
    "donation_thanks": "❤️ Thank you for your support!\nYou donated {stars} ⭐",

    "menu_hint": "You can use the menu below 👇",
    "btn_language": "🌐 Language",
    "btn_plan": "📥 My Downloads",
    "btn_help": "❓ Help",
    "btn_donate": "⭐ Donate",
    "btn_registration_request": "📝 Request registration",
    "registration_request_sent": "✅ Your request has been sent. Please wait for administrator approval.",
    "registration_request_pending": "⏳ Your request has already been sent and is awaiting administrator approval.",
    "registration_request_admin": (
        "📝 <b>New registration request</b>\n"
        "Name: {name}\n"
        "User: {username}\n"
        "Telegram ID: <code>{target_user_id}</code>"
    ),
    "registration_approve": "✅ Approve",
    "registration_reject": "❌ Reject",
    "registration_approved": "✅ Registration approved. The bot is now available.",
    "registration_rejected": "❌ Registration rejected. You can submit another request.",
}

# Backward-compatible names used by the current bot handlers.
START_MESSAGE = (
    TEXTS["start_welcome_back"]
    + "\n\n"
    + TEXTS["after_language_set"]
)
SEND_YANDEX_BOOKS_LINK = TEXTS["unsupported_platform"]
DOWNLOAD_STARTED = TEXTS["queue"]
DOWNLOAD_COMPLETE = "✅ Download link for the book:\n{url}"
DOWNLOAD_FAILED = TEXTS["failed_download"]
ACCESS_DENIED = "🚫 You are not allowed to use this bot."
QUEUE_FULL = (
    "🚫 Your download queue for the next 24 hours is full. "
    "Please try again later."
)
QUEUED = "⏳ Task added to the common queue."
