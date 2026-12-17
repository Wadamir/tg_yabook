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


def convert_books_url_to_audio(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path.rstrip("/")
    marker = "/books/"
    if marker in path:
        path = path.replace(marker, "/audio/", 1)
    elif path.startswith("/audiobooks/"):
        path = path.replace("/audiobooks/", "/audio/", 1)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, "", ""))


def build_yandex_audio_candidates(url: str) -> list[str]:
    parts = urlsplit(canonicalize_yandex_url(url))
    path = parts.path.rstrip("/")

    for prefix in ("/books/", "/audiobooks/", "/comicbooks/", "/audio/"):
        if path.startswith(prefix):
            slug = path[len(prefix):]
            if slug:
                return [
                    urlunsplit((
                        parts.scheme,
                        parts.netloc,
                        f"/audiobooks/{slug}",
                        "",
                        "",
                    )),
                    urlunsplit((
                        parts.scheme,
                        parts.netloc,
                        f"/audio/{slug}",
                        "",
                        "",
                    )),
                ]
    return [canonicalize_yandex_url(url)]


def build_audio_and_audiobooks_urls(url: str) -> tuple[str, str]:
    parts = urlsplit(canonicalize_yandex_url(url))
    path = parts.path.rstrip("/")

    slug = None
    for prefix in ("/books/", "/audiobooks/", "/comicbooks/", "/audio/"):
        if path.startswith(prefix):
            slug = path[len(prefix):].strip("/")
            break
    if slug is None:
        return canonicalize_yandex_url(url), canonicalize_yandex_url(url)

    audio_url = urlunsplit((
        parts.scheme,
        parts.netloc,
        f"/audio/{slug}",
        "",
        "",
    ))
    audiobooks_url = urlunsplit((
        parts.scheme,
        parts.netloc,
        f"/audiobooks/{slug}",
        "",
        "",
    ))
    return audio_url, audiobooks_url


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
