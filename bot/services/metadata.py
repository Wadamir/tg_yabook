import aiohttp

from bot.config.settings import settings


class YabookMetadataService:
    async def get_metadata(self, url: str) -> dict | None:
        timeout = aiohttp.ClientTimeout(total=180)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                f"{settings.downloader_url.rstrip('/')}/metadata",
                json={"url": url},
                headers={
                    "Authorization": f"Bearer {settings.downloader_api_token}",
                },
            ) as response:
                payload = await response.json()
                if response.status != 200:
                    return None
                metadata = payload.get("metadata")
                return metadata if isinstance(metadata, dict) else None
