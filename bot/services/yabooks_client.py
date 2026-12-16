"""HTTP client for the long-running YaBooks Downloader API."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import aiohttp
from loguru import logger

from bot.config.settings import settings
from bot.services.download_result import DownloadResult


class YabooksApiError(RuntimeError):
    def __init__(self, message: str, *, error_code: str = "api_error") -> None:
        super().__init__(message)
        self.error_code = error_code


class YabooksApiClient:
    def __init__(self, session: aiohttp.ClientSession) -> None:
        self.session = session
        self.base_url = settings.yabook_api_url.rstrip("/")

    async def create_task(self, url: str, language: str) -> str:
        try:
            async with asyncio.timeout(30):
                async with self.session.post(
                    f"{self.base_url}/tasks",
                    json={
                        "url": url,
                        "min_bitrate": True,
                        "lang": language if language in {"ru", "en"} else "en",
                    },
                ) as response:
                    payload = await self._json_response(response)
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise YabooksApiError(
                "Could not create a task in the YaBooks API.",
                error_code="api_unavailable",
            ) from exc

        task_id = payload.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise YabooksApiError("YaBooks API returned no task_id.")
        return task_id

    async def get_task(self, task_id: str) -> dict[str, Any]:
        async with self.session.get(
            f"{self.base_url}/tasks/{task_id}"
        ) as response:
            payload = await self._json_response(response)
        return payload

    async def events(self, task_id: str) -> AsyncIterator[dict[str, Any]]:
        async with self.session.get(
            f"{self.base_url}/tasks/{task_id}/events",
            headers={"Accept": "text/event-stream"},
        ) as response:
            if response.status >= 400:
                body = await response.text()
                raise YabooksApiError(
                    f"YaBooks API event stream returned HTTP {response.status}: {body[:300]}",
                    error_code="api_http_error",
                )
            async for raw_line in response.content:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    logger.warning("[yabooks-api] ignored malformed SSE data")
                    continue
                if isinstance(event, dict):
                    yield event

    async def get_download_link(self, object_id: str) -> dict[str, Any]:
        async with self.session.get(
            f"{self.base_url}/library/{object_id}/link"
        ) as response:
            return await self._json_response(response)

    async def download_book(
        self,
        url: str,
        language: str,
        *,
        task_id: str | None = None,
        task_id_callback: Callable[[str], None] | None = None,
        progress_callback: Callable[[str, dict[str, Any]], None] | None = None,
        metadata_callback: Callable[[dict[str, Any]], None] | None = None,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> DownloadResult:
        if task_id is None:
            task_id = await self.create_task(url, language)
            if task_id_callback is not None:
                task_id_callback(task_id)

        deadline = asyncio.get_running_loop().time() + settings.download_timeout
        seen_events: set[str] = set()
        metadata: dict[str, Any] = {}
        completed: dict[str, Any] | None = None
        error: str | None = None
        terminal_status: str | None = None
        progress_code = "reading_info"

        while asyncio.get_running_loop().time() < deadline:
            try:
                async for event in self.events(task_id):
                    event_key = json.dumps(event, sort_keys=True, ensure_ascii=False)
                    if event_key in seen_events:
                        continue
                    seen_events.add(event_key)
                    event_name = str(event.get("event") or "")
                    if event_name == "metadata":
                        metadata = event
                        if metadata_callback is not None:
                            metadata_callback(event)
                    elif event_name == "progress":
                        stage = str(event.get("stage") or "reading_info")
                        progress_code = stage
                        if progress_callback is not None:
                            progress_callback(stage, event)
                    elif event_name == "completed":
                        completed = event
                    elif event_name == "failed":
                        error = str(event.get("error") or "Downloader task failed.")
                    elif event_name == "stream_end":
                        terminal_status = str(event.get("status") or "")
                    elif event_name != "stream_end" and event_callback is not None:
                        event_callback(event)

                if terminal_status == "completed" and isinstance(completed, dict):
                    break
                if terminal_status == "failed" and error:
                    break
                status = await self.get_task(task_id)
                status_name = str(status.get("status") or "")
                if status_name == "completed":
                    completed = completed or status.get("result")
                    if isinstance(completed, dict):
                        break
                elif status_name == "failed":
                    error = error or str(status.get("error") or "Downloader task failed.")
                    break
                await asyncio.sleep(2)
            except (aiohttp.ClientError, asyncio.TimeoutError, YabooksApiError) as exc:
                if isinstance(exc, YabooksApiError) and "HTTP 404" in str(exc):
                    raise
                logger.warning(
                    "[yabooks-api] stream reconnect task_id={} error={}",
                    task_id,
                    exc,
                )
                await asyncio.sleep(3)

        if error:
            raise YabooksApiError(error, error_code="download_failed")
        if not isinstance(completed, dict):
            raise YabooksApiError(
                "Timed out waiting for the YaBooks task to complete.",
                error_code="download_timeout",
            )

        metadata = {**metadata, **completed}
        title = str(completed.get("title") or metadata.get("title") or "Yandex Book")
        download_url = str(completed.get("download_url") or "").strip() or None
        expires_in = completed.get("url_expires_in")
        if not isinstance(expires_in, int):
            expires_in = None
        file_path = None
        if not download_url:
            object_id = str(completed.get("object_id") or "").strip()
            if not object_id:
                raise YabooksApiError(
                    "Completed task returned neither a download URL nor object_id.",
                    error_code="result_missing",
                )
            link = await self.get_download_link(object_id)
            download_url = str(link.get("download_url") or "").strip() or None
            if not download_url:
                raise YabooksApiError("Library API returned no download URL.")
            file_path = await self.download_local_file(download_url, title, task_id)
            download_url = None

        def optional_text(key: str) -> str | None:
            value = metadata.get(key)
            return str(value) if value is not None and value != "" else None

        return DownloadResult(
            file_path=file_path,
            progress_code=progress_code,
            title=title,
            author=optional_text("author"),
            rating=optional_text("rating"),
            description=optional_text("description"),
            cover_url=optional_text("cover_url"),
            series=optional_text("series"),
            publisher=optional_text("publisher"),
            isbn=optional_text("isbn"),
            genres=(", ".join(metadata["genres"]) if isinstance(metadata.get("genres"), list) else optional_text("genres")),
            year=optional_text("year"),
            duration=optional_text("duration"),
            narrator=optional_text("narrator"),
            reviews=optional_text("reviews"),
            metadata=metadata,
            download_url=download_url,
            download_url_expires_in=expires_in,
        )

    async def download_local_file(self, url: str, title: str, task_id: str) -> Path:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            raise YabooksApiError("API returned an invalid local download URL.")

        filename = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", title).strip(" .")
        filename = (filename or f"yabook-{task_id}")[:180] + ".m4b"
        books_dir = Path(settings.yabook_dir) / settings.yabook_books_dir_name
        books_dir.mkdir(parents=True, exist_ok=True)
        target = books_dir / filename
        temporary = target.with_suffix(target.suffix + ".part")
        try:
            async with self.session.get(url) as response:
                if response.status >= 400:
                    body = await response.text()
                    raise YabooksApiError(
                        f"Local file endpoint returned HTTP {response.status}: {body[:300]}",
                        error_code="file_transfer_failed",
                    )
                with temporary.open("wb") as output:
                    async for chunk in response.content.iter_chunked(1024 * 256):
                        await asyncio.to_thread(output.write, chunk)
            temporary.replace(target)
            return target
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    @staticmethod
    async def _json_response(response: aiohttp.ClientResponse) -> dict[str, Any]:
        if response.status >= 400:
            try:
                payload = await response.json()
                detail = payload.get("detail") or payload.get("error") or str(payload)
            except (aiohttp.ContentTypeError, json.JSONDecodeError):
                detail = (await response.text())[:300]
            raise YabooksApiError(
                f"YaBooks API returned HTTP {response.status}: {detail}",
                error_code="api_http_error",
            )
        payload = await response.json()
        if not isinstance(payload, dict):
            raise YabooksApiError("YaBooks API returned an invalid response.")
        return payload
