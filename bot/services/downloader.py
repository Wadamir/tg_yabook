import asyncio
from pathlib import Path
from collections.abc import Callable

import aiohttp
from loguru import logger

from bot.config.settings import settings


class DownloaderLinkRecognitionError(RuntimeError):
    pass


class YabookDownloaderService:
    def __init__(self):
        self.yabook_dir = Path(settings.yabook_dir)
        self.books_dir = self.yabook_dir / "MyBooks"

    def download_book(
        self,
        url: str,
        progress_callback: Callable[[str], None] | None = None,
    ) -> Path:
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
                async with session.post(
                    f"{settings.downloader_url.rstrip('/')}/download",
                    json={"url": url},
                ) as response:
                    payload = await response.json()
                    if response.status != 200:
                        raise RuntimeError(
                            str(payload.get("error") or "Downloader service failed.")
                        )
                    return payload

        payload = asyncio.run(run_download())
        output = str(payload.get("output") or "")
        title: str | None = None
        for line in output.splitlines():
            line = line.strip()
            if "Загрузка книги:" in line:
                title = line.split("Загрузка книги:", 1)[1].strip()
            elif "Загрузка аудиокниги:" in line:
                title = line.split("Загрузка аудиокниги:", 1)[1].strip()
            if line and progress_callback is not None:
                progress_callback(line)

        lowered_output = output.lower()
        recognition_error_markers = (
            "не удалось распознать ссылку",
            "could not recognize link",
            "unable to recognize link",
            "не удалось распознать uuid",
        )
        if any(marker in lowered_output for marker in recognition_error_markers):
            raise DownloaderLinkRecognitionError(
                "The Yandex URL was not recognized by the downloader."
            )
        file_path = Path(str(payload.get("file_path") or ""))
        try:
            file_path = file_path.resolve()
            file_path.relative_to(self.books_dir.resolve())
        except (ValueError, RuntimeError):
            raise FileNotFoundError(
                "Downloader returned a file outside MyBooks."
            )
        if not file_path.is_file():
            raise FileNotFoundError(
                "The downloaded .m4b book file was not found."
            )
        setattr(file_path, "__yabook_title__", title)
        return file_path
