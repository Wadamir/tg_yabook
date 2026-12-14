import asyncio
import hmac
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import docker
from aiohttp import web
from loguru import logger

from bot.config.settings import settings


download_semaphore = asyncio.Semaphore(settings.downloader_max_parallel)
active_downloader_containers: set[str] = set()
cancelled_downloader_containers: set[str] = set()
active_containers_lock = threading.Lock()


def downloader_log_dir() -> Path:
    configured_dir = settings.downloader_log_dir.strip()
    if configured_dir:
        return Path(configured_dir).resolve()
    return Path(settings.yabook_dir).resolve() / "logs" / "downloader"


def update_live_downloader_log(url: str, stdout_output: str, stderr_output: str) -> Path | None:
    if not settings.downloader_log_enabled:
        return None
    log_dir = downloader_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "current.log"
    log_path.write_text(
        "\n".join([
            f"url={url}",
            f"updated_at={datetime.now().isoformat(timespec='seconds')}",
            "",
            "[stdout]",
            stdout_output,
            "",
            "[stderr]",
            stderr_output,
        ]),
        encoding="utf-8",
        errors="replace",
    )
    return log_path


def persist_downloader_log(
    url: str,
    status_code: int,
    stdout_output: str,
    stderr_output: str,
    oom_killed: bool,
) -> Path | None:
    if not settings.downloader_log_enabled:
        return None
    log_dir = downloader_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = log_dir / f"{timestamp}-{status_code}.log"
    suffix = 1
    while log_path.exists():
        log_path = log_dir / f"{timestamp}-{status_code}-{suffix}.log"
        suffix += 1
    log_path.write_text(
        "\n".join([
            f"timestamp={datetime.now().isoformat(timespec='seconds')}",
            f"url={url}",
            f"status_code={status_code}",
            f"oom_killed={str(oom_killed).lower()}",
            "",
            "[stdout]",
            stdout_output,
            "",
            "[stderr]",
            stderr_output,
        ]),
        encoding="utf-8",
        errors="replace",
    )
    return log_path


def progress_code_for_output(output: str) -> str:
    text = output.lower()
    if "скачивание глав" in text or "downloading chapters" in text:
        return "downloading_chapters"
    if "объединение глав" in text or "merging" in text:
        return "merging_audiobook"
    return "reading_info"


def parse_ndjson_event(line: str) -> dict | None:
    stripped = line.strip()
    if not stripped:
        return None
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


async def run_downloader_container_stream(
    yabook_dir: Path,
    url: str,
    event_callback,
) -> tuple[int, str, list[dict]]:
    def execute() -> tuple[int, str, list[dict]]:
        client = docker.from_env()
        container = None
        output_lines: list[str] = []
        events: list[dict] = []
        try:
            container = client.containers.run(
                settings.yabook_image,
                command=["--json-events", "--min_bitrate", url],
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
            with active_containers_lock:
                if container.id is not None:
                    active_downloader_containers.add(container.id)
                    cancelled_downloader_containers.discard(container.id)

            processed_output = ""
            stderr_output = ""
            with ThreadPoolExecutor(max_workers=1) as executor:
                wait_future = executor.submit(
                    container.wait,
                    timeout=settings.download_timeout,
                )
                status_code = 1
                while not wait_future.done():
                    try:
                        logs = container.logs(
                            stdout=True,
                            stderr=False,
                            timestamps=False,
                        ).decode("utf-8", errors="replace")
                    except Exception:
                        logs = processed_output
                    if len(logs) > len(processed_output):
                        new_text = logs[len(processed_output):]
                        processed_output = logs
                        for line in new_text.splitlines():
                            if not line:
                                continue
                            output_lines.append(line)
                            event = parse_ndjson_event(line)
                            if event is not None:
                                events.append(event)
                                event_callback(event)
                    try:
                        stderr_output = container.logs(
                            stdout=False,
                            stderr=True,
                            timestamps=False,
                        ).decode("utf-8", errors="replace").strip()
                    except Exception:
                        pass
                    update_live_downloader_log(
                        url,
                        "\n".join(output_lines),
                        stderr_output,
                    )
                    time.sleep(1)

                try:
                    wait_result = wait_future.result()
                    status_code = int(wait_result.get("StatusCode", 1))
                except Exception:
                    try:
                        container.stop(timeout=10)
                    except Exception:
                        pass
                    status_code = 124

            try:
                container.reload()
                state = container.attrs.get("State", {})
                oom_killed = bool(state.get("OOMKilled"))
                exit_error = str(state.get("Error") or "")
            except Exception:
                oom_killed = False
                exit_error = ""

            try:
                stderr_output = container.logs(
                    stdout=False,
                    stderr=True,
                    timestamps=False,
                ).decode("utf-8", errors="replace").strip()
            except Exception:
                stderr_output = ""
            if stderr_output:
                stderr_tail = stderr_output[-4000:]
                if stderr_tail not in output_lines:
                    output_lines.append(stderr_tail)

            with active_containers_lock:
                was_cancelled = (
                    container.id is not None
                    and container.id in cancelled_downloader_containers
                )
            if was_cancelled:
                output_lines.append("__DOWNLOADER_CANCELLED__")
                cancelled_downloader_containers.discard(container.id)
            elif oom_killed:
                output_lines.append("__DOWNLOADER_OOM_KILLED__")
            elif status_code == 137:
                output_lines.append("__DOWNLOADER_EXIT_137__")
            elif status_code != 0 and exit_error:
                output_lines.append(f"__DOWNLOADER_ERROR__ {exit_error}")

            try:
                final_logs = container.logs(
                    stdout=True,
                    stderr=False,
                    timestamps=False,
                ).decode("utf-8", errors="replace")
            except Exception:
                final_logs = processed_output
            if len(final_logs) > len(processed_output):
                new_text = final_logs[len(processed_output):]
                for line in new_text.splitlines():
                    if line:
                        output_lines.append(line)
                        event = parse_ndjson_event(line)
                        if event is not None:
                            events.append(event)
                            event_callback(event)
            output = "\n".join(output_lines)
            log_path = persist_downloader_log(
                url=url,
                status_code=status_code,
                stdout_output=output,
                stderr_output=stderr_output,
                oom_killed=oom_killed,
            )
            if log_path is not None:
                logger.info(
                    "[downloader-log] saved path={} status_code={} oom_killed={}",
                    log_path,
                    status_code,
                    oom_killed,
                )
            live_log = downloader_log_dir() / "current.log"
            try:
                if live_log.exists():
                    live_log.unlink()
            except OSError:
                pass
            return status_code, output, events
        finally:
            if container is not None:
                with active_containers_lock:
                    if container.id is not None:
                        active_downloader_containers.discard(container.id)
            if container is not None:
                container.remove(force=True)
            client.close()

    return await asyncio.to_thread(execute)


async def run_downloader_metadata_container(
    yabook_dir: Path,
    url: str,
) -> tuple[int, dict | None]:
    def execute() -> tuple[int, dict | None]:
        client = docker.from_env()
        container = None
        metadata: dict | None = None
        try:
            container = client.containers.run(
                settings.yabook_image,
                command=["--json-events", "--metadata-only", url],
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
            with active_containers_lock:
                if container.id is not None:
                    active_downloader_containers.add(container.id)
            processed_output = ""
            with ThreadPoolExecutor(max_workers=1) as executor:
                wait_future = executor.submit(container.wait, timeout=120)
                status_code = 1
                while not wait_future.done():
                    try:
                        logs = container.logs(
                            stdout=True,
                            stderr=False,
                            timestamps=False,
                        ).decode("utf-8", errors="replace")
                    except Exception:
                        logs = processed_output
                    if len(logs) > len(processed_output):
                        new_text = logs[len(processed_output):]
                        processed_output = logs
                        for line in new_text.splitlines():
                            event = parse_ndjson_event(line)
                            if event and event.get("event") == "metadata":
                                metadata = event
                    time.sleep(0.5)
                try:
                    wait_result = wait_future.result()
                    status_code = int(wait_result.get("StatusCode", 1))
                except Exception:
                    try:
                        container.stop(timeout=10)
                    except Exception:
                        pass
                    status_code = 124
            return status_code, metadata
        finally:
            if container is not None:
                with active_containers_lock:
                    if container.id is not None:
                        active_downloader_containers.discard(container.id)
            if container is not None:
                container.remove(force=True)
            client.close()

    return await asyncio.to_thread(execute)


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


async def download_stream(request: web.Request) -> web.StreamResponse:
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

    response = web.StreamResponse(
        status=200,
        headers={"Content-Type": "application/x-ndjson"},
    )
    await response.prepare(request)
    await response.write(
        b'{"event":"progress","stage":"reading_info"}\n'
    )
    logger.info(
        "[downloader-stream] started url={} user_agent={}",
        url,
        request.headers.get("User-Agent", ""),
    )

    queue: asyncio.Queue[dict | None] = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def event_callback(event: dict) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, event)

    async def execute() -> None:
        try:
            async with download_semaphore:
                status_code, output, events = await run_downloader_container_stream(
                    yabook_dir,
                    url,
                    event_callback,
                )
        except Exception as exc:
            logger.exception("Downloader API stream error: {}", exc)
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {"event": "failed", "error": "Could not run downloader container."},
            )
            loop.call_soon_threadsafe(queue.put_nowait, None)
            return

        if status_code != 0:
            logger.warning(
                "[downloader-stream] failed url={} status_code={} output={}",
                url,
                status_code,
                output[-4000:],
            )
            if "__DOWNLOADER_CANCELLED__" in output:
                error = "Downloader cancelled."
            elif "__DOWNLOADER_OOM_KILLED__" in output:
                error = "Downloader container was killed by the memory limit (OOM)."
            elif "__DOWNLOADER_EXIT_137__" in output:
                error = (
                    "Downloader container exited with status 137 "
                    "(manual stop or memory limit)."
                )
            else:
                error = "Downloader container failed."
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {"event": "failed", "error": error, "output": output},
            )
            loop.call_soon_threadsafe(queue.put_nowait, None)
            return

        failed_event = next(
            (
                event
                for event in reversed(events)
                if event.get("event") == "failed"
            ),
            None,
        )
        if failed_event is not None:
            logger.warning(
                "[downloader-stream] failed_event url={} error={} output={}",
                url,
                failed_event.get("error"),
                output[-4000:],
            )
            loop.call_soon_threadsafe(queue.put_nowait, failed_event)
            loop.call_soon_threadsafe(queue.put_nowait, None)
            return

        completed_event = next(
            (
                event
                for event in reversed(events)
                if event.get("event") == "completed"
            ),
            None,
        )
        if completed_event is None:
            logger.warning(
                "[downloader-stream] missing_completed_event url={} output={}",
                url,
                output[-4000:],
            )
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {
                    "event": "failed",
                    "error": "Downloader did not emit completion.",
                    "error_code": "missing_completed_event",
                    "output": output,
                },
            )
            loop.call_soon_threadsafe(queue.put_nowait, None)
            return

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

        if found_path is None:
            logger.warning(
                "[downloader-stream] file_not_found url={} output={}",
                url,
                output[-4000:],
            )
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {
                    "event": "failed",
                    "error": "Downloaded M4B file could not be identified.",
                    "error_code": "file_not_found",
                    "output": output,
                },
            )
        else:
            metadata = next(
                (
                    event
                    for event in reversed(events)
                    if event.get("event") == "metadata"
                ),
                {},
            )
            logger.info(
                "[downloader-stream] completed url={} file={} size_bytes={}",
                url,
                found_path,
                found_path.stat().st_size,
            )
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {
                    "event": "completed",
                    "file_path": str(found_path),
                    "size_bytes": found_path.stat().st_size,
                    "metadata": metadata,
                    "output": output,
                },
            )
        loop.call_soon_threadsafe(queue.put_nowait, None)

    asyncio.create_task(execute())

    while True:
        event = await queue.get()
        if event is None:
            break
        await response.write(
            (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
        )
    await response.write_eof()
    return response


async def latest_download_log(request: web.Request) -> web.Response:
    authorization = request.headers.get("Authorization", "")
    expected = f"Bearer {settings.downloader_api_token}"
    if (
        not settings.downloader_api_token
        or not hmac.compare_digest(authorization, expected)
    ):
        return web.json_response({"error": "Unauthorized."}, status=401)
    log_dir = downloader_log_dir()
    if not log_dir.is_dir():
        return web.json_response({"log": None})
    log_files = sorted(
        (path for path in log_dir.glob("*.log") if path.is_file()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not log_files:
        return web.json_response({"log": None})
    log_path = log_files[0]
    return web.json_response({
        "log": str(log_path),
        "content": log_path.read_text(
            encoding="utf-8",
            errors="replace",
        )[-20000:],
    })


async def cancel_downloads(request: web.Request) -> web.Response:
    authorization = request.headers.get("Authorization", "")
    expected = f"Bearer {settings.downloader_api_token}"
    if (
        not settings.downloader_api_token
        or not hmac.compare_digest(authorization, expected)
    ):
        return web.json_response({"error": "Unauthorized."}, status=401)

    cancelled: list[str] = []
    with active_containers_lock:
        container_ids = list(active_downloader_containers)
    client = docker.from_env()
    try:
        for container_id in container_ids:
            try:
                container = client.containers.get(container_id)
                with active_containers_lock:
                    cancelled_downloader_containers.add(container_id)
                container.stop(timeout=10)
                cancelled.append(container_id)
            except Exception as exc:
                logger.warning(
                    "[downloader-cancel] container={} error={}",
                    container_id,
                    exc,
                )
    finally:
        client.close()
    return web.json_response({"cancelled": cancelled})


async def metadata(request: web.Request) -> web.Response:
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
    try:
        async with download_semaphore:
            status_code, metadata = await run_downloader_metadata_container(
                yabook_dir,
                url,
            )
    except Exception as exc:
        logger.exception("Downloader metadata error: {}", exc)
        return web.json_response(
            {"error": "Could not read audiobook metadata."},
            status=500,
        )

    if status_code != 0 or metadata is None:
        return web.json_response(
            {"error": "Audiobook metadata unavailable."},
            status=404,
        )
    return web.json_response({"metadata": metadata})


def main() -> None:
    app = web.Application(client_max_size=1024 * 1024)
    app.router.add_post("/download", download)
    app.router.add_post("/download/stream", download_stream)
    app.router.add_post("/metadata", metadata)
    app.router.add_post("/cancel", cancel_downloads)
    app.router.add_post("/logs/latest", latest_download_log)
    web.run_app(app, host="0.0.0.0", port=8081)


if __name__ == "__main__":
    main()
