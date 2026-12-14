import asyncio
import json
from pathlib import Path
from collections.abc import Callable
from dataclasses import dataclass

import aiohttp
from loguru import logger

from bot.config.settings import settings


class DownloaderLinkRecognitionError(RuntimeError):
    pass


@dataclass(frozen=True)
class DownloadResult:
    file_path: Path
    progress_code: str = "reading_info"
    title: str | None = None
    author: str | None = None
    rating: str | None = None
    description: str | None = None
    cover_url: str | None = None
    series: str | None = None
    publisher: str | None = None
    isbn: str | None = None
    genres: str | None = None
    year: str | None = None
    duration: str | None = None
    narrator: str | None = None
    reviews: str | None = None
    metadata: dict | None = None


class YabookDownloaderService:
    def __init__(self):
        self.yabook_dir = Path(settings.yabook_dir)
        self.books_dir = self.yabook_dir / settings.yabook_books_dir_name

    async def cancel_downloads(self) -> list[str]:
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                f"{settings.downloader_url.rstrip('/')}/cancel",
                headers={
                    "Authorization": f"Bearer {settings.downloader_api_token}",
                },
            ) as response:
                if response.status != 200:
                    return []
                payload = await response.json()
                cancelled = payload.get("cancelled")
                return cancelled if isinstance(cancelled, list) else []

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

    def download_book(
        self,
        url: str,
        progress_callback: Callable[[str, int | None, int | None], None] | None = None,
        metadata_callback: Callable[[dict], None] | None = None,
    ) -> DownloadResult:
        """Run the downloader sidecar and return the downloaded M4B path."""
        logger.info(
            "[downloader-start] image={} yabook_dir={} url={}",
            settings.yabook_image,
            self.yabook_dir,
            url,
        )
        self.books_dir.mkdir(parents=True, exist_ok=True)

        async def run_download() -> dict:
            timeout = aiohttp.ClientTimeout(total=settings.download_timeout)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                try:
                    async with session.post(
                        f"{settings.downloader_url.rstrip('/')}/download/stream",
                        json={"url": url},
                        headers={
                            "Authorization": f"Bearer {settings.downloader_api_token}",
                        },
                    ) as response:
                        if response.status == 200:
                            payload: dict = {}
                            metadata: dict = {}
                            buffer = ""
                            async for raw_chunk in response.content.iter_chunked(1024):
                                if not raw_chunk:
                                    continue
                                buffer += raw_chunk.decode("utf-8", errors="replace")
                                while "\n" in buffer:
                                    raw_line, buffer = buffer.split("\n", 1)
                                    if not raw_line:
                                        continue
                                    try:
                                        event = json.loads(raw_line.strip())
                                    except json.JSONDecodeError:
                                        continue
                                    if not isinstance(event, dict):
                                        continue
                                    event_name = str(event.get("event") or "")
                                    if event_name == "progress":
                                        stage = str(event.get("stage") or "")
                                        if stage and progress_callback is not None:
                                            progress_callback(
                                                stage,
                                                event.get("done"),
                                                event.get("total"),
                                            )
                                    elif event_name == "metadata":
                                        metadata = event
                                        if metadata_callback is not None:
                                            metadata_callback(event)
                                    elif event_name == "failed":
                                        raise RuntimeError(
                                            str(event.get("error") or "Downloader service failed.")
                                        )
                                    elif event_name == "completed":
                                        payload = event
                            if payload:
                                if metadata:
                                    payload["metadata"] = metadata
                                return payload
                except aiohttp.ClientResponseError:
                    pass

                async with session.post(
                    f"{settings.downloader_url.rstrip('/')}/download",
                    json={"url": url},
                    headers={
                        "Authorization": f"Bearer {settings.downloader_api_token}",
                    },
                ) as response:
                    payload = await response.json()
                    if response.status != 200:
                        raise RuntimeError(
                            str(payload.get("error") or "Downloader service failed.")
                        )
                    return payload

        payload = asyncio.run(run_download())
        output = str(payload.get("output") or "")
        progress_code = str(payload.get("progress_code") or "reading_info")
        title: str | None = None
        author: str | None = None
        rating: str | None = None
        description: str | None = None
        cover_url: str | None = None
        series: str | None = None
        publisher: str | None = None
        isbn: str | None = None
        genres: str | None = None
        year: str | None = None
        duration: str | None = None
        narrator: str | None = None
        reviews: str | None = None
        metadata_json: dict | None = None
        metadata = payload.get("metadata")
        if isinstance(metadata, dict):
            metadata_json = metadata
            title = str(metadata.get("title") or title or "") or None
            author = str(metadata.get("author") or "") or None
            rating = str(metadata.get("rating") or "") or None
            description = str(metadata.get("description") or "") or None
            cover_url = str(metadata.get("cover_url") or "") or None
            series = str(metadata.get("series") or "") or None
            publisher = str(metadata.get("publisher") or "") or None
            isbn = str(metadata.get("isbn") or "") or None
            genres = str(metadata.get("genres") or "") or None
            year = str(metadata.get("year") or "") or None
            duration = str(metadata.get("duration") or "") or None
            narrator = str(metadata.get("narrator") or "") or None
            reviews = str(metadata.get("reviews") or "") or None
        for line in output.splitlines():
            line = line.strip()
            if line and progress_callback is not None:
                stage = "reading_info"
                lowered = line.lower()
                if "скачивание глав" in lowered or "downloading chapters" in lowered:
                    stage = "downloading_chapters"
                elif "объединение глав" in lowered or "merging" in lowered:
                    stage = "merging_audiobook"
                progress_callback(stage, None, None)

        file_path = Path(str(payload.get("file_path") or ""))
        try:
            file_path = file_path.resolve()
            file_path.relative_to(self.books_dir.resolve())
        except (ValueError, RuntimeError):
            raise FileNotFoundError(
                "Downloader returned a file outside the configured books directory."
            )
        if not file_path.is_file():
            raise FileNotFoundError(
                "The downloaded .m4b book file was not found."
            )
        return DownloadResult(
            file_path=file_path,
            progress_code=progress_code,
            title=title,
            author=author,
            rating=rating,
            description=description,
            cover_url=cover_url,
            series=series,
            publisher=publisher,
            isbn=isbn,
            genres=genres,
            year=year,
            duration=duration,
            narrator=narrator,
            reviews=reviews,
            metadata=metadata_json,
        )
