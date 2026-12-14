import base64
import hashlib
import hmac
import time
from pathlib import Path
from urllib.parse import quote

from aiohttp import web

from bot.config.settings import settings


def _sign(relative_path: str, expires_at: int) -> str:
    payload = f"{expires_at}:{relative_path}".encode("utf-8")
    signature = hmac.new(
        settings.file_server_secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")


def build_signed_download_url(file_path: Path) -> str:
    books_dir = (
        Path(settings.yabook_dir) / settings.yabook_books_dir_name
    ).resolve()
    relative_path = file_path.resolve().relative_to(books_dir)
    encoded_path = quote(relative_path.as_posix(), safe="/")
    expires_at = int(time.time()) + settings.file_retention_seconds
    token = _sign(relative_path.as_posix(), expires_at)
    return (
        f"{settings.public_files_base_url.rstrip('/')}"
        f"/files/{expires_at}/{token}/{encoded_path}"
    )


async def serve_file(request: web.Request) -> web.FileResponse:
    expires_at_text = request.match_info["expires"]
    token = request.match_info["token"]
    relative_path = request.match_info["path"]
    try:
        expires_at = int(expires_at_text)
    except ValueError:
        raise web.HTTPForbidden

    if time.time() > expires_at:
        raise web.HTTPGone

    expected = _sign(relative_path, expires_at)
    if not hmac.compare_digest(token, expected):
        raise web.HTTPForbidden

    books_dir = (
        Path(settings.yabook_dir) / settings.yabook_books_dir_name
    ).resolve()
    file_path = (books_dir / relative_path).resolve()
    try:
        file_path.relative_to(books_dir)
    except ValueError:
        raise web.HTTPForbidden
    if not file_path.is_file():
        raise web.HTTPNotFound
    return web.FileResponse(file_path)


async def create_file_server() -> web.AppRunner:
    app = web.Application(client_max_size=1024)
    app.router.add_get(
        "/files/{expires:\\d+}/{token}/{path:.*}",
        serve_file,
    )
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8080)
    await site.start()
    return runner
