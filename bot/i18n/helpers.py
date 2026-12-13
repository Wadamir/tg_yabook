from bot.db.db import Database
from bot.i18n.service import get_text

database: Database | None = None


def configure_i18n(db: Database) -> None:
    global database
    database = db


def tr_user(user_id: int, key: str, **kwargs: object) -> str:
    language = database.get_user_language(user_id) if database is not None else "en"
    return get_text(language, key, **kwargs)
