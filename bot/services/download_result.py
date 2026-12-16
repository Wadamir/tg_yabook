from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DownloadResult:
    file_path: Path | None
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
    download_url: str | None = None
    download_url_expires_in: int | None = None
