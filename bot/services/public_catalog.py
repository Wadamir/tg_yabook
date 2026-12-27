"""Read-only, unauthenticated Yandex Books catalogue; no download or login API."""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

import aiohttp

BASE = "https://books.yandex.ru"
MAX_HTML = 2_500_000
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
VIRTUAL = re.compile(
    r"виртуальн\w*\s+рассказчик|нейроозвуч|синтезированн\w*\s+голос|virtual\s+narrator|text.to.speech",
    re.IGNORECASE,
)


class CatalogueUnavailable(RuntimeError):
    pass


def official_card(raw: str) -> str | None:
    """Only public exact-host catalogue cards, not players, files, or arbitrary URLs."""
    try:
        u = urlsplit(urljoin(BASE, raw))
        if u.scheme != "https" or u.netloc != "books.yandex.ru":
            return None
        if not re.fullmatch(r"/(books|audiobooks|audio|comicbooks)/[A-Za-z0-9_-]+/?", u.path):
            return None
        return BASE + u.path.rstrip("/")
    except (ValueError, TypeError):
        return None


def clean(value: object, max_len: int = 300) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:max_len]


def names(value: object) -> str:
    if isinstance(value, (str, dict)):
        value = [value]
    if not isinstance(value, list):
        return ""
    return ", ".join(
        filter(None, (clean(v.get("name") if isinstance(v, dict) else v, 120) for v in value))
    )[:250]


def cover_url(raw: object) -> str:
    if not isinstance(raw, str):
        return ""
    try:
        u = urlsplit(raw)
        if (
            u.scheme == "https"
            and u.netloc == "api.bookmate.ru"
            and u.path.startswith("/assets/")
            and "covers/" in u.path
        ):
            return raw[:500]
    except ValueError:
        pass
    return ""


def jsonld_kinds(value: object) -> set[str]:
    """schema.org @type may be a string or a list, including several types."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return set()
    return {clean(v, 40) for v in value if isinstance(v, str)} & {"Book", "Audiobook"}


@dataclass(frozen=True)
class Card:
    title: str
    author: str
    url: str
    kind: str  # text, audio, virtual, audio_unverified
    narrator: str = ""
    cover: str = ""
    duration: str = ""
    publisher: str = ""
    genres: tuple[str, ...] = ()
    age: str = ""
    description: str = ""  # for local metadata only; UI shows a brief excerpt
    virtual_available: bool = False
    pages: str = ""
    language: str = ""
    translator: str = ""
    rights_holder: str = ""
    first_publication_year: str = ""
    isbn: str = ""


def classify(url: str, narrator: str, badges: str = "") -> str:
    path = urlsplit(url).path
    if path.startswith("/audio/"):
        # Yandex uses these pages for audio versions with virtual narration;
        # never promote them to a confirmed studio audiobook.
        return "virtual"
    if path.startswith(("/books/", "/comicbooks/")):
        return "text"
    if VIRTUAL.search(narrator + " " + badges):
        return "virtual"
    if path.startswith("/audiobooks/") and narrator:
        return "audio"
    return "audio_unverified"


class SearchParser(HTMLParser):
    """Keep only public rendered book/audiobook result cards; ignore user/profile results."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str]] = []
        self.card: dict[str, list[str] | str] | None = None
        self.cards: list[Card] = []
        self.seen: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = dict(attrs)
        key = d.get("data-test-id") or ""
        if key == "SNIPPET" and self.card is None:
            self.card = {
                "url": "",
                "cover": "",
                "title": [],
                "author": [],
                "narrator": [],
                "badges": [],
            }
        regions = [x[1] for x in self.stack] + [key]
        if self.card is not None:
            if tag == "a" and "SNIPPET_TITLE" in regions:
                self.card["url"] = official_card(d.get("href") or "") or ""
            elif tag == "img" and "COVER" in regions:
                pic = cover_url(d.get("src"))
                if pic:
                    self.card["cover"] = pic
        if tag not in VOID:
            self.stack.append((tag, key))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self.card is None:
            return
        value = clean(data)
        if not value:
            return
        tags = [x[0] for x in self.stack]
        regions = [x[1] for x in self.stack]
        if "script" in tags or "style" in tags:
            return
        field = None
        if "SNIPPET_TITLE" in regions and "a" in tags:
            field = "title"
        elif "SNIPPET_NARRATORS" in regions and "a" in tags:
            field = "narrator"
        elif "SNIPPET_AUTHORS" in regions and "a" in tags:
            field = "author"
        elif "SNIPPET_DETAILS" in regions:
            field = "badges"
        if field:
            self.card[field].append(value)  # type: ignore[union-attr]

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] != tag:
                continue
            closing = self.stack[i:]
            del self.stack[i:]
            if self.card is not None and any(x[1] == "SNIPPET" for x in closing):
                c, self.card = self.card, None
                url = str(c["url"])
                title = clean(" ".join(c["title"]))
                if url and title and url not in self.seen:
                    self.seen.add(url)
                    narrator = clean(" ".join(c["narrator"]))
                    badges = " ".join(c["badges"])
                    self.cards.append(
                        Card(
                            title,
                            clean(" ".join(c["author"])),
                            url,
                            classify(url, narrator, badges),
                            narrator,
                            str(c["cover"]),
                            virtual_available=bool(VIRTUAL.search(badges)),
                        )
                    )
            break


class DetailParser(HTMLParser):
    """Read the public schema.org JSON-LD and only the visible virtual narrator badge."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.capture = False
        self.buffer: list[str] = []
        self.documents: list[dict] = []
        self.virtual = False
        self.info: list[str] | None = None
        self.fields: dict[str, str] = {}
        self.stack: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = dict(attrs)
        if d.get("data-test-id") == "CONTENT_INFO_ITEM":
            self.info = []
        if tag == "script" and d.get("type") == "application/ld+json":
            self.capture = True
            self.buffer = []
        if tag not in VOID:
            self.stack.append((tag, d.get("data-test-id") or ""))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self.capture:
            self.buffer.append(data)
        elif self.info is not None:
            if any(t in {"script", "style"} for t, _ in self.stack):
                return
            if data.strip():
                self.info.append(data.strip())
                # Accumulated text catches a badge split across nested spans.
                if VIRTUAL.search(" ".join(self.info)):
                    self.virtual = True
        elif (
            any(
                k
                in {
                    "CONTENT_HEADER",
                    "CONTENT_PREVIEW",
                    "CONTENT_INFO_ITEM",
                    "CONTENT_TOPICS_SLUG",
                    "CONTENT_SYNC_TABS",
                    "CONTENT_PPD_ACCESS_LABEL",
                }
                for _, k in self.stack
            )
            and not any(t in {"script", "style"} for t, _ in self.stack)
            and VIRTUAL.search(data)
        ):
            self.virtual = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self.capture:
            self.capture = False
            try:
                d = json.loads("".join(self.buffer))
                docs = (
                    d
                    if isinstance(d, list)
                    else d.get("@graph", [d])
                    if isinstance(d, dict)
                    else []
                )
                self.documents.extend(x for x in docs if isinstance(x, dict))
            except (ValueError, TypeError):
                pass
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                if self.info is not None and any(
                    k == "CONTENT_INFO_ITEM" for _, k in self.stack[i:]
                ):
                    label, sep, value = " ".join(self.info).partition(":")
                    if sep:
                        self.fields[label.strip().casefold()] = clean(value, 200)
                    self.info = None
                del self.stack[i:]
                break


def parse_search(html: str) -> list[Card]:
    p = SearchParser()
    p.feed(html)
    p.close()
    return p.cards


def parse_detail(html: str, url: str) -> Card | None:
    p = DetailParser()
    p.feed(html)
    p.close()
    for d in p.documents:
        # Unknown and multi-valued @type entries are skipped, not fatal.
        if not jsonld_kinds(d.get("@type")):
            continue
        actual = official_card(str(d.get("url") or ""))
        if not actual or actual != official_card(url):
            continue
        title = clean(d.get("name"))
        if not title:
            continue
        # A visible "Чтец:" field is publisher-confirmed metadata, so it is a
        # safe fallback when JSON-LD has no readBy; virtual narration still wins.
        narrator = names(d.get("readBy")) or p.fields.get("чтец", "")
        genres = d.get("genre", [])
        if isinstance(genres, str):
            genres = [genres]
        genres = (
            tuple(clean(x, 80) for x in genres if isinstance(x, str))
            if isinstance(genres, list)
            else ()
        )
        virtual = p.virtual or bool(VIRTUAL.search(" ".join(genres) + " " + narrator))
        typ = classify(
            actual,
            narrator,
            "Виртуальный рассказчик"
            if virtual and actual.startswith(BASE + "/audiobooks/")
            else "",
        )
        description = clean(d.get("description"), 1001)
        if len(description) > 1000:
            description = description[:999].rstrip() + "…"
        return Card(
            title,
            names(d.get("author")),
            actual,
            typ,
            narrator,
            cover_url(d.get("image")),
            clean(d.get("duration"), 50),
            names(d.get("publisher")),
            genres,
            clean(d.get("contentRating"), 30),
            description,
            virtual,
            pages=clean(str(d.get("numberOfPages") or p.fields.get("бумажных страниц", "")), 30),
            language=clean(d.get("inLanguage"), 30),
            translator=names(d.get("translator")) or p.fields.get("переводчик", ""),
            rights_holder=p.fields.get("правообладатель", ""),
            first_publication_year=p.fields.get("год первого издания", ""),
            isbn=clean(d.get("isbn"), 30) or p.fields.get("isbn", ""),
        )
    return None


_cache: dict[str, tuple[float, object]] = {}
# The semaphore must belong to the running event loop: a module-level one is
# reused across asyncio.run() calls (tests) and raises RuntimeError once two
# coroutines actually contend for it.
_sem: tuple[asyncio.AbstractEventLoop, asyncio.Semaphore] | None = None


def _semaphore() -> asyncio.Semaphore:
    global _sem
    loop = asyncio.get_running_loop()
    if _sem is None or _sem[0] is not loop:
        _sem = (loop, asyncio.Semaphore(2))
    return _sem[1]


async def fetch_public(url: str) -> str:
    # No account cookies, token, hidden service endpoints, CDN audio, redirects,
    # or inherited proxy/netrc settings (queries must go directly to the catalogue).
    if not (official_card(url) or url.startswith(BASE + "/search/all/")):
        raise CatalogueUnavailable("Not a public catalogue URL")
    async with _semaphore():
        try:
            timeout = aiohttp.ClientTimeout(total=18)
            async with (
                aiohttp.ClientSession(
                    timeout=timeout,
                    trust_env=False,
                    cookie_jar=aiohttp.DummyCookieJar(),
                    headers={"Accept": "text/html", "User-Agent": "YabookGroupCatalogue/1.0"},
                ) as session,
                session.get(url, allow_redirects=False) as response,
            ):
                if response.status != 200 or "text/html" not in response.headers.get(
                    "Content-Type", ""
                ):
                    raise CatalogueUnavailable(f"Catalogue HTTP {response.status}")
                chunks = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    chunks.extend(chunk)
                    if len(chunks) > MAX_HTML:
                        raise CatalogueUnavailable("Catalogue response too large")
                return chunks.decode("utf-8", "replace")
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise CatalogueUnavailable("Public catalogue unavailable") from exc


def valid_search_query(query: str) -> bool:
    """Only literary text; do not forward links or long numerical identifiers."""
    return bool(
        query
        and len(query) <= 160
        and any(c.isalpha() for c in query)
        and not re.search(
            r"[a-z][a-z0-9+.-]*://|@|[\r\n]|\d{6,}|\bISBN(?:-1[03])?\b", query, re.IGNORECASE
        )
    )


async def search(query: str) -> list[Card]:
    if not valid_search_query(query):
        return []
    query = clean(query, 160)
    url = BASE + "/search/all/" + quote(query, safe="")
    now = time.monotonic()
    if url in _cache and now - _cache[url][0] < 300:
        entry = _cache.pop(url)  # refresh the key position -> LRU
        _cache[url] = entry
        return entry[1]  # type: ignore[return-value]
    cards = parse_search(await fetch_public(url))[:7]
    _cache.pop(url, None)
    if len(_cache) >= 100:
        _cache.pop(next(iter(_cache)))
    _cache[url] = (now, cards)
    return cards


async def detail(url: str) -> Card | None:
    valid = official_card(url)
    if not valid:
        return None
    # An /audio/ page is a virtual audio version; never request a player.
    if urlsplit(valid).path.startswith("/audio/"):
        return None
    return parse_detail(await fetch_public(valid), valid)
