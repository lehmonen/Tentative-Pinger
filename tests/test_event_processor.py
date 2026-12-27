from datetime import datetime, timedelta, timezone

import pytest

from raid_reminder.event_processor import Event, SignupSchemaError, parse_signups, reminder_due, tentative_user_ids


def payload(categories):
    class_names = {
        "signed": "Warrior",
        "late": "Late",
        "tentative": "Tentative",
        "bench": "Bench",
        "absent": "Absence",
    }
    return {
        "signUps": [
            {"userId": str(index), "className": class_names[category], "status": "primary"}
            for index, category in enumerate(categories)
        ]
    }


def test_all_documented_signup_categories_are_parsed():
    result = parse_signups(payload(["signed", "late", "tentative", "bench", "absent"]))
    assert [item.category for item in result] == ["signed", "late", "tentative", "bench", "absent"]


def test_only_tentative_users_are_selected():
    assert tentative_user_ids(payload(["signed", "late", "tentative", "bench", "absent"])) == ["2"]


def test_queued_is_not_a_tentative_category():
    assert tentative_user_ids({"signUps": [{"userId": "1", "className": "Queued", "status": "primary"}]}) == []


def test_empty_signups_are_valid_and_have_no_tentative_users():
    assert tentative_user_ids({"signUps": []}) == []


def test_category_property_must_be_unambiguous():
    with pytest.raises(SignupSchemaError):
        parse_signups({"signUps": [{"userId": "1", "status": "tentative"}]})


def test_status_is_not_used_as_signup_category():
    payload_data = {"signUps": [{"userId": "1", "className": "Warrior", "status": "tentative"}]}
    assert tentative_user_ids(payload_data) == []


def test_reminder_windows_use_utc():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    event = Event("e", "Raid", now + timedelta(hours=23), "channel")
    assert reminder_due(event, now, 24, 8)
    assert not reminder_due(event, now, 8)


def test_eight_hour_window():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    event = Event("e", "Raid", now + timedelta(hours=7), "channel")
    assert reminder_due(event, now, 8)
    assert not reminder_due(event, now, 24, 8)


def test_delayed_run_does_not_send_24_hour_reminder_after_8_hour_point():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    event = Event("e", "Raid", now + timedelta(hours=7), "channel")
    assert not reminder_due(event, now, 24, 8)
    assert reminder_due(event, now, 8)


def test_started_event_is_not_due_for_either_reminder():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    event = Event("e", "Raid", now - timedelta(minutes=1), "channel")
    assert not reminder_due(event, now, 24, 8)
    assert not reminder_due(event, now, 8)

