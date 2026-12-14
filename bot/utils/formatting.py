from collections.abc import Callable


def format_retention(
    language: str,
    seconds: int,
    tr_text: Callable[..., str],
) -> str:
    hours = seconds / 3600
    if hours == 1:
        return tr_text(language, "retention_1_hour")
    if hours == 24:
        return tr_text(language, "retention_24_hours")
    return tr_text(language, "retention_hours", hours=f"{hours:g}")


def format_duration(
    language: str,
    seconds: int,
    tr_text: Callable[..., str],
) -> str:
    hours, remainder = divmod(max(0, int(seconds)), 3600)
    minutes = remainder // 60
    return tr_text(
        language,
        "duration_hours_minutes",
        hours=hours,
        minutes=minutes,
    )
