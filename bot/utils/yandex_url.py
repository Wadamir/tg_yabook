from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import aiohttp

from bot.config.settings import settings


def canonicalize_yandex_url(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, "", ""))


def extract_yandex_slug(url: str) -> str | None:
    path = urlsplit(url).path.rstrip("/")
    for prefix in ("/books/", "/audiobooks/", "/comicbooks/", "/audio/"):
        if path.startswith(prefix):
            slug = path[len(prefix):].strip("/")
            if slug:
                return slug
    return None


def content_type_from_source_kind(source_kind: str) -> str | None:
    """Map a YaBooks URL source kind to a downloader library content_type."""
    value = str(source_kind or "").strip().lower()
    if value in {"audiobooks", "audio"}:
        return "audiobook"
    if value == "books":
        return "book"
    if value == "comicbooks":
        return "comicbook"
    return None


def content_type_for_url(url: str) -> str | None:
    """Derive the library content_type for a YaBooks URL."""
    _, source_kind = build_download_url_candidate(url)
    return content_type_from_source_kind(source_kind)


def build_download_url_candidate(url: str) -> tuple[str, str]:
    parts = urlsplit(canonicalize_yandex_url(url))
    path = parts.path.rstrip("/")

    slug = None
    source_kind = "unknown"
    for prefix in ("/books/", "/audiobooks/", "/comicbooks/", "/audio/"):
        if path.startswith(prefix):
            slug = path[len(prefix):].strip("/")
            source_kind = prefix.strip("/")
            break

    if slug is None:
        return canonicalize_yandex_url(url), source_kind

    if source_kind in {"books", "comicbooks"}:
        return canonicalize_yandex_url(url), source_kind

    audiobooks_url = urlunsplit((
        parts.scheme,
        parts.netloc,
        f"/audiobooks/{slug}",
        "",
        "",
    ))
    return (
        audiobooks_url,
        source_kind,
    )


def extract_url_parameters(url: str) -> dict[str, str]:
    parameters: dict[str, str] = {}
    allowed_keys = {
        key.strip().lower()
        for key in settings.download_parameter_keys.split(",")
        if key.strip()
    }
    for key, value in parse_qsl(urlsplit(url).query, keep_blank_values=True):
        if key.lower() in allowed_keys:
            parameters[key] = value
    return parameters


def add_parameter_to_url(
    canonical_url: str,
    key: str,
    value: str,
) -> str:
    parts = urlsplit(canonical_url)
    query = urlencode([(key, value)])
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


async def check_audio_url(
    url: str,
    timeout_seconds: float = 10,
) -> tuple[bool, int | None, str | None]:
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(
                url,
                allow_redirects=True,
                headers={"Range": "bytes=0-0"},
            ) as response:
                final_url = str(response.url)
                if response.status in {404, 410}:
                    return False, response.status, final_url
                if response.status < 400:
                    final_path = urlsplit(final_url).path.rstrip("/")
                    available = (
                        "/audio/" in final_path
                        or "/audiobooks/" in final_path
                    )
                    return available, response.status, final_url
                return False, response.status, final_url
        except aiohttp.ClientError:
            return False, None, None


def build_books_url_candidate(url: str) -> str | None:
    parts = urlsplit(canonicalize_yandex_url(url))
    path = parts.path.rstrip("/")
    for prefix in ("/books/", "/audiobooks/", "/comicbooks/", "/audio/"):
        if path.startswith(prefix):
            slug = path[len(prefix):].strip("/")
            if not slug:
                return None
            return urlunsplit((
                parts.scheme,
                parts.netloc,
                f"/books/{slug}",
                "",
                "",
            ))
    return None


async def check_download_url(
    url: str,
    timeout_seconds: float = 10,
) -> tuple[bool, int | None, str | None]:
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(
                url,
                allow_redirects=True,
                headers={"Range": "bytes=0-0"},
            ) as response:
                final_url = str(response.url)
                if response.status in {404, 410}:
                    return False, response.status, final_url
                if response.status < 400:
                    final_path = urlsplit(final_url).path.rstrip("/")
                    return "/books/" in final_path, response.status, final_url
                return False, response.status, final_url
        except aiohttp.ClientError:
            return False, None, None
