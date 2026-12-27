from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any


SIGNUP_CATEGORIES = frozenset({"signed", "late", "tentative", "bench", "absent"})
DEFAULT_SIGNUP_CATEGORIES = frozenset({"late", "tentative", "bench", "absence", "absent"})


class SignupSchemaError(ValueError):
    """The API payload does not expose an unambiguous signup category."""


@dataclass(frozen=True)
class Signup:
    user_id: str
    category: str


@dataclass(frozen=True)
class Event:
    event_id: str
    title: str
    start_time: datetime
    channel_id: str


def parse_signups(event_payload: dict[str, Any]) -> list[Signup]:
    """Parse the verified Raid-Helper signup schema.

    ``className`` contains the signup category for default categories such as
    Tentative, Bench, Late, and Absence. Other class names represent regular
    signed users. ``status`` is deliberately ignored because it describes
    placement (for example ``primary``), not the signup category.
    """
    raw_signups = event_payload.get("signUps")
    if not isinstance(raw_signups, list) or not all(isinstance(item, dict) for item in raw_signups):
        raise SignupSchemaError("Expected event.signUps to be an array of objects")
    if not raw_signups:
        return []
    result: list[Signup] = []
    for index, raw in enumerate(raw_signups):
        user_id = raw.get("userId")
        class_name = raw.get("className")
        if not isinstance(user_id, str) or not user_id:
            raise SignupSchemaError(f"signUps[{index}].userId is missing or not a string")
        if not isinstance(class_name, str) or not class_name:
            raise SignupSchemaError(f"signUps[{index}].className is missing or not a string")
        normalized_class = class_name.casefold()
        category = "absent" if normalized_class == "absence" else normalized_class
        if category not in DEFAULT_SIGNUP_CATEGORIES:
            category = "signed"
        result.append(Signup(user_id=user_id, category=category.lower()))
    return result


def tentative_user_ids(event_payload: dict[str, Any]) -> list[str]:
    return [signup.user_id for signup in parse_signups(event_payload) if signup.category == "tentative"]


def parse_event(payload: dict[str, Any]) -> Event:
    event_id = payload.get("id")
    title = payload.get("title")
    start_time = payload.get("startTime")
    channel_id = payload.get("channelId")
    if not all(isinstance(value, str) and value for value in (event_id, title, channel_id)):
        raise ValueError("Event must contain non-empty id, title, and channelId strings")
    if not isinstance(start_time, (int, float)):
        raise ValueError("Event startTime must be a Unix timestamp")
    return Event(
        event_id=event_id,
        title=title,
        start_time=datetime.fromtimestamp(start_time, tz=timezone.utc),
        channel_id=channel_id,
    )


def reminder_due(event: Event, now: datetime, interval_hours: int) -> bool:
    now_utc = now.astimezone(timezone.utc)
    remaining = event.start_time - now_utc
    return timedelta(0) < remaining <= timedelta(hours=interval_hours) and (
        interval_hours == 12 or remaining > timedelta(hours=12)
    )

