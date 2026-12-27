from datetime import datetime, timedelta, timezone

from raid_reminder.database import ReminderDatabase
from raid_reminder.reminder_service import ReminderService


class FakeApi:
    def __init__(self):
        self.calls = 0

    def list_server_events(self, guild_id):
        return [{"id": "event", "channelId": "channel"}]

    def get_event(self, event_id):
        self.calls += 1
        return {
            "id": "event", "title": "Raid", "channelId": "channel",
            "startTime": (datetime.now(timezone.utc) + timedelta(hours=11)).timestamp(),
            "signUps": [{"userId": "1", "className": "Tentative", "status": "primary"}, {"userId": "2", "className": "Warrior", "status": "primary"}],
        }


class FakeWebhook:
    def __init__(self, fail=False):
        self.messages = []
        self.fail = fail

    def send(self, content, user_ids):
        if self.fail:
            raise RuntimeError("delivery failed")
        self.messages.append((content, user_ids))


def test_dry_run_does_not_send_or_record(tmp_path):
    api = FakeApi()
    database = ReminderDatabase(tmp_path / "db.sqlite3")
    webhook = FakeWebhook()
    service = ReminderService(api, database, webhook, "guild", "channel", (12,), dry_run=True)
    service.process_once(datetime.now(timezone.utc))
    assert webhook.messages == []
    assert not database.was_sent("event", 12)


def test_webhook_failure_does_not_mark_sent(tmp_path):
    api = FakeApi()
    database = ReminderDatabase(tmp_path / "db.sqlite3")
    service = ReminderService(api, database, FakeWebhook(fail=True), "guild", "channel", (12,), dry_run=False)
    service.process_once(datetime.now(timezone.utc))
    assert not database.was_sent("event", 12)


def test_fresh_signup_data_is_used_before_delivery(tmp_path):
    api = FakeApi()
    database = ReminderDatabase(tmp_path / "db.sqlite3")
    webhook = FakeWebhook()
    service = ReminderService(api, database, webhook, "guild", "channel", (12,), dry_run=False)
    service.process_once(datetime.now(timezone.utc))
    assert webhook.messages[0][1] == ["1"]
    assert database.was_sent("event", 12)


def test_separate_check_runs_share_duplicate_state(tmp_path):
    api = FakeApi()
    database = ReminderDatabase(tmp_path / "db.sqlite3")
    webhook = FakeWebhook()
    service = ReminderService(api, database, webhook, "guild", "channel", (12,), dry_run=False)
    service.process_once(datetime.now(timezone.utc))
    service.process_once(datetime.now(timezone.utc))
    assert len(webhook.messages) == 1

