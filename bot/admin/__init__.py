"""
Admin-related functionality.

Contains handlers, services or helpers
used for bot administration and moderation.
"""

from bot.admin.stats import (
    build_admin_stats_text,
    build_downloads_stats_text,
    build_system_info_text,
    build_users_stats_text,
)

__all__ = [
    "build_admin_stats_text",
    "build_downloads_stats_text",
    "build_system_info_text",
    "build_users_stats_text",
]
