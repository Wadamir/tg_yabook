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


async def verify_downloader_service() -> None:
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(
                f"{settings.downloader_url.rstrip('/')}/"
            ) as response:
                if response.status not in {200, 404}:
                    raise StartupCheckError(
                        f"Downloader service returned HTTP {response.status}"
                    )
        except aiohttp.ClientError as exc:
            raise StartupCheckError(
                f"Could not reach downloader service at {settings.downloader_url}"
            ) from exc
    logger.info(
        "Yabook startup check: downloader service={} reachable [success]",
        settings.downloader_url,
    )


def verify_local_dependencies() -> None:
    yabook_dir = Path(settings.yabook_dir)
    mybooks_dir = yabook_dir / settings.yabook_books_dir_name
    mybooks_dir.mkdir(parents=True, exist_ok=True)

    if not mybooks_dir.is_dir():
        raise StartupCheckError(
            f"Configured books directory is not accessible: {mybooks_dir}"
        )
    logger.info(
        "Yabook startup check: books directory={} [success]",
        mybooks_dir,
    )

    if settings.downloader_file_log_enabled:
        log_dir = yabook_dir / "logs" / "downloader"
        log_dir.mkdir(parents=True, exist_ok=True)
        test_path = log_dir / ".startup-write-test"
        try:
            test_path.write_text("ok", encoding="utf-8")
            test_path.unlink()
        except OSError as exc:
            raise StartupCheckError(
                f"Downloader log directory is not writable: {log_dir}"
            ) from exc
        logger.info(
            "Yabook startup check: downloader log directory={} writable [success]",
            log_dir,
        )



async def verify_startup_dependencies() -> None:
    await asyncio.to_thread(verify_local_dependencies)
    await verify_http_files_server()
    await verify_downloader_service()
    logger.info(
        "Yabook startup check: files server={} reachable [success]",
        settings.public_files_base_url,
    )
