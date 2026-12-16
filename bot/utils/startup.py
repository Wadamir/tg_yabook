import asyncio
from pathlib import Path
from urllib.parse import urlparse

import aiohttp
from loguru import logger

from bot.config.settings import settings


class StartupCheckError(RuntimeError):
    pass


async def verify_http_files_server() -> None:
    base_url = settings.public_files_base_url
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise StartupCheckError(
            f"PUBLIC_FILES_BASE_URL is invalid: {base_url}"
        )

    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(base_url.rstrip("/") + "/") as response:
                if response.status not in {200, 403, 404}:
                    raise StartupCheckError(
                        f"Files server returned HTTP {response.status}"
                    )
        except aiohttp.ClientError as exc:
            raise StartupCheckError(
                f"Could not reach files server at {base_url}"
            ) from exc


async def verify_yabooks_api() -> None:
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(
                f"{settings.yabook_api_url.rstrip('/')}/"
            ) as response:
                if response.status not in {200, 404}:
                    raise StartupCheckError(
                        f"Downloader service returned HTTP {response.status}"
                    )
        except aiohttp.ClientError as exc:
            raise StartupCheckError(
                f"Could not reach YaBooks API at {settings.yabook_api_url}"
            ) from exc
    logger.info(
        "Yabook startup check: API={} reachable [success]",
        settings.yabook_api_url,
    )


def verify_local_dependencies() -> None:
    yabook_dir = Path(settings.yabook_dir)
    mybooks_dir = yabook_dir / settings.yabook_books_dir_name
    mybooks_dir.mkdir(parents=True, exist_ok=True)

    if not mybooks_dir.is_dir():
        raise StartupCheckError(
            f"Configured books directory is not accessible: {mybooks_dir}"
        )
    probe_path = mybooks_dir / ".bot-write-test"
    try:
        probe_path.write_text("ok", encoding="utf-8")
        probe_path.unlink()
    except OSError as exc:
        raise StartupCheckError(
            f"Configured books directory is not writable: {mybooks_dir}"
        ) from exc
    logger.info(
        "Yabook startup check: books directory={} [success]",
        mybooks_dir,
    )

async def verify_startup_dependencies() -> None:
    await asyncio.to_thread(verify_local_dependencies)
    await verify_http_files_server()
    await verify_yabooks_api()
    logger.info(
        "Yabook startup check: files server={} reachable [success]",
        settings.public_files_base_url,
    )
