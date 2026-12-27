from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


def _bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    api_key: str
    webhook_url: str
    guild_id: str
    channel_id: str
    poll_interval_seconds: int = 300
    reminder_intervals_hours: tuple[int, ...] = (24, 8)
    api_timeout_seconds: float = 15.0
    log_level: str = "INFO"
    dry_run: bool = False
    database_path: Path = Path("raid_reminders.sqlite3")
    database_url: str = ""
    diagnostic_mode: bool = False

    @classmethod
    def from_env(cls, env_file: str | Path | None = ".env") -> "Settings":
        if env_file:
            load_dotenv(env_file)
        intervals = tuple(
            int(item.strip())
            for item in os.getenv("REMINDER_INTERVALS_HOURS", "24,8").split(",")
            if item.strip()
        )
        if not intervals:
            raise ValueError("REMINDER_INTERVALS_HOURS must contain at least one interval")
        return cls(
            api_key=os.getenv("RH_API_KEY", ""),
            webhook_url=os.getenv("DISCORD_WEBHOOK_URL", ""),
            guild_id=os.getenv("DISCORD_GUILD_ID", ""),
            channel_id=os.getenv("DISCORD_CHANNEL_ID", ""),
            poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "300")),
            reminder_intervals_hours=intervals,
            api_timeout_seconds=float(os.getenv("API_TIMEOUT_SECONDS", "15")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            dry_run=_bool(os.getenv("DRY_RUN"), False),
            database_path=Path(os.getenv("DATABASE_PATH", "raid_reminders.sqlite3")),
            database_url=os.getenv("DATABASE_URL", ""),
            diagnostic_mode=_bool(os.getenv("DIAGNOSTIC_MODE"), False),
        )

