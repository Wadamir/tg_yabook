import re
import base64
import unicodedata
from pathlib import Path

from bot.config.settings import settings
from bot.services.file_server import build_signed_download_url


def to_ascii_slug(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_name).strip("-").lower()
    return slug or "file"


def encode_relative_path(relative_path: str) -> str:
    return base64.urlsafe_b64encode(
        relative_path.encode("utf-8")
    ).decode("ascii").rstrip("=")


def decode_relative_path(encoded_path: str) -> str:
    padding = "=" * (-len(encoded_path) % 4)
    return base64.urlsafe_b64decode(encoded_path + padding).decode("utf-8")


def list_m4b_files(limit: int = 20) -> list[dict]:
    books_dir = (
        Path(settings.yabook_dir) / settings.yabook_books_dir_name
    ).resolve()
    if not books_dir.is_dir():
        return []
    files = sorted(
        (path for path in books_dir.rglob("*.m4b") if path.is_file()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    result: list[dict] = []
    for path in files[:limit]:
        stat = path.stat()
        relative = path.resolve().relative_to(books_dir)
        created_at = getattr(stat, "st_birthtime", stat.st_mtime)
        result.append({
            "path": str(path),
            "relative_path": relative.as_posix(),
            "name": path.name,
            "size_bytes": stat.st_size,
            "created_at": created_at,
            "signed_url": build_signed_download_url(path),
            "slug": to_ascii_slug(path.stem),
        })
    return result


def rename_m4b_file(relative_path: str, new_slug: str) -> Path:
    books_dir = (
        Path(settings.yabook_dir) / settings.yabook_books_dir_name
    ).resolve()
    source = (books_dir / relative_path).resolve()
    try:
        source.relative_to(books_dir)
    except ValueError as exc:
        raise ValueError("File path is outside the books directory.") from exc
    if not source.is_file():
        raise FileNotFoundError(relative_path)

    slug = to_ascii_slug(new_slug)
    target = source.with_name(f"{slug}.m4b")
    if target == source:
        return source
    if target.exists():
        raise FileExistsError(str(target))
    source.rename(target)
    return target


def delete_m4b_file(relative_path: str) -> None:
    books_dir = (
        Path(settings.yabook_dir) / settings.yabook_books_dir_name
    ).resolve()
    file_path = (books_dir / relative_path).resolve()
    try:
        file_path.relative_to(books_dir)
    except ValueError as exc:
        raise ValueError("File path is outside the books directory.") from exc
    if not file_path.is_file():
        raise FileNotFoundError(relative_path)
    file_path.unlink()

    parent = file_path.parent
    while parent != books_dir:
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent
