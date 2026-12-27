from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable


SIGNUP_CATEGORIES = frozenset({"signed", "late", "tentative", "bench", "absent"})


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


def _category_keys(signups: Iterable[dict[str, Any]]) -> set[str]:
    keys: set[str] = set()
    for signup in signups:
        for key, value in signup.items():
            if isinstance(value, str) and value.lower() in SIGNUP_CATEGORIES:
                keys.add(key)
    return keys


def parse_signups(event_payload: dict[str, Any], category_key: str | None = None) -> list[Signup]:
    """Parse signups without assuming the category property's name.

    The category key is discovered only when exactly one property contains the
    documented category values. A caller may pass a key after verifying it in
    diagnostic output. ``userId`` is the documented Discord ID property.
    """
    raw_signups = event_payload.get("signUps")
    if not isinstance(raw_signups, list) or not all(isinstance(item, dict) for item in raw_signups):
        raise SignupSchemaError("Expected event.signUps to be an array of objects")
    if not raw_signups:
        return []
    if category_key is None:
        keys = _category_keys(raw_signups)
        if len(keys) != 1:
            raise SignupSchemaError(
                "Could not determine a unique signup category property; "
                f"observed candidate properties: {sorted(keys)}. Run diagnostic mode."
            )
        category_key = next(iter(keys))
    result: list[Signup] = []
    for index, raw in enumerate(raw_signups):
        user_id = raw.get("userId")
        category = raw.get(category_key)
        if not isinstance(user_id, str) or not user_id:
            raise SignupSchemaError(f"signUps[{index}].userId is missing or not a string")
        if not isinstance(category, str) or category.lower() not in SIGNUP_CATEGORIES:
            raise SignupSchemaError(f"signUps[{index}].{category_key} is not a documented signup category")
        result.append(Signup(user_id=user_id, category=category.lower()))
    return result


def tentative_user_ids(event_payload: dict[str, Any], category_key: str | None = None) -> list[str]:
    return [signup.user_id for signup in parse_signups(event_payload, category_key) if signup.category == "tentative"]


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

