import asyncio
import aiohttp
from loguru import logger

from bot.config.settings import settings


class StartupCheckError(RuntimeError):
    pass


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


async def verify_startup_dependencies() -> None:
    await verify_yabooks_api()
