from __future__ import annotations

import requests


class DiscordWebhookError(RuntimeError):
    pass


class DiscordWebhook:
    def __init__(self, url: str, timeout_seconds: float = 15.0, session: requests.Session | None = None):
        self.url = url
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()

    def send(self, content: str, user_ids: list[str]) -> None:
        payload = {"content": content, "allowed_mentions": {"parse": [], "users": user_ids}}
        try:
            response = self.session.post(self.url, json=payload, timeout=self.timeout_seconds)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise DiscordWebhookError(f"Discord webhook request failed: {exc}") from exc

