import sqlite3
import time
import threading
import json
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
        self._lock = threading.RLock()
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
                retry_count INTEGER NOT NULL DEFAULT 0,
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

            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                language TEXT,
                first_name TEXT,
                last_name TEXT,
                username TEXT,
                registered_at REAL NOT NULL,
                last_seen_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS donations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                stars INTEGER NOT NULL,
                payload TEXT NOT NULL,
                telegram_charge_id TEXT,
                provider_charge_id TEXT,
                created_at REAL NOT NULL,
                UNIQUE(telegram_charge_id)
            );

            CREATE TABLE IF NOT EXISTS download_parameters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                first_seen_at REAL NOT NULL,
                last_seen_at REAL NOT NULL,
                UNIQUE(key, value)
            );

            CREATE TABLE IF NOT EXISTS limit_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                reset_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS download_urls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                download_url TEXT NOT NULL UNIQUE,
                slug TEXT,
                file_path TEXT NOT NULL,
                public_url TEXT NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                last_user_id INTEGER
            );

            CREATE TABLE IF NOT EXISTS download_metadata (
                slug TEXT PRIMARY KEY,
                title TEXT,
                cover_url TEXT,
                description TEXT,
                author TEXT,
                rating TEXT,
                series TEXT,
                publisher TEXT,
                isbn TEXT,
                genres TEXT,
                year TEXT,
                duration TEXT,
                narrator TEXT,
                reviews TEXT,
                metadata_json TEXT,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS download_job_subscribers (
                job_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                progress_message_id INTEGER,
                subscribed_at REAL NOT NULL,
                PRIMARY KEY (job_id, user_id)
            );

            CREATE INDEX IF NOT EXISTS idx_download_urls_expires
            ON download_urls(expires_at);
            """
        )
        columns = {
            row["name"]
            for row in self.connection.execute("PRAGMA table_info(download_jobs)").fetchall()
        }
        if "progress_message_id" not in columns:
            self.connection.execute(
                "ALTER TABLE download_jobs ADD COLUMN progress_message_id INTEGER"
            )
        user_columns = {
            row["name"]
            for row in self.connection.execute("PRAGMA table_info(users)").fetchall()
        }
        for column in ("first_name", "last_name", "username"):
            if column not in user_columns:
                self.connection.execute(
                    f"ALTER TABLE users ADD COLUMN {column} TEXT"
                )
        if "parameter_url" not in columns:
            self.connection.execute(
                "ALTER TABLE download_jobs ADD COLUMN parameter_url TEXT"
            )
        if "slug" not in columns:
            self.connection.execute(
                "ALTER TABLE download_jobs ADD COLUMN slug TEXT"
            )
        if "retry_count" not in columns:
            self.connection.execute(
                "ALTER TABLE download_jobs ADD COLUMN retry_count INTEGER NOT NULL DEFAULT 0"
            )
        if "remote_task_id" not in columns:
            self.connection.execute(
                "ALTER TABLE download_jobs ADD COLUMN remote_task_id TEXT"
            )
        if "title" not in columns:
            self.connection.execute(
                "ALTER TABLE download_jobs ADD COLUMN title TEXT"
            )
        for column in (
            "cover_url",
            "description",
            "author",
            "rating",
            "series",
            "publisher",
            "isbn",
            "genres",
            "year",
            "duration",
            "narrator",
            "reviews",
            "metadata_json",
        ):
            current_columns = {
                row["name"]
                for row in self.connection.execute(
                    "PRAGMA table_info(download_jobs)"
                ).fetchall()
            }
            if column not in current_columns:
                self.connection.execute(
                    f"ALTER TABLE download_jobs ADD COLUMN {column} TEXT"
                )
        download_urls_columns = {
            row["name"]
            for row in self.connection.execute(
                "PRAGMA table_info(download_urls)"
            ).fetchall()
        }
        if "slug" not in download_urls_columns:
            self.connection.execute(
                "ALTER TABLE download_urls ADD COLUMN slug TEXT"
            )
        self.connection.commit()

    def set_progress_message_id(self, job_id: int, message_id: int) -> None:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET progress_message_id = ?
            WHERE id = ?
            """,
            (message_id, job_id),
        )
        self.connection.commit()

    def set_job_subscriber_progress_message_id(
        self,
        job_id: int,
        user_id: int,
        message_id: int,
    ) -> None:
        self.connection.execute(
            """
            UPDATE download_job_subscribers
            SET progress_message_id = ?
            WHERE job_id = ? AND user_id = ?
            """,
            (message_id, job_id, user_id),
        )
        self.connection.commit()

    def save_download_parameters(
        self,
        parameters: dict[str, str],
    ) -> None:
        now = time.time()
        for key, value in parameters.items():
            self.connection.execute(
                """
                INSERT INTO download_parameters (
                    key, value, first_seen_at, last_seen_at
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key, value) DO UPDATE SET
                    last_seen_at = excluded.last_seen_at
                """,
                (key, value, now, now),
            )
        self.connection.commit()

    def get_random_parameter(self) -> tuple[str, str] | None:
        row = self.connection.execute(
            """
            SELECT key, value
            FROM download_parameters
            ORDER BY RANDOM()
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None
        return str(row["key"]), str(row["value"])

    def get_active_download(
        self,
        download_url: str,
        slug: str | None = None,
    ) -> sqlite3.Row | None:
        now = time.time()
        if slug:
            row = self.connection.execute(
                """
                SELECT *
                FROM download_urls
                WHERE slug = ?
                  AND expires_at > ?
                LIMIT 1
                """,
                (slug, now),
            ).fetchone()
        else:
            row = self.connection.execute(
                """
                SELECT *
                FROM download_urls
                WHERE download_url = ?
                  AND expires_at > ?
                LIMIT 1
                """,
                (download_url, now),
            ).fetchone()
        if row is None:
            return None
        file_path = Path(str(row["file_path"]))
        if not file_path.is_file():
            self.connection.execute(
                "DELETE FROM download_urls WHERE id = ?",
                (row["id"],),
            )
            self.connection.commit()
            return None
        return row

    def find_inflight_job_by_slug(self, slug: str) -> sqlite3.Row | None:
        return self.connection.execute(
            """
            SELECT id, user_id, status, created_at
            FROM download_jobs
            WHERE slug = ?
              AND status IN ('queued', 'processing')
            ORDER BY created_at, id
            LIMIT 1
            """,
            (slug,),
        ).fetchone()

    def add_job_subscriber(
        self,
        job_id: int,
        user_id: int,
        progress_message_id: int,
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO download_job_subscribers (
                job_id, user_id, progress_message_id, subscribed_at
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(job_id, user_id) DO UPDATE SET
                progress_message_id = excluded.progress_message_id,
                subscribed_at = excluded.subscribed_at
            """,
            (job_id, user_id, progress_message_id, time.time()),
        )
        self.connection.commit()

    def get_job_subscribers(self, job_id: int) -> list[sqlite3.Row]:
        return self.connection.execute(
            """
            SELECT user_id, progress_message_id
            FROM download_job_subscribers
            WHERE job_id = ?
            ORDER BY subscribed_at, user_id
            """,
            (job_id,),
        ).fetchall()

    def save_download_url(
        self,
        download_url: str,
        slug: str | None,
        file_path: str,
        public_url: str,
        retention_seconds: int,
        last_user_id: int,
    ) -> None:
        now = time.time()
        self.connection.execute(
            """
            INSERT INTO download_urls (
                download_url, slug, file_path, public_url,
                created_at, expires_at, last_user_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(download_url) DO UPDATE SET
                slug = excluded.slug,
                file_path = excluded.file_path,
                public_url = excluded.public_url,
                created_at = excluded.created_at,
                expires_at = excluded.expires_at,
                last_user_id = excluded.last_user_id
            """,
            (
                download_url,
                slug,
                file_path,
                public_url,
                now,
                now + retention_seconds,
                last_user_id,
            ),
        )
        self.connection.commit()

    def count_recent_jobs(self, user_id: int, window_seconds: int) -> int:
        cutoff = time.time() - window_seconds
        reset_row = self.connection.execute(
            "SELECT reset_at FROM limit_state WHERE id = 1"
        ).fetchone()
        if reset_row is not None:
            cutoff = max(cutoff, float(reset_row["reset_at"]))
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

    def create_job_if_allowed(
        self,
        user_id: int,
        url: str,
        available_at: float,
        parameter_url: str | None,
        slug: str | None,
        daily_limit: int,
        title: str | None = None,
        window_seconds: int = 86400,
    ) -> int | None:
        with self._lock:
            cutoff = time.time() - window_seconds
            reset_row = self.connection.execute(
                "SELECT reset_at FROM limit_state WHERE id = 1"
            ).fetchone()
            if reset_row is not None:
                cutoff = max(cutoff, float(reset_row["reset_at"]))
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
            if int(row["count"]) >= daily_limit:
                return None
            cursor = self.connection.execute(
                """
                INSERT INTO download_jobs (
                    user_id, url, parameter_url, slug, title, status,
                    created_at, available_at
                )
                VALUES (?, ?, ?, ?, ?, 'queued', ?, ?)
                """,
                (
                    user_id,
                    url,
                    parameter_url or url,
                    slug,
                    title,
                    time.time(),
                    available_at,
                ),
            )
            self.connection.commit()
            lastrowid = cursor.lastrowid
            if lastrowid is None:
                raise RuntimeError(
                    "Failed to create download job: SQLite did not return an ID"
                )
            return int(lastrowid)

    def get_recent_limit_reset_seconds(self, user_id: int, window_seconds: int) -> int:
        cutoff = time.time() - window_seconds
        reset_row = self.connection.execute(
            "SELECT reset_at FROM limit_state WHERE id = 1"
        ).fetchone()
        if reset_row is not None:
            cutoff = max(cutoff, float(reset_row["reset_at"]))
        row = self.connection.execute(
            """
            SELECT MIN(created_at) AS first_created_at
            FROM download_jobs
            WHERE user_id = ?
              AND created_at >= ?
              AND status IN ('queued', 'processing', 'completed')
            """,
            (user_id, cutoff),
        ).fetchone()
        if row is None or row["first_created_at"] is None:
            return 0
        reset_at = float(row["first_created_at"]) + window_seconds
        return max(0, int(reset_at - time.time()))

    def create_job(
        self,
        user_id: int,
        url: str,
        available_at: float,
        parameter_url: str | None = None,
        slug: str | None = None,
        title: str | None = None,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO download_jobs (
                user_id, url, parameter_url, slug, title, status, created_at, available_at
            )
            VALUES (?, ?, ?, ?, ?, 'queued', ?, ?)
            """,
            (
                user_id,
                url,
                parameter_url or url,
                slug,
                title,
                time.time(),
                available_at,
            ),
        )
        self.connection.commit()
        lastrowid = cursor.lastrowid
        if lastrowid is None:
            raise RuntimeError("Failed to create download job: SQLite did not return an ID")
        return lastrowid

    def create_cached_job(
        self,
        user_id: int,
        url: str,
        slug: str | None,
        file_path: str,
        daily_limit: int,
        window_seconds: int = 86400,
    ) -> int | None:
        with self._lock:
            cutoff = time.time() - window_seconds
            reset_row = self.connection.execute(
                "SELECT reset_at FROM limit_state WHERE id = 1"
            ).fetchone()
            if reset_row is not None:
                cutoff = max(cutoff, float(reset_row["reset_at"]))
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
            if int(row["count"]) >= daily_limit:
                return None
            now = time.time()
            cursor = self.connection.execute(
                """
                INSERT INTO download_jobs (
                    user_id, url, parameter_url, slug, status,
                    file_path, created_at, started_at, completed_at, available_at
                )
                VALUES (?, ?, ?, ?, 'completed', ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    url,
                    url,
                    slug,
                    file_path,
                    now,
                    now,
                    now,
                    now,
                ),
            )
            self.connection.commit()
            lastrowid = cursor.lastrowid
            if lastrowid is None:
                raise RuntimeError(
                    "Failed to create cached download job: SQLite did not return an ID"
                )
            return int(lastrowid)

    def get_last_download_started_at(self, user_id: int) -> float | None:
        row = self.connection.execute(
            """
            SELECT started_at
            FROM download_jobs
            WHERE user_id = ?
                AND started_at IS NOT NULL
            ORDER BY started_at DESC
            LIMIT 1
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        started_at = row["started_at"]
        return float(started_at) if started_at is not None else None

    def create_unavailable_job(
        self,
        user_id: int,
        url: str,
        parameter_url: str,
        slug: str | None = None,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO download_jobs (
                user_id, url, parameter_url, slug, status,
                created_at, completed_at, available_at,
                error
            )
            VALUES (?, ?, ?, ?, 'unavailable', ?, ?, ?, ?)
            """,
            (
                user_id,
                url,
                parameter_url,
                slug,
                time.time(),
                time.time(),
                time.time(),
                "No audio available",
            ),
        )
        self.connection.commit()
        lastrowid = cursor.lastrowid
        if lastrowid is None:
            raise RuntimeError(
                "Failed to create unavailable download job: "
                "SQLite did not return an ID"
            )
        return lastrowid

    def create_not_audiobook_job(
        self,
        user_id: int,
        url: str,
        slug: str | None = None,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO download_jobs (
                user_id, url, parameter_url, slug, status,
                created_at, completed_at, available_at, error
            )
            VALUES (?, ?, ?, ?, 'not_audiobook', ?, ?, ?, ?)
            """,
            (
                user_id,
                url,
                url,
                slug,
                time.time(),
                time.time(),
                time.time(),
                "This link is not an audiobook",
            ),
        )
        self.connection.commit()
        lastrowid = cursor.lastrowid
        if lastrowid is None:
            raise RuntimeError(
                "Failed to create not-audiobook download job: "
                "SQLite did not return an ID"
            )
        return lastrowid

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

    def reset_queue(self) -> int:
        with self._lock:
            now = time.time()
            rows = self.connection.execute(
                """
                SELECT id, available_at
                FROM download_jobs
                WHERE status = 'queued'
                ORDER BY created_at, id
                """
            ).fetchall()
            if not rows:
                return 0

            first_available_at = float(rows[0]["available_at"])
            first_target = now + 120
            shift_seconds = first_target - first_available_at

            for row in rows:
                rescheduled_at = max(
                    first_target,
                    float(row["available_at"]) + shift_seconds,
                )
                self.connection.execute(
                    """
                    UPDATE download_jobs
                    SET available_at = ?
                    WHERE id = ? AND status = 'queued'
                    """,
                    (rescheduled_at, int(row["id"])),
                )
            self.connection.commit()
            return len(rows)

    def reset_all_limits(self) -> None:
        with self._lock:
            self.connection.execute(
                """
                INSERT INTO limit_state (id, reset_at)
                VALUES (1, ?)
                ON CONFLICT(id) DO UPDATE SET reset_at = excluded.reset_at
                """,
                (time.time(),),
            )
            self.connection.commit()

    def reset_processing_jobs(self, max_attempts: int = 3) -> int:
        cursor = self.connection.execute(
            """
            UPDATE download_jobs
            SET status =
                    CASE
                        WHEN retry_count >= ? THEN 'failed'
                        ELSE 'queued'
                    END,
                error =
                    CASE
                        WHEN retry_count >= ? THEN 'Maximum retry attempts exceeded'
                        ELSE error
                    END,
                started_at = NULL
            WHERE status = 'processing'
            """,
            (max_attempts, max_attempts),
        )
        self.connection.commit()
        return cursor.rowcount

    def mark_processing(self, job_id: int) -> bool:
        cursor = self.connection.execute(
            """
            UPDATE download_jobs
            SET status = 'processing',
                started_at = ?,
                retry_count = retry_count + 1
            WHERE id = ? AND status = 'queued'
            """,
            (time.time(), job_id),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def mark_completed(self, job_id: int, file_path: str | None) -> bool:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET status = 'completed',
                file_path = ?,
                completed_at = ?,
                error = NULL
            WHERE id = ? AND status = 'processing'
            """,
            (file_path, time.time(), job_id),
        )
        self.connection.commit()
        return self.connection.execute(
            "SELECT status FROM download_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()["status"] == "completed"

    def set_job_title(self, job_id: int, title: str) -> None:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET title = ?
            WHERE id = ?
            """,
            (title[:500], job_id),
        )
        self.connection.commit()

    def set_remote_task_id(self, job_id: int, task_id: str) -> None:
        self.connection.execute(
            "UPDATE download_jobs SET remote_task_id = ? WHERE id = ?",
            (task_id, job_id),
        )
        self.connection.commit()

    def set_job_metadata(
        self,
        job_id: int,
        *,
        title: str | None = None,
        cover_url: str | None = None,
        description: str | None = None,
        author: str | None = None,
        rating: str | None = None,
        series: str | None = None,
        publisher: str | None = None,
        isbn: str | None = None,
        genres: str | None = None,
        year: str | None = None,
        duration: str | None = None,
        narrator: str | None = None,
        reviews: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        job = self.connection.execute(
            "SELECT slug FROM download_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
        slug = str(job["slug"]) if job and job["slug"] else None

        updates: dict[str, str] = {}
        if title is not None:
            updates["title"] = title[:500]
        if cover_url is not None:
            updates["cover_url"] = cover_url[:2000]
        if description is not None:
            updates["description"] = description[:4000]
        if author is not None:
            updates["author"] = author[:500]
        if rating is not None:
            updates["rating"] = rating[:20]
        if series is not None:
            updates["series"] = series[:500]
        if publisher is not None:
            updates["publisher"] = publisher[:500]
        if isbn is not None:
            updates["isbn"] = isbn[:100]
        if genres is not None:
            updates["genres"] = genres[:1000]
        if year is not None:
            updates["year"] = year[:20]
        if duration is not None:
            updates["duration"] = duration[:100]
        if narrator is not None:
            updates["narrator"] = narrator[:500]
        if reviews is not None:
            updates["reviews"] = reviews[:10000]
        if metadata is not None:
            updates["metadata_json"] = json.dumps(
                metadata,
                ensure_ascii=False,
            )[:20000]
        if not updates:
            return
        assignments = ", ".join(f"{column} = ?" for column in updates)
        values = list(updates.values()) + [job_id]
        self.connection.execute(
            f"UPDATE download_jobs SET {assignments} WHERE id = ?",
            values,
        )
        if slug:
            metadata_values = {
                "slug": slug,
                "title": updates.get("title"),
                "cover_url": updates.get("cover_url"),
                "description": updates.get("description"),
                "author": updates.get("author"),
                "rating": updates.get("rating"),
                "series": updates.get("series"),
                "publisher": updates.get("publisher"),
                "isbn": updates.get("isbn"),
                "genres": updates.get("genres"),
                "year": updates.get("year"),
                "duration": updates.get("duration"),
                "narrator": updates.get("narrator"),
                "reviews": updates.get("reviews"),
                "metadata_json": updates.get("metadata_json"),
            }
            self.connection.execute(
                """
                INSERT INTO download_metadata (
                    slug, title, cover_url, description, author, rating,
                    series, publisher, isbn, genres, year, duration,
                    narrator, reviews, metadata_json, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    title = COALESCE(excluded.title, download_metadata.title),
                    cover_url = COALESCE(excluded.cover_url, download_metadata.cover_url),
                    description = COALESCE(excluded.description, download_metadata.description),
                    author = COALESCE(excluded.author, download_metadata.author),
                    rating = COALESCE(excluded.rating, download_metadata.rating),
                    series = COALESCE(excluded.series, download_metadata.series),
                    publisher = COALESCE(excluded.publisher, download_metadata.publisher),
                    isbn = COALESCE(excluded.isbn, download_metadata.isbn),
                    genres = COALESCE(excluded.genres, download_metadata.genres),
                    year = COALESCE(excluded.year, download_metadata.year),
                    duration = COALESCE(excluded.duration, download_metadata.duration),
                    narrator = COALESCE(excluded.narrator, download_metadata.narrator),
                    reviews = COALESCE(excluded.reviews, download_metadata.reviews),
                    metadata_json = COALESCE(excluded.metadata_json, download_metadata.metadata_json),
                    updated_at = excluded.updated_at
                """,
                (
                    metadata_values["slug"],
                    metadata_values["title"],
                    metadata_values["cover_url"],
                    metadata_values["description"],
                    metadata_values["author"],
                    metadata_values["rating"],
                    metadata_values["series"],
                    metadata_values["publisher"],
                    metadata_values["isbn"],
                    metadata_values["genres"],
                    metadata_values["year"],
                    metadata_values["duration"],
                    metadata_values["narrator"],
                    metadata_values["reviews"],
                    metadata_values["metadata_json"],
                    time.time(),
                ),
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

    def mark_virtual_storyteller(self, job_id: int) -> None:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET status = 'virtual_storyteller',
                completed_at = ?,
                error = 'Virtual narrator cannot be downloaded',
                file_path = NULL
            WHERE id = ?
            """,
            (time.time(), job_id),
        )
        self.connection.commit()

    def mark_delivery_failed(self, job_id: int, error: str, file_path: str) -> None:
        self.connection.execute(
            """
            UPDATE download_jobs
            SET status = 'failed',
                completed_at = ?,
                error = ?,
                file_path = ?
            WHERE id = ?
            """,
            (time.time(), error[:1000], file_path, job_id),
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

    def get_user_downloads_last_24h(self, user_id: int) -> list[sqlite3.Row]:
        cutoff = time.time() - 86400
        return self.connection.execute(
            """
            SELECT j.id, j.url, j.slug, j.status, j.file_path,
                   j.created_at, j.started_at, j.completed_at,
                   dm.title, dm.cover_url, dm.description, dm.author,
                   dm.rating, dm.series, dm.publisher, dm.isbn,
                   dm.genres, dm.year, dm.duration, dm.narrator,
                   dm.reviews
            FROM download_jobs j
            LEFT JOIN download_metadata dm ON dm.slug = j.slug
            WHERE j.user_id = ?
              AND j.created_at >= ?
              AND j.status IN (
                  'completed', 'failed', 'expired',
                  'unavailable', 'virtual_storyteller', 'not_audiobook'
              )
            ORDER BY COALESCE(j.completed_at, j.created_at) DESC
            LIMIT 50
            """,
            (user_id, cutoff),
        ).fetchall()

    def get_user_queue(self, user_id: int) -> list[sqlite3.Row]:
        return self.connection.execute(
            """
            SELECT id, url, slug, title, status, created_at, available_at
            FROM download_jobs
            WHERE user_id = ?
              AND status IN ('queued', 'processing')
            ORDER BY
                CASE WHEN status = 'processing' THEN 0 ELSE 1 END,
                available_at,
                created_at,
                id
            """,
            (user_id,),
        ).fetchall()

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

    def get_queue_eta(self, job_id: int) -> tuple[int, int]:
        job = self.connection.execute(
            """
            SELECT id, user_id, available_at, created_at
            FROM download_jobs
            WHERE id = ?
            """,
            (job_id,),
        ).fetchone()
        if job is None:
            return 0, 0

        position_row = self.connection.execute(
            """
            SELECT COUNT(*) AS position
            FROM download_jobs
            WHERE status = 'queued'
              AND (
                  created_at < ?
                  OR (created_at = ? AND id <= ?)
              )
            """,
            (job["created_at"], job["created_at"], job_id),
        ).fetchone()
        position = int(position_row["position"]) if position_row else 1

        average_row = self.connection.execute(
            """
            SELECT AVG(completed_at - started_at) AS average_seconds
            FROM download_jobs
            WHERE status = 'completed'
              AND started_at IS NOT NULL
              AND completed_at IS NOT NULL
              AND completed_at >= ?
            """,
            (time.time() - 86400,),
        ).fetchone()
        average_seconds = float(
            average_row["average_seconds"]
            if average_row and average_row["average_seconds"] is not None
            else 900
        )

        base_seconds = max(
            0,
            float(job["available_at"]) - time.time(),
        )
        ahead_count = max(0, position - 1)
        estimated_seconds = int(base_seconds + ahead_count * average_seconds)
        estimated_seconds = max(60, estimated_seconds)
        hours, remainder = divmod(estimated_seconds, 3600)
        minutes = max(0, (remainder + 59) // 60)
        if minutes == 60:
            hours += 1
            minutes = 0
        return position, int(hours * 3600 + minutes * 60)

    def files_to_expire(self, retention_seconds: int) -> list[sqlite3.Row]:
        cutoff = time.time() - retention_seconds
        return self.connection.execute(
            """
            SELECT id, file_path
            FROM download_jobs
            WHERE status IN ('completed', 'failed', 'delivery_failed')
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
            WHERE id = ? AND status IN ('completed', 'failed', 'delivery_failed')
            """,
            (job_id,),
        )
        self.connection.commit()

    def remove_download_url_by_file(self, file_path: str) -> None:
        self.connection.execute(
            "DELETE FROM download_urls WHERE file_path = ?",
            (file_path,),
        )
        self.connection.commit()

    def get_expired_download_urls(self) -> list[sqlite3.Row]:
        return self.connection.execute(
            """
            SELECT id, file_path
            FROM download_urls
            WHERE expires_at <= ?
            """,
            (time.time(),),
        ).fetchall()

    def remove_expired_download_url(self, download_id: int) -> None:
        self.connection.execute(
            "DELETE FROM download_urls WHERE id = ?",
            (download_id,),
        )
        self.connection.commit()

    def register_user(
        self,
        user_id: int,
        first_name: str | None = None,
        last_name: str | None = None,
        username: str | None = None,
    ) -> bool:
        now = time.time()
        existing = self.connection.execute(
            "SELECT 1 FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        self.connection.execute(
            """
            INSERT INTO users (
                user_id, language, first_name, last_name, username,
                registered_at, last_seen_at
            )
            VALUES (?, NULL, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                first_name = excluded.first_name,
                last_name = excluded.last_name,
                username = excluded.username,
                last_seen_at = excluded.last_seen_at
            """,
            (user_id, first_name, last_name, username, now, now),
        )
        self.connection.commit()
        return existing is None

    def get_user_language(self, user_id: int) -> str | None:
        row = self.connection.execute(
            "SELECT language FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return str(row["language"]) if row and row["language"] else None

    def set_user_language(self, user_id: int, language: str) -> None:
        now = time.time()
        self.connection.execute(
            """
            INSERT INTO users (user_id, language, registered_at, last_seen_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                language = excluded.language,
                last_seen_at = excluded.last_seen_at
            """,
            (user_id, language, now, now),
        )
        self.connection.commit()

    def log_donation(
        self,
        user_id: int,
        stars: int,
        payload: str,
        telegram_charge_id: str,
        provider_charge_id: str,
    ) -> bool:
        cursor = self.connection.execute(
            """
            INSERT OR IGNORE INTO donations (
                user_id, stars, payload, telegram_charge_id,
                provider_charge_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                stars,
                payload,
                telegram_charge_id,
                provider_charge_id,
                time.time(),
            ),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def get_admin_stats(self) -> sqlite3.Row:
        return self.connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM users) AS users,
                (SELECT COUNT(*) FROM users WHERE registered_at >= ?) AS users_today,
                (SELECT COUNT(*) FROM users WHERE last_seen_at >= ?) AS active_today,
                (SELECT COUNT(*) FROM download_jobs WHERE status = 'queued') AS queued,
                (SELECT COUNT(*) FROM download_jobs WHERE status = 'processing') AS processing,
                (SELECT COUNT(*) FROM download_jobs WHERE status = 'completed') AS completed,
                (SELECT COUNT(*) FROM download_jobs WHERE status = 'failed') AS failed,
                (SELECT COUNT(*) FROM download_jobs WHERE created_at >= ?) AS downloads_today,
                (SELECT COUNT(*) FROM donations) AS donations,
                (SELECT COALESCE(SUM(stars), 0) FROM donations) AS stars
            """,
            (time.time() - 86400, time.time() - 86400, time.time() - 86400),
        ).fetchone()

    def get_user_stats(self) -> list[sqlite3.Row]:
        return self.connection.execute(
            """
            SELECT u.user_id,
                   u.language,
                   u.first_name,
                   u.last_name,
                   u.username,
                   u.last_seen_at,
                   COUNT(j.id) AS jobs
            FROM users u
            LEFT JOIN download_jobs j ON j.user_id = u.user_id
            GROUP BY u.user_id
            ORDER BY jobs DESC, u.last_seen_at DESC
            LIMIT 10
            """
        ).fetchall()

    def get_users_missing_profile(self) -> list[int]:
        rows = self.connection.execute(
            """
            SELECT user_id
            FROM users
            WHERE first_name IS NULL
               OR last_name IS NULL
               OR username IS NULL
            ORDER BY last_seen_at DESC
            """
        ).fetchall()
        return [int(row["user_id"]) for row in rows]

    def update_user_profile(
        self,
        user_id: int,
        first_name: str | None,
        last_name: str | None,
        username: str | None,
    ) -> None:
        self.connection.execute(
            """
            UPDATE users
            SET first_name = COALESCE(?, first_name),
                last_name = COALESCE(?, last_name),
                username = COALESCE(?, username),
                last_seen_at = ?
            WHERE user_id = ?
            """,
            (
                first_name,
                last_name,
                username,
                time.time(),
                user_id,
            ),
        )
        self.connection.commit()

    def get_download_stats(self) -> sqlite3.Row:
        return self.connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM download_jobs) AS total,
                (SELECT COUNT(*) FROM download_jobs WHERE created_at >= ?) AS today,
                (SELECT COUNT(*) FROM download_jobs WHERE status = 'completed') AS completed,
                (SELECT COUNT(*) FROM download_jobs WHERE status = 'failed') AS failed,
                (SELECT COUNT(*) FROM download_jobs WHERE status = 'queued') AS queued,
                (SELECT COUNT(*) FROM download_jobs WHERE status = 'processing') AS processing
            """,
            (time.time() - 86400,),
        ).fetchone()

    def close(self) -> None:
        self.connection.close()
