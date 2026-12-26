from bot.config.settings import settings

database = None


def configure_access(db) -> None:
    global database
    database = db


def parse_user_ids(value: str | None) -> set[int]:
    return {
        int(item.strip())
        for item in (value or "").replace(",", " ").split()
        if item.strip().isdigit()
    }


def is_allowed_user(user_id: int) -> bool:
    admin_ids = parse_user_ids(settings.bot_admin_id)
    allowed_ids = parse_user_ids(settings.allowed_user_ids)
    if user_id in admin_ids or user_id in allowed_ids:
        return True
    if database is not None:
        return database.get_user_role(user_id) in {"user", "admin"}
    return False


def is_admin_user(user_id: int) -> bool:
    if user_id in parse_user_ids(settings.bot_admin_id):
        return True
    return database is not None and database.get_user_role(user_id) == "admin"


def get_user_role(user_id: int) -> str:
    if database is None:
        return "admin" if is_admin_user(user_id) else "newbie"
    role = database.get_user_role(user_id)
    if role == "newbie" and is_admin_user(user_id):
        return "admin"
    return role
