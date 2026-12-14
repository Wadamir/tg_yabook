import asyncio
import hmac
import time
from pathlib import Path

import docker
from aiohttp import web
from loguru import logger

from bot.config.settings import settings


download_semaphore = asyncio.Semaphore(settings.downloader_max_parallel)


def progress_code_for_output(output: str) -> str:
    text = output.lower()
    if "скачивание глав" in text or "downloading chapters" in text:
        return "downloading_chapters"
    if "объединение глав" in text or "merging" in text:
        return "merging_audiobook"
    return "reading_info"


async def run_downloader_container(
    yabook_dir: Path,
    url: str,
) -> tuple[int, str]:
    def execute() -> tuple[int, str]:
        client = docker.from_env()
        container = None
        try:
            container = client.containers.run(
                settings.yabook_image,
                command=["--min_bitrate", url],
                volumes={
                    str(yabook_dir): {
                        "bind": "/app",
                        "mode": "rw",
                    }
                },
                detach=True,
                remove=False,
                mem_limit=settings.downloader_memory_limit,
                nano_cpus=settings.downloader_cpu_quota,
                pids_limit=settings.downloader_pids_limit,
            )
            wait_result = container.wait(timeout=settings.download_timeout)
            status_code = int(wait_result.get("StatusCode", 1))
            output = container.logs(stdout=True, stderr=True).decode(
                "utf-8",
                errors="replace",
            )
            return status_code, output
        finally:
            if container is not None:
                container.remove(force=True)
            client.close()

    return await asyncio.to_thread(execute)


async def download(request: web.Request) -> web.Response:
    authorization = request.headers.get("Authorization", "")
    expected = f"Bearer {settings.downloader_api_token}"
    if (
        not settings.downloader_api_token
        or not hmac.compare_digest(authorization, expected)
    ):
        return web.json_response({"error": "Unauthorized."}, status=401)

    try:
        payload = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON."}, status=400)

    url = str(payload.get("url") or "").strip()
    if not url.startswith(
        ("https://books.yandex.ru/audio/", "https://books.yandex.ru/audiobooks/")
    ):
        return web.json_response(
            {"error": "Unsupported Yandex URL."},
            status=400,
        )

    yabook_dir = Path(settings.yabook_dir).resolve()
    if not yabook_dir.is_dir():
        return web.json_response(
            {"error": "Yabook directory is not available."},
            status=500,
        )

    books_dir = yabook_dir / settings.yabook_books_dir_name
    books_dir.mkdir(parents=True, exist_ok=True)
    before = {
        path.resolve(): path.stat().st_mtime_ns
        for path in books_dir.rglob("*.m4b")
        if path.is_file()
    }
    start_time = time.time()

    try:
        async with download_semaphore:
            status_code, output = await run_downloader_container(yabook_dir, url)
    except Exception as exc:
        logger.exception("Downloader API container error: {}", exc)
        return web.json_response(
            {"error": "Could not run downloader container."},
            status=500,
        )

    if status_code != 0:
        return web.json_response(
            {"error": "Downloader container failed.", "output": output},
            status=500,
        )

    candidates = [
        path
        for path in books_dir.rglob("*.m4b")
        if path.is_file()
    ]
    changed = [
        path
        for path in candidates
        if before.get(path.resolve()) != path.stat().st_mtime_ns
    ]

    found_path = None
    if len(changed) == 1:
        found_path = changed[0]
    else:
        fresh = [
            path
            for path in candidates
            if path.stat().st_mtime >= start_time
        ]
        if len(fresh) == 1:
            found_path = fresh[0]
        else:
            named = [
                path
                for path in candidates
                if str(path) in output or path.name in output
            ]
            if len(named) == 1:
                found_path = named[0]

    if found_path is not None:
        return web.json_response({
            "file_path": str(found_path),
            "output": output,
            "error_code": "ok",
            "progress_code": progress_code_for_output(output),
        })

    return web.json_response(
        {
            "error": "Downloaded M4B file could not be identified.",
            "error_code": "file_not_found",
            "output": output,
        },
        status=500,
    )


def main() -> None:
    app = web.Application(client_max_size=1024 * 1024)
    app.router.add_post("/download", download)
    web.run_app(app, host="0.0.0.0", port=8081)


if __name__ == "__main__":
    main()
