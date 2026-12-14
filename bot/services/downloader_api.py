import time
from pathlib import Path

import docker
from aiohttp import web
from loguru import logger

from bot.config.settings import settings


async def download(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except Exception:
        return web.json_response({"error": "Invalid JSON."}, status=400)

    url = str(payload.get("url") or "").strip()
    if not url.startswith(("https://books.yandex.ru/audio/", "https://books.yandex.ru/audiobooks/")):
        return web.json_response({"error": "Unsupported Yandex URL."}, status=400)

    yabook_dir = Path(settings.yabook_dir).resolve()
    if not yabook_dir.is_dir():
        return web.json_response({"error": "Yabook directory is not available."}, status=500)

    before = {
        path.resolve(): path.stat().st_mtime_ns
        for path in (yabook_dir / "MyBooks").rglob("*.m4b")
        if path.is_file()
    }
    start_time = time.time()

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
        )
        wait_result = container.wait(timeout=settings.download_timeout)
        status_code = int(wait_result.get("StatusCode", 1))
        output = container.logs(stdout=True, stderr=True).decode(
            "utf-8",
            errors="replace",
        )
        if status_code != 0:
            return web.json_response(
                {"error": "Downloader container failed.", "output": output},
                status=500,
            )
    except Exception as exc:
        logger.exception("Downloader API container error: {}", exc)
        return web.json_response(
            {"error": "Could not run downloader container."},
            status=500,
        )
    finally:
        if container is not None:
            container.remove(force=True)
        client.close()

    candidates = [
        path
        for path in (yabook_dir / "MyBooks").rglob("*.m4b")
        if path.is_file()
    ]
    changed = [
        path
        for path in candidates
        if before.get(path.resolve()) != path.stat().st_mtime_ns
    ]
    if len(changed) == 1:
        return web.json_response({
            "file_path": str(changed[0]),
            "output": output,
            "error_code": "ok",
        })

    fresh = [
        path
        for path in candidates
        if path.stat().st_mtime >= start_time
    ]
    if len(fresh) == 1:
        return web.json_response({
            "file_path": str(fresh[0]),
            "output": output,
            "error_code": "ok",
        })

    named = []
    for path in candidates:
        if str(path) in output or path.name in output:
            named.append(path)
    if len(named) == 1:
        return web.json_response({
            "file_path": str(named[0]),
            "output": output,
            "error_code": "ok",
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
