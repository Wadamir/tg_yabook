import time
import threading
import re
from pathlib import Path

import docker
from docker.errors import DockerException
from loguru import logger
from collections.abc import Callable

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
        """Run the local downloader container and return the downloaded M4B path."""
        logger.info(
            "[downloader-start] image={} yabook_dir={} url={}",
            settings.yabook_image,
            self.yabook_dir,
            url,
        )
        self.books_dir.mkdir(parents=True, exist_ok=True)
        before = {
            path.resolve(): path.stat().st_mtime_ns
            for path in self.books_dir.rglob("*.m4b")
            if path.is_file()
        }
        stage_started = time.perf_counter()
        stage_started_ns = time.time_ns()

        client = docker.from_env()
        container = None
        container_output = ""
        try:
            container_started = time.perf_counter()
            container = client.containers.run(
                settings.yabook_image,
                command=["--min_bitrate", url],
                volumes={
                    str(self.yabook_dir): {
                        "bind": "/app",
                        "mode": "rw",
                    }
                },
                detach=True,
                remove=False,
            )
            logger.info(
                "[downloader] container started container_id={} "
                "duration_ms={:.0f} url={}",
                container.short_id,
                (time.perf_counter() - container_started) * 1000,
                url,
            )
            def stream_output() -> None:
                try:
                    logs = container.attach(
                        stdout=True,
                        stderr=True,
                        stream=True,
                        logs=True,
                    )
                    for chunk in logs:
                        if isinstance(chunk, bytes):
                            text = chunk.decode("utf-8", errors="replace")
                        else:
                            text = str(chunk)
                        for line in text.splitlines():
                            line = line.strip()
                            if not line:
                                continue
                            logger.info("[downloader] output {}", line)
                            if progress_callback is not None:
                                progress_callback(line)
                except Exception as exc:
                    logger.warning(
                        "[downloader] log stream stopped container_id={} error={}",
                        container.short_id,
                        exc,
                    )

            log_thread = threading.Thread(
                target=stream_output,
                name=f"downloader-log-{container.short_id}",
                daemon=True,
            )
            log_thread.start()

            download_started = time.perf_counter()
            try:
                wait_result = container.wait(timeout=settings.download_timeout)
            except Exception as exc:
                container.stop(timeout=10)
                raise TimeoutError(
                    f"The downloader timed out after {settings.download_timeout} seconds."
                ) from exc
            status_code = wait_result.get("StatusCode", 1)
            logger.info(
                "[timing] stage=yabook_download "
                "duration_ms={:.0f} container_id={} status={} url={} result={}",
                (time.perf_counter() - download_started) * 1000,
                container.short_id,
                status_code,
                url,
                "success" if status_code == 0 else "failed",
            )
            if status_code != 0:
                logs = container.logs(stdout=True, stderr=True).decode("utf-8", errors="replace").strip()
                raise RuntimeError(logs or "The local downloader failed.")

            container_output = container.logs(
                stdout=True,
                stderr=True,
            ).decode("utf-8", errors="replace")
            logger.info(
                "[downloader] output tail=%s",
                container_output[-2000:].replace("\n", " | "),
            )
            recognition_error_markers = (
                "не удалось распознать ссылку",
                "could not recognize link",
                "unable to recognize link",
                "не удалось распознать uuid",
            )
            lowered_output = container_output.lower()
            if any(marker in lowered_output for marker in recognition_error_markers):
                raise DownloaderLinkRecognitionError(
                    "The Yandex URL was not recognized by the downloader."
                )
        except DockerException as exc:
            raise RuntimeError("Could not start the local downloader.") from exc
        finally:
            if container is not None:
                container.remove(force=True)
            client.close()

        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            candidates = [
                path
                for path in self.books_dir.rglob("*.m4b")
                if path.is_file()
            ]

            absolute_matches = re.findall(
                r"/[^\r\n]+\.m4b",
                container_output,
            )
            for match in absolute_matches:
                named_path = Path(match.strip().strip(" ,'\""))
                if named_path.is_file():
                    logger.info(
                        "[timing] stage=yabook_file_lookup "
                        "duration_ms={:.0f} file={} result=container-output",
                        (time.perf_counter() - stage_started) * 1000,
                        named_path,
                    )
                    return named_path

            for match in re.findall(r"[^\r\n/'\"]+\.m4b", container_output):
                filename = match.strip().strip(" ,'\"")
                for candidate in candidates:
                    if candidate.name == filename:
                        logger.info(
                            "[timing] stage=yabook_file_lookup "
                            "duration_ms={:.0f} file={} result=container-output-name",
                            (time.perf_counter() - stage_started) * 1000,
                            candidate,
                        )
                        return candidate

            changed = [
                path
                for path in candidates
                if before.get(path.resolve()) != path.stat().st_mtime_ns
            ]
            if changed:
                if len(changed) != 1:
                    raise FileNotFoundError(
                        "Unable to determine the downloaded book because "
                        f"{len(changed)} M4B files changed during this download."
                    )
                result_path = max(changed, key=lambda path: path.stat().st_mtime_ns)
                logger.info(
                    "[timing] stage=yabook_file_lookup "
                    "duration_ms={:.0f} file={} result=success",
                    (time.perf_counter() - stage_started) * 1000,
                    result_path,
                )
                return result_path

            if candidates:
                fresh_candidates = [
                    path
                    for path in candidates
                    if path.stat().st_mtime_ns >= stage_started_ns
                ]
                if fresh_candidates:
                    if len(fresh_candidates) != 1:
                        raise FileNotFoundError(
                            "Unable to determine the downloaded book because "
                            f"{len(fresh_candidates)} fresh M4B files were found."
                        )
                    result_path = max(
                        fresh_candidates,
                        key=lambda path: path.stat().st_mtime_ns,
                    )
                    logger.info(
                        "[timing] stage=yabook_file_lookup "
                        "duration_ms={:.0f} file={} result=fresh",
                        (time.perf_counter() - stage_started) * 1000,
                        result_path,
                    )
                    return result_path
            time.sleep(1)

        raise FileNotFoundError("The downloaded .m4b book file was not found.")
