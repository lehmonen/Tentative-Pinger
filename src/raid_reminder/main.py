from __future__ import annotations

import argparse
import json
import logging
import time

from .config import Settings
from .database import create_database
from .discord_webhook import DiscordWebhook
from .logging_config import configure_logging
from .raid_helper_api import RaidHelperApiClient
from .reminder_service import ReminderService


LOGGER = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--diagnostic", action="store_true", help="Print raw event JSON and never send messages")
    parser.add_argument("--loop", action="store_true", help="Keep polling continuously (for non-GitHub deployments)")
    args = parser.parse_args()
    settings = Settings.from_env()
    configure_logging(settings.log_level)
    api = RaidHelperApiClient(settings.api_key, settings.api_timeout_seconds)

    if args.diagnostic or settings.diagnostic_mode:
        events = api.list_server_events(settings.guild_id)
        for summary in events:
            event_id = summary.get("id")
            if isinstance(event_id, str):
                print(json.dumps(api.get_event(event_id), indent=2, sort_keys=True))
        return

    database = create_database(settings.database_url, settings.database_path)
    webhook = None if settings.dry_run else DiscordWebhook(settings.webhook_url, settings.api_timeout_seconds)
    service = ReminderService(
        api, database, webhook, settings.guild_id, settings.channel_id,
        settings.reminder_intervals_hours, settings.dry_run,
    )
    try:
        if not args.loop:
            service.process_once()
            return
        while True:
            try:
                service.process_once()
            except Exception:
                LOGGER.exception("Polling cycle failed; will retry")
            time.sleep(settings.poll_interval_seconds)
    finally:
        database.close()


if __name__ == "__main__":
    main()

