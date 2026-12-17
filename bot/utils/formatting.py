from collections.abc import Callable


def truncate_text_by_words(
    text: str,
    max_length: int,
    ellipsis: str = "...",
) -> str:
    text = text.strip()
    if max_length <= 0:
        return ""
    if len(text) <= max_length:
        return text

    ellipsis_length = len(ellipsis)
    available_length = max_length - ellipsis_length
    if available_length <= 0:
        return ellipsis[:max_length]

    candidate = text[:available_length].rstrip()
    last_space = candidate.rfind(" ")
    if last_space > 0:
        candidate = candidate[:last_space].rstrip()

    if not candidate:
        candidate = text[:available_length].rstrip()
    return f"{candidate}{ellipsis}"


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
