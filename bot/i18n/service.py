from bot.i18n import ba, en, ru

LANGS = {
    "ba": {
        "texts": ba.TEXTS,
        "label": "Башҡортса",
        "flag": "🇸🇱",
    },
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
    selected = (
        language
        if language is not None and is_supported_lang(language)
        else DEFAULT_LANG
    )
    texts = LANGS[selected]["texts"]
    text = texts.get(key)
    if text is None:
        text = LANGS[DEFAULT_LANG]["texts"].get(key)
    if text is None:
        return f"Missing text key: {key}"
    try:
        return text.format(**kwargs)
    except KeyError as exc:
        return f"Missing text placeholder: {exc}"
