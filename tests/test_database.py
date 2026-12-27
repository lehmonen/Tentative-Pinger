from datetime import datetime, timezone

from raid_reminder.database import ReminderDatabase, _utc_datetime
from raid_reminder.database import PostgresReminderDatabase


class _Result:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class _Transaction:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


class _FakePostgresConnection:
    def __init__(self):
        self.row = None

    def transaction(self):
        return _Transaction()

    def execute(self, query, params=()):
        if query.startswith("SELECT sent_at"):
            return _Result(self.row)
        if query.startswith("INSERT INTO"):
            if self.row is None:
                self.row = (params[2], "pending")
                return _Result((params[0],))
            return _Result(None)
        if query.startswith("UPDATE reminder_history SET sent_at"):
            self.row = (params[0], "sent") if "status='sent'" in query else (params[0], "pending")
            return _Result()
        if query.startswith("SELECT 1"):
            return _Result((1,) if self.row and self.row[1] == "sent" else None)
        raise AssertionError(f"unexpected SQL: {query}")


def test_duplicate_prevention_and_restart_persistence(tmp_path):
    path = tmp_path / "reminders.sqlite3"
    first = ReminderDatabase(path)
    assert first.try_claim("event", 24)
    first.mark_sent("event", 24)
    first.close()

    second = ReminderDatabase(path)
    assert second.was_sent("event", 24)
    assert not second.try_claim("event", 24)
    second.close()


def test_failed_delivery_can_release_claim(tmp_path):
    database = ReminderDatabase(tmp_path / "reminders.sqlite3")
    assert database.try_claim("event", 12)
    database.release_claim("event", 12)
    assert database.try_claim("event", 12)
    database.close()


def test_timestamps_are_normalized_to_aware_utc():
    naive = _utc_datetime("2026-01-01T12:00:00")
    aware = _utc_datetime(datetime(2026, 1, 1, 14, 0, tzinfo=timezone.utc))
    assert naive.tzinfo == timezone.utc
    assert aware.tzinfo == timezone.utc


def test_postgres_claim_and_sent_state_prevent_duplicate_runs():
    database = PostgresReminderDatabase.__new__(PostgresReminderDatabase)
    database._connection = _FakePostgresConnection()
    assert database.try_claim("event", 24)
    database.mark_sent("event", 24)
    assert database.was_sent("event", 24)
    assert not database.try_claim("event", 24)

