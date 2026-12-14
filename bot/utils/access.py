from bot.config.settings import settings


def parse_user_ids(value: str) -> set[int]:
    return {
        int(item.strip())
        for item in value.replace(",", " ").split()
        if item.strip().isdigit()
    }


def is_allowed_user(user_id: int) -> bool:
    admin_ids = parse_user_ids(settings.bot_admin_id)
    allowed_ids = parse_user_ids(settings.allowed_user_ids)
    return user_id in admin_ids or user_id in allowed_ids


def is_admin_user(user_id: int) -> bool:
    return user_id in parse_user_ids(settings.bot_admin_id)
