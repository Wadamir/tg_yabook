import asyncio
from pathlib import Path
from urllib.parse import urlparse

import aiohttp
import docker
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
                if response.status not in {200, 403}:
                    raise StartupCheckError(
                        f"Files server returned HTTP {response.status}"
                    )
        except aiohttp.ClientError as exc:
            raise StartupCheckError(
                f"Could not reach files server at {base_url}"
            ) from exc


def verify_local_dependencies() -> None:
    yabook_dir = Path(settings.yabook_dir)
    mybooks_dir = yabook_dir / "MyBooks"
    mybooks_dir.mkdir(parents=True, exist_ok=True)

    if not mybooks_dir.is_dir():
        raise StartupCheckError(
            f"MyBooks directory is not accessible: {mybooks_dir}"
        )
    logger.info(
        "Yabook startup check: MyBooks directory=%s [success]",
        mybooks_dir,
    )

    try:
        client = docker.from_env()
    except docker.errors.DockerException as exc:
        raise StartupCheckError("Could not connect to Docker socket") from exc

    try:
        client.ping()
        logger.info(
            "Yabook startup check: Docker daemon reachable [success]"
        )
        try:
            image = client.images.get(settings.yabook_image)
            logger.info(
                "Yabook startup check: image %s available id=%s [success]",
                settings.yabook_image,
                image.short_id,
            )
        except docker.errors.ImageNotFound as exc:
            raise StartupCheckError(
                f"Docker image {settings.yabook_image} was not found"
            ) from exc
    finally:
        client.close()


async def verify_startup_dependencies() -> None:
    await asyncio.to_thread(verify_local_dependencies)
    await verify_http_files_server()
    logger.info(
        "Yabook startup check: files server=%s reachable [success]",
        settings.public_files_base_url,
    )
