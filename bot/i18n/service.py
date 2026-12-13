from bot.i18n import en, ru

LANGS = {
    "ru": {
        "texts": ru.TEXTS,
        "label": "Русский",
        "flag": "🇷🇺",
    },
    "en": {
        "texts": en.TEXTS,
        "label": "English",
        "flag": "🇬🇧",
    },
}

DEFAULT_LANG = "en"


def is_supported_lang(language: str) -> bool:
    return language in LANGS


def get_text(language: str | None, key: str, **kwargs: object) -> str:
    selected = language if is_supported_lang(language or "") else DEFAULT_LANG
    text = LANGS[selected]["texts"].get(key)
    if text is None:
        text = LANGS[DEFAULT_LANG]["texts"].get(key)
    if text is None:
        return f"Missing text key: {key}"
    try:
        return text.format(**kwargs)
    except KeyError as exc:
        return f"Missing text placeholder: {exc}"
