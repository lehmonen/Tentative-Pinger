from __future__ import annotations

import requests


class DiscordWebhookError(RuntimeError):
    pass


class DiscordWebhook:
    def __init__(self, url: str, timeout_seconds: float = 15.0, session: requests.Session | None = None):
        self.url = url
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()

    def send(self, content: str, user_ids: list[str]) -> str:
        payload = {"content": content, "allowed_mentions": {"parse": [], "users": user_ids}}
        try:
            response = self.session.post(
                self.url,
                params={"wait": "true"},
                json=payload,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise DiscordWebhookError(f"Discord webhook request failed: {exc}") from exc
        try:
            message_id = response.json()["id"]
        except (ValueError, KeyError, TypeError) as exc:
            raise DiscordWebhookError("Discord webhook response did not contain a message ID") from exc
        if not isinstance(message_id, str) or not message_id:
            raise DiscordWebhookError("Discord webhook response contained an invalid message ID")
        return message_id

    def delete(self, message_id: str) -> None:
        try:
            response = self.session.delete(
                f"{self.url}/messages/{message_id}",
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise DiscordWebhookError(f"Discord webhook message deletion failed: {exc}") from exc

