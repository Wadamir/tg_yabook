import time
from pathlib import Path

import docker
from loguru import logger
from collections.abc import Callable

from bot.config.settings import settings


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

        client = docker.from_env()
        container = None
        try:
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
                "[downloader-container] started container_id={} url={}",
                container.short_id,
                url,
            )
            logs = container.attach(
                stdout=True,
                stderr=True,
                stream=True,
                logs=True,
            )
            output_lines: list[str] = []
            for chunk in logs:
                if isinstance(chunk, bytes):
                    text = chunk.decode("utf-8", errors="replace")
                else:
                    text = str(chunk)
                for line in text.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    output_lines.append(line)
                    logger.info("[downloader-output] {}", line)
                    if progress_callback is not None:
                        progress_callback(line)

            wait_result = container.wait(timeout=settings.download_timeout)
            status_code = wait_result.get("StatusCode", 1)
            logger.info(
                "[downloader-container] finished container_id={} status={} url={}",
                container.short_id,
                status_code,
                url,
            )
            if status_code != 0:
                logs = container.logs(stdout=True, stderr=True).decode("utf-8", errors="replace").strip()
                raise RuntimeError(logs or "The local downloader failed.")
        except docker.errors.DockerException as exc:
            raise RuntimeError("Could not start the local downloader.") from exc
        finally:
            if container is not None:
                container.remove(force=True)
            client.close()

        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            candidates = [
                path
                for path in self.books_dir.rglob("*.m4b")
                if path.is_file()
            ]
            changed = [
                path
                for path in candidates
                if before.get(path.resolve()) != path.stat().st_mtime_ns
            ]
            if changed:
                return max(changed, key=lambda path: path.stat().st_mtime_ns)
            time.sleep(1)

        raise FileNotFoundError("The downloaded .m4b book file was not found.")
