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
        metadata = payload.get("metadata")
        if isinstance(metadata, dict):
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
            if "Загрузка книги:" in line:
                title = line.split("Загрузка книги:", 1)[1].strip()
            elif "Загрузка аудиокниги:" in line:
                title = line.split("Загрузка аудиокниги:", 1)[1].strip()
            elif "Автор:" in line:
                author = line.split("Автор:", 1)[1].strip()
            elif "Рейтинг:" in line:
                rating = line.split("Рейтинг:", 1)[1].strip()
            elif "Описание:" in line:
                description = line.split("Описание:", 1)[1].strip()
            elif "Обложка:" in line:
                cover_url = line.split("Обложка:", 1)[1].strip()
            elif "Серия:" in line:
                series = line.split("Серия:", 1)[1].strip()
            elif "Издатель:" in line:
                publisher = line.split("Издатель:", 1)[1].strip()
            elif "ISBN:" in line:
                isbn = line.split("ISBN:", 1)[1].strip()
            elif "Жанры:" in line:
                genres = line.split("Жанры:", 1)[1].strip()
            elif "Год:" in line:
                year = line.split("Год:", 1)[1].strip()
            elif "Длительность:" in line:
                duration = line.split("Длительность:", 1)[1].strip()
            elif "Рассказчик:" in line:
                narrator = line.split("Рассказчик:", 1)[1].strip()
            elif "Отзывы:" in line:
                reviews = line.split("Отзывы:", 1)[1].strip()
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
        setattr(file_path, "__yabook_author__", author)
        setattr(file_path, "__yabook_rating__", rating)
        setattr(file_path, "__yabook_description__", description)
        setattr(file_path, "__yabook_cover_url__", cover_url)
        setattr(file_path, "__yabook_series__", series)
        setattr(file_path, "__yabook_publisher__", publisher)
        setattr(file_path, "__yabook_isbn__", isbn)
        setattr(file_path, "__yabook_genres__", genres)
        setattr(file_path, "__yabook_year__", year)
        setattr(file_path, "__yabook_duration__", duration)
        setattr(file_path, "__yabook_narrator__", narrator)
        setattr(file_path, "__yabook_reviews__", reviews)
        return file_path
