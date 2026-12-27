from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from .database import ReminderDatabase
from .discord_webhook import DiscordWebhook
from .event_processor import parse_event, reminder_due, tentative_user_ids
from .raid_helper_api import RaidHelperApiClient


LOGGER = logging.getLogger(__name__)


class ReminderService:
    def __init__(self, api: RaidHelperApiClient, database: ReminderDatabase, webhook: DiscordWebhook | None,
                 guild_id: str, channel_id: str, intervals: tuple[int, ...], dry_run: bool = True):
        self.api = api
        self.database = database
        self.webhook = webhook
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.intervals = intervals
        self.dry_run = dry_run

    def process_once(self, now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        self._delete_expired_messages(now)
        for summary in self.api.list_server_events(self.guild_id):
            event_id = summary.get("id")
            if not isinstance(event_id, str) or summary.get("channelId") != self.channel_id:
                continue
            try:
                event = parse_event(self.api.get_event(event_id))
            except Exception:
                LOGGER.exception("Skipping malformed event %r", event_id)
                continue
            ordered_intervals = sorted(set(self.intervals), reverse=True)
            for index, interval in enumerate(ordered_intervals):
                next_interval = ordered_intervals[index + 1] if index + 1 < len(ordered_intervals) else 0
                if not reminder_due(event, now, interval, next_interval) or self.database.was_sent(event.event_id, interval):
                    continue
                try:
                    fresh_payload = self.api.get_event(event.event_id)
                    user_ids = tentative_user_ids(fresh_payload)
                except Exception:
                    LOGGER.exception("Could not recheck signups for event %s", event.event_id)
                    continue
                if not user_ids:
                    LOGGER.info("No Tentative users for event %s at %sh", event.event_id, interval)
                    continue
                content = (
                    f"**Raid Reminder – {interval} Hours Remaining!**\n\n"
                    f"Raid: {event.title}\n\n"
                    f"{' '.join(f'<@{user_id}>' for user_id in user_ids)}\n\n"
                    "You are currently marked as Tentative for this raid.\n\n"
                    "Please confirm your attendance or update your signup status!"
                )
                if self.dry_run:
                    LOGGER.info("DRY RUN: would send %sh reminder for %s to %s", interval, event.event_id, user_ids)
                    continue
                if self.webhook is None:
                    LOGGER.error("Production mode requires DISCORD_WEBHOOK_URL")
                    continue
                if not self.database.try_claim(event.event_id, interval):
                    continue
                try:
                    message_id = self.webhook.send(content, user_ids)
                    self.database.mark_sent(event.event_id, interval, message_id, now + timedelta(hours=3))
                    LOGGER.info("Sent %sh reminder for event %s", interval, event.event_id)
                except Exception:
                    self.database.release_claim(event.event_id, interval)
                    LOGGER.exception("Reminder delivery failed for event %s", event.event_id)

    def _delete_expired_messages(self, now: datetime) -> None:
        if self.dry_run or self.webhook is None:
            return
        for event_id, message_id in self.database.due_for_deletion(now):
            try:
                self.webhook.delete(message_id)
                self.database.mark_deleted(event_id, message_id)
                LOGGER.info("Deleted reminder message for event %s", event_id)
            except Exception:
                LOGGER.exception("Could not delete reminder message for event %s", event_id)

