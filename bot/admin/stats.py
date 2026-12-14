import os
import shutil
import time
from pathlib import Path

import psutil

from bot.config.settings import settings
from bot.db.db import Database


def build_admin_stats_text(database: Database, language: str = "en") -> str:
    stats = database.get_admin_stats()
    if language == "ru":
        return (
            "📊 <b>Статистика администратора</b>\n\n"
            f"👥 Пользователи: <b>{stats['users']}</b>\n"
            f"🆕 Новых сегодня: <b>{stats['users_today']}</b>\n"
            f"🟢 Активных сегодня: <b>{stats['active_today']}</b>\n"
            f"📥 Сегодня задач: <b>{stats['downloads_today']}</b>\n"
            f"⏳ В очереди: <b>{stats['queued']}</b>\n"
            f"⚙️ Обрабатываются: <b>{stats['processing']}</b>\n"
            f"✅ Завершено: <b>{stats['completed']}</b>\n"
            f"❌ Ошибки: <b>{stats['failed']}</b>\n"
            f"⭐ Пожертвования: <b>{stats['stars']} Stars</b>"
        )
    return (
        "📊 <b>Administrator statistics</b>\n\n"
        f"👥 Users: <b>{stats['users']}</b>\n"
        f"🆕 New today: <b>{stats['users_today']}</b>\n"
        f"🟢 Active today: <b>{stats['active_today']}</b>\n"
        f"📥 Jobs today: <b>{stats['downloads_today']}</b>\n"
        f"⏳ Queued: <b>{stats['queued']}</b>\n"
        f"⚙️ Processing: <b>{stats['processing']}</b>\n"
        f"✅ Completed: <b>{stats['completed']}</b>\n"
        f"❌ Failed: <b>{stats['failed']}</b>\n"
        f"⭐ Donations: <b>{stats['stars']} Stars</b>"
    )


def build_users_stats_text(database: Database, language: str = "en") -> str:
    stats = database.get_admin_stats()
    top_users = database.get_user_stats()
    top_lines: list[str] = []
    for row in top_users:
        names = " ".join(
            value
            for value in (
                row["first_name"],
                row["last_name"],
            )
            if value
        ).strip()
        username = f"@{row['username']}" if row["username"] else ""
        identity = " | ".join(value for value in (names, username) if value)
        fallback = f"<code>{row['user_id']}</code>"
        top_lines.append(
            f"• {identity or fallback}: "
            f"{row['jobs']} jobs"
        )
    top_text = "\n".join(top_lines) or "—"
    if language == "ru":
        return (
            "👥 <b>Статистика пользователей</b>\n\n"
            f"Всего пользователей: <b>{stats['users']}</b>\n"
            f"Новых сегодня: <b>{stats['users_today']}</b>\n"
            f"Активных сегодня: <b>{stats['active_today']}</b>\n\n"
            f"<b>Топ пользователей</b>\n{top_text}"
        )
    return (
        "👥 <b>User statistics</b>\n\n"
        f"Registered users: <b>{stats['users']}</b>\n"
        f"New today: <b>{stats['users_today']}</b>\n"
        f"Active today: <b>{stats['active_today']}</b>\n\n"
        f"<b>Top users</b>\n{top_text}"
    )


def build_downloads_stats_text(database: Database, language: str = "en") -> str:
    stats = database.get_download_stats()
    total = int(stats["total"])
    failed = int(stats["failed"])
    failure_rate = round(failed / total * 100, 2) if total else 0.0
    if language == "ru":
        return (
            "📥 <b>Статистика загрузок</b>\n\n"
            f"Всего: <b>{stats['total']}</b>\n"
            f"Сегодня: <b>{stats['today']}</b>\n"
            f"В очереди: <b>{stats['queued']}</b>\n"
            f"Обрабатываются: <b>{stats['processing']}</b>\n"
            f"Завершено: <b>{stats['completed']}</b>\n"
            f"Ошибки: <b>{stats['failed']}</b>\n"
            f"Процент ошибок: <b>{failure_rate}%</b>"
        )
    return (
        "📥 <b>Download statistics</b>\n\n"
        f"Total: <b>{stats['total']}</b>\n"
        f"Today: <b>{stats['today']}</b>\n"
        f"Queued: <b>{stats['queued']}</b>\n"
        f"Processing: <b>{stats['processing']}</b>\n"
        f"Completed: <b>{stats['completed']}</b>\n"
        f"Failed: <b>{stats['failed']}</b>\n"
        f"Failure rate: <b>{failure_rate}%</b>"
    )


def build_system_info_text() -> str:
    uptime_seconds = 0.0
    try:
        uptime_seconds = float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        uptime_seconds = max(0.0, time.time() - psutil.boot_time())

    uptime_days, remainder = divmod(int(uptime_seconds), 86400)
    uptime_hours, remainder = divmod(remainder, 3600)
    uptime_minutes = remainder // 60
    uptime_text = f"{uptime_days}d {uptime_hours}h {uptime_minutes}m"

    memory = psutil.virtual_memory()
    bot_memory = psutil.Process(os.getpid()).memory_info().rss / 1024 / 1024
    disk_path = str(Path(settings.yabook_dir))
    if not Path(disk_path).exists():
        disk_path = "/"
    disk = shutil.disk_usage(disk_path)
    disk_percent = round(disk.used / disk.total * 100, 1) if disk.total else 0.0

    return (
        "⚙️ <b>System Information</b>\n"
        f"Uptime: {uptime_text}\n"
        f"CPU Usage: {psutil.cpu_percent(interval=None):.1f}%\n"
        f"Memory Usage: {memory.percent:.1f}% "
        f"(Bot RSS: {bot_memory:.1f} MB)\n"
        f"Disk Space: {disk_percent:.1f}% used ({disk_path})\n"
        f"Environment: {settings.app_env}"
    )
