from collections.abc import Callable


def format_duration(
    language: str,
    seconds: int,
    tr_text: Callable[..., str],
) -> str:
    hours, remainder = divmod(max(0, int(seconds)), 3600)
    minutes = remainder // 60
    if hours == 0:
        return tr_text(
            language,
            "duration_minutes",
            minutes=minutes,
        )
    if minutes == 0:
        return tr_text(
            language,
            "duration_hours",
            hours=hours,
        )
    return tr_text(
        language,
        "duration_hours_minutes",
        hours=hours,
        minutes=minutes,
    )
