import sqlite3
import time
from pathlib import Path


class Database:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(
            self.path,
            timeout=30,
            check_same_thread=False,
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self._initialize()

    def _initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS download_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                url TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                file_path TEXT,
                created_at REAL NOT NULL,
                started_at REAL,
                completed_at REAL,
                available_at REAL NOT NULL,
                error TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_download_jobs_user_created
            ON download_jobs(user_id, created_at);

            CREATE INDEX IF NOT EXISTS idx_download_jobs_status_available
            ON download_jobs(status, available_at);
            """
        )
        self.connection.commit()

    def count_recent_jobs(self, user_id: int, window_seconds: int) -> int:
        cutoff = time.time() - window_seconds
        row = self.connection.execute(
            """
            SELECT COUNT(*) AS count
            FROM download_jobs
            WHERE user_id = ?
              AND created_at >= ?
              AND status IN ('queued', 'processing', 'completed')
            """,
            (user_id, cutoff),
        ).fetchone()
        return int(row["count"])

    def create_job(self, user_id: int, url: str, available_at: float) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO download_jobs (
                user_id, url, status, created_at, available_at
            )
            VALUES (?, ?, 'queued', ?, ?)
            """,
            (user_id, url, time.time(), available_at),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def next_job(self) -> sqlite3.Row | None:
        return self.connection.execute(
            """
            SELECT *
            FROM download_jobs
            WHERE status = 'queued'
              AND available_at <= ?
            ORDER BY created_at, id
            LIMIT 1
            """,
            (time.time(),),
        ).fetchone()

    def mark_processing(self, job_id: int) -> bool:
        cursor = self.connection.execute(
            """
            UPDATE download_jobs
            SET status = 'processing', started_at = ?
            WHERE id = ? AND status = 'queued'
            """,
            (time.time(), job_id),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def mark_completed(self, job_id: int, file_path: str) -> None:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET status = 'completed',
                file_path = ?,
                completed_at = ?,
                error = NULL
            WHERE id = ?
            """,
            (file_path, time.time(), job_id),
        )
        self.connection.commit()

    def mark_failed(self, job_id: int, error: str) -> None:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET status = 'failed',
                completed_at = ?,
                error = ?,
                file_path = NULL
            WHERE id = ?
            """,
            (time.time(), error[:1000], job_id),
        )
        self.connection.commit()

    def get_next_user_job(self, user_id: int) -> sqlite3.Row | None:
        return self.connection.execute(
            """
            SELECT *
            FROM download_jobs
            WHERE user_id = ?
              AND status = 'queued'
            ORDER BY created_at, id
            LIMIT 1
            """,
            (user_id,),
        ).fetchone()

    def set_job_available_at(self, job_id: int, available_at: float) -> None:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET available_at = ?
            WHERE id = ? AND status = 'queued'
            """,
            (available_at, job_id),
        )
        self.connection.commit()

    def files_to_expire(self, retention_seconds: int) -> list[sqlite3.Row]:
        cutoff = time.time() - retention_seconds
        return self.connection.execute(
            """
            SELECT id, file_path
            FROM download_jobs
            WHERE status = 'completed'
              AND completed_at IS NOT NULL
              AND completed_at <= ?
              AND file_path IS NOT NULL
            """,
            (cutoff,),
        ).fetchall()

    def mark_expired(self, job_id: int) -> None:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET status = 'expired'
            WHERE id = ? AND status = 'completed'
            """,
            (job_id,),
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()