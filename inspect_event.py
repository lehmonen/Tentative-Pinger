"""Temporary diagnostic tool for inspecting a real Raid-Helper signup payload.

This script only fetches one event and writes its raw ``signUps`` array. It
does not invoke the reminder service or send Discord messages.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from raid_reminder.config import Settings  # noqa: E402
from raid_reminder.raid_helper_api import RaidHelperApiClient, RaidHelperApiError  # noqa: E402


OUTPUT_PATH = PROJECT_ROOT / "signup_sample.json"


def main() -> int:
    event_id = input("Raid-Helper event ID: ").strip()
    if not event_id:
        print("An event ID is required.", file=sys.stderr)
        return 2

    try:
        settings = Settings.from_env()
        event = RaidHelperApiClient(
            settings.api_key,
            timeout_seconds=settings.api_timeout_seconds,
        ).get_event(event_id)
        signups = event.get("signUps")
        if not isinstance(signups, list):
            print("The event response did not contain a signUps JSON array.", file=sys.stderr)
            return 1
        serialized = json.dumps(signups, indent=2, ensure_ascii=False)
        OUTPUT_PATH.write_text(serialized + "\n", encoding="utf-8")
        print(serialized)
        print(f"\nSaved the signup array to {OUTPUT_PATH}")
        return 0
    except RaidHelperApiError as exc:
        print(f"Raid-Helper request failed: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"Diagnostic output failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

