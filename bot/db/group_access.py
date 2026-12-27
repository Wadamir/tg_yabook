"""Persistent, deny-by-default group approval, using the existing database."""

from __future__ import annotations

import time

from bot.db.db import Database


class GroupAccess:
    """Approval store.

    ``create=False`` attaches to an existing table only and degrades into a
    no-op when the feature was never initialised: revocation triggered by a
    group membership event must keep working while ``ENABLE_APPROVED_GROUPS``
    is off, without creating the table on a first run.
    """

    def __init__(self, db: Database, create: bool = True):
        self.db = db
        if create:
            db.execute_write("""
                    CREATE TABLE IF NOT EXISTS approved_groups (
                        chat_id INTEGER PRIMARY KEY CHECK(chat_id < 0),
                        requested_by INTEGER NOT NULL,
                        status TEXT NOT NULL CHECK(status IN ('pending','approved','revoked')),
                        requested_at REAL NOT NULL, approved_by INTEGER, approved_at REAL
                    )
            """)
            self.available = True
        else:
            self.available = (
                db.fetch_one(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='approved_groups'"
                )
                is not None
            )

    def status(self, chat_id: int) -> str:
        if chat_id >= 0 or not self.available:
            return "unknown"
        row = self.db.fetch_one("SELECT status FROM approved_groups WHERE chat_id=?", (chat_id,))
        return str(row[0]) if row else "unknown"

    def request(self, chat_id: int, user_id: int) -> bool:
        """Returns True only for a new/reopened request, not duplicates."""
        if chat_id >= 0 or user_id <= 0 or not self.available:
            return False
        return (
            self.db.execute_write(
                """
                INSERT INTO approved_groups(chat_id,requested_by,status,requested_at)
                VALUES (?,?,'pending',?)
                ON CONFLICT(chat_id) DO UPDATE SET requested_by=excluded.requested_by,
                    status='pending',requested_at=excluded.requested_at,approved_by=NULL,approved_at=NULL
                WHERE approved_groups.status='revoked'
        """,
                (chat_id, user_id, time.time()),
            )
            == 1
        )

    def approve(self, chat_id: int, admin_id: int) -> bool:
        if chat_id >= 0 or admin_id <= 0 or not self.available:
            return False
        return (
            self.db.execute_write(
                """
                UPDATE approved_groups SET status='approved',approved_by=?,approved_at=?
                WHERE chat_id=? AND status='pending'
        """,
                (admin_id, time.time(), chat_id),
            )
            == 1
        )

    def pending_ids(self, before: int = 0, limit: int = 26) -> list[int]:
        """Page pending requests in descending chat-ID order; no user details."""
        if not self.available:
            return []
        rows = self.db.fetch_all(
            "SELECT chat_id FROM approved_groups WHERE status='pending' AND chat_id<? "
            "ORDER BY chat_id DESC LIMIT ?",
            (before, min(max(limit, 1), 26)),
        )
        return [int(row[0]) for row in rows]

    def revoke(self, chat_id: int) -> bool:
        if not self.available:
            return False
        return (
            self.db.execute_write(
                "UPDATE approved_groups SET status='revoked',approved_by=NULL,approved_at=NULL WHERE chat_id=? AND status IN ('pending','approved')",
                (chat_id,),
            )
            == 1
        )
