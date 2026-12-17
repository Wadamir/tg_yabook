import os
import shutil
import time
from html import escape
from pathlib import Path

import psutil

from bot.config.settings import settings
from bot.db.db import Database
from bot.i18n.service import get_text


def build_admin_stats_text(database: Database, language: str = "en") -> str:
    stats = database.get_admin_stats()
    return get_text(
        language,
        "admin_overview_stats",
        users=stats["users"],
        users_today=stats["users_today"],
        active_today=stats["active_today"],
        downloads_today=stats["downloads_today"],
        queued=stats["queued"],
        processing=stats["processing"],
        completed=stats["completed"],
        failed=stats["failed"],
        stars=stats["stars"],
        stars_label=get_text(language, "stars"),
    )


def build_users_stats_text(database: Database, language: str = "en") -> str:
    stats = database.get_admin_stats()
    top_users = database.get_user_stats()
    top_lines: list[str] = []
    for row in top_users:
        names = " ".join(
            value
            for value in (
                str(row["first_name"] or "").strip(),
                str(row["last_name"] or "").strip(),
            )
            if value
        ).strip()
        username = (
            f"@{str(row['username']).strip()}"
            if row["username"]
            else ""
        )
        identity = names or username
        fallback = f"<code>{escape(str(row['user_id']))}</code>"
        escaped_identity = escape(identity)
        top_lines.append(
            f"• {escaped_identity or fallback}: "
            f"{get_text(language, 'top_user_jobs', count=row['jobs'])}"
        )
    top_text = "\n".join(top_lines) or "—"
    return get_text(
        language,
        "admin_user_stats",
        users=stats["users"],
        users_today=stats["users_today"],
        active_today=stats["active_today"],
        top_users=top_text,
    )


def build_downloads_stats_text(database: Database, language: str = "en") -> str:
    stats = database.get_download_stats()
    total = int(stats["total"])
    failed = int(stats["failed"])
    failure_rate = round(failed / total * 100, 2) if total else 0.0
    return get_text(
        language,
        "admin_download_stats",
        total=stats["total"],
        today=stats["today"],
        queued=stats["queued"],
        processing=stats["processing"],
        completed=stats["completed"],
        failed=stats["failed"],
        failure_rate=failure_rate,
    )


def build_system_info_text(language: str = "en") -> str:
    uptime_seconds = 0.0
    try:
        uptime_seconds = float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        uptime_seconds = max(0.0, time.time() - psutil.boot_time())

    uptime_days, remainder = divmod(int(uptime_seconds), 86400)
    uptime_hours, remainder = divmod(remainder, 3600)
    uptime_minutes = remainder // 60
    uptime_text = get_text(
        language,
        "system_uptime",
        days=uptime_days,
        hours=uptime_hours,
        minutes=uptime_minutes,
    )

    memory = psutil.virtual_memory()
    bot_memory = psutil.Process(os.getpid()).memory_info().rss / 1024 / 1024
    disk_path = "/"
    disk = shutil.disk_usage(disk_path)
    disk_percent = round(disk.used / disk.total * 100, 1) if disk.total else 0.0

    return get_text(
        language,
        "system_info",
        uptime=uptime_text,
        cpu=psutil.cpu_percent(interval=None),
        memory=memory.percent,
        rss=bot_memory,
        disk=disk_percent,
        disk_path=escape(disk_path),
        environment=escape(settings.app_env),
    )
