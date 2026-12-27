from __future__ import annotations

from datetime import datetime, timezone
import sqlite3
from pathlib import Path


def _utc_datetime(value: str | datetime) -> datetime:
    """Normalize SQLite/PostgreSQL timestamp values to an aware UTC datetime."""
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class ReminderDatabase:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS reminder_history (
                event_id TEXT NOT NULL,
                reminder_interval INTEGER NOT NULL,
                sent_at TEXT NOT NULL,
                status TEXT NOT NULL,
                PRIMARY KEY (event_id, reminder_interval)
            )"""
        )
        self._add_message_columns()

    def _add_message_columns(self) -> None:
        columns = {row[1] for row in self._connection.execute("PRAGMA table_info(reminder_history)")}
        for column in ("message_id", "delete_at", "deleted_at"):
            if column not in columns:
                self._connection.execute(f"ALTER TABLE reminder_history ADD COLUMN {column} TEXT")

    def try_claim(self, event_id: str, interval: int, stale_after_seconds: int = 900) -> bool:
        now = datetime.now(timezone.utc)
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT sent_at, status FROM reminder_history WHERE event_id=? AND reminder_interval=?",
                (event_id, interval),
            ).fetchone()
            if row and row[1] == "sent":
                self._connection.execute("ROLLBACK")
                return False
            if row and row[1] == "pending":
                age = (now - _utc_datetime(row[0])).total_seconds()
                if age < stale_after_seconds:
                    self._connection.execute("ROLLBACK")
                    return False
            self._connection.execute(
                "INSERT OR REPLACE INTO reminder_history(event_id, reminder_interval, sent_at, status) VALUES (?, ?, ?, 'pending')",
                (event_id, interval, now.isoformat()),
            )
            self._connection.execute("COMMIT")
            return True
        except Exception:
            self._connection.execute("ROLLBACK")
            raise

    def mark_sent(
        self,
        event_id: str,
        interval: int,
        message_id: str | None = None,
        delete_at: datetime | None = None,
    ) -> None:
        self._connection.execute(
            "UPDATE reminder_history SET sent_at=?, status='sent', message_id=?, delete_at=? "
            "WHERE event_id=? AND reminder_interval=?",
            (
                datetime.now(timezone.utc).isoformat(),
                message_id,
                delete_at.isoformat() if delete_at else None,
                event_id,
                interval,
            ),
        )

    def due_for_deletion(self, now: datetime) -> list[tuple[str, str]]:
        rows = self._connection.execute(
            "SELECT event_id, message_id FROM reminder_history "
            "WHERE status='sent' AND message_id IS NOT NULL AND delete_at IS NOT NULL "
            "AND deleted_at IS NULL AND delete_at <= ?",
            (now.astimezone(timezone.utc).isoformat(),),
        ).fetchall()
        return [(row[0], row[1]) for row in rows]

    def mark_deleted(self, event_id: str, message_id: str) -> None:
        self._connection.execute(
            "UPDATE reminder_history SET deleted_at=? WHERE event_id=? AND message_id=?",
            (datetime.now(timezone.utc).isoformat(), event_id, message_id),
        )

    def release_claim(self, event_id: str, interval: int) -> None:
        self._connection.execute(
            "DELETE FROM reminder_history WHERE event_id=? AND reminder_interval=? AND status='pending'",
            (event_id, interval),
        )

    def was_sent(self, event_id: str, interval: int) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM reminder_history WHERE event_id=? AND reminder_interval=? AND status='sent'",
            (event_id, interval),
        ).fetchone()
        return row is not None

    def close(self) -> None:
        self._connection.close()


class PostgresReminderDatabase:
    """Persistent equivalent of ReminderDatabase for ephemeral runners."""

    def __init__(self, database_url: str):
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("PostgreSQL support requires the psycopg dependency") from exc
        self._connection = psycopg.connect(database_url, autocommit=True)
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS reminder_history (
                event_id TEXT NOT NULL,
                reminder_interval INTEGER NOT NULL,
                sent_at TEXT NOT NULL,
                status TEXT NOT NULL,
                PRIMARY KEY (event_id, reminder_interval)
            )"""
        )
        self._add_message_columns()

    def _add_message_columns(self) -> None:
        columns = {
            row[0]
            for row in self._connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name='reminder_history'"
            )
        }
        for column in ("message_id", "delete_at", "deleted_at"):
            if column not in columns:
                self._connection.execute(f"ALTER TABLE reminder_history ADD COLUMN {column} TEXT")

    def try_claim(self, event_id: str, interval: int, stale_after_seconds: int = 900) -> bool:
        now = datetime.now(timezone.utc)
        with self._connection.transaction():
            row = self._connection.execute(
                "SELECT sent_at, status FROM reminder_history "
                "WHERE event_id=%s AND reminder_interval=%s FOR UPDATE",
                (event_id, interval),
            ).fetchone()
            if row and row[1] == "sent":
                return False
            if row and row[1] == "pending":
                age = (now - _utc_datetime(row[0])).total_seconds()
                if age < stale_after_seconds:
                    return False
            if row:
                self._connection.execute(
                    "UPDATE reminder_history SET sent_at=%s, status='pending' "
                    "WHERE event_id=%s AND reminder_interval=%s",
                    (now.isoformat(), event_id, interval),
                )
            else:
                inserted = self._connection.execute(
                    """INSERT INTO reminder_history(event_id, reminder_interval, sent_at, status)
                       VALUES (%s, %s, %s, 'pending')
                       ON CONFLICT(event_id, reminder_interval) DO NOTHING
                       RETURNING event_id""",
                    (event_id, interval, now.isoformat()),
                ).fetchone()
                if inserted is None:
                    return False
            return True

    def mark_sent(
        self,
        event_id: str,
        interval: int,
        message_id: str | None = None,
        delete_at: datetime | None = None,
    ) -> None:
        self._connection.execute(
            "UPDATE reminder_history SET sent_at=%s, status='sent', message_id=%s, delete_at=%s "
            "WHERE event_id=%s AND reminder_interval=%s",
            (
                datetime.now(timezone.utc).isoformat(),
                message_id,
                delete_at.isoformat() if delete_at else None,
                event_id,
                interval,
            ),
        )

    def due_for_deletion(self, now: datetime) -> list[tuple[str, str]]:
        rows = self._connection.execute(
            "SELECT event_id, message_id FROM reminder_history "
            "WHERE status='sent' AND message_id IS NOT NULL AND delete_at IS NOT NULL "
            "AND deleted_at IS NULL AND delete_at <= %s",
            (now.astimezone(timezone.utc).isoformat(),),
        ).fetchall()
        return [(row[0], row[1]) for row in rows]

    def mark_deleted(self, event_id: str, message_id: str) -> None:
        self._connection.execute(
            "UPDATE reminder_history SET deleted_at=%s WHERE event_id=%s AND message_id=%s",
            (datetime.now(timezone.utc).isoformat(), event_id, message_id),
        )

    def release_claim(self, event_id: str, interval: int) -> None:
        self._connection.execute(
            "DELETE FROM reminder_history WHERE event_id=%s AND reminder_interval=%s AND status='pending'",
            (event_id, interval),
        )

    def was_sent(self, event_id: str, interval: int) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM reminder_history WHERE event_id=%s AND reminder_interval=%s AND status='sent'",
            (event_id, interval),
        ).fetchone()
        return row is not None

    def close(self) -> None:
        self._connection.close()


def create_database(database_url: str, sqlite_path: str | Path) -> ReminderDatabase | PostgresReminderDatabase:
    if database_url:
        return PostgresReminderDatabase(database_url)
    return ReminderDatabase(sqlite_path)

