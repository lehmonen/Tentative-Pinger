from __future__ import annotations

import logging
from typing import Any

import requests


LOGGER = logging.getLogger(__name__)


class RaidHelperApiError(RuntimeError):
    """An API request failed or returned an unexpected response."""


class RaidHelperApiClient:
    base_url = "https://raid-helper.xyz/api/v4"

    def __init__(self, api_key: str, timeout_seconds: float = 15.0, session: requests.Session | None = None):
        self._session = session or requests.Session()
        self._session.headers.update({"Authorization": api_key, "Accept": "application/json"})
        self._timeout = timeout_seconds

    def _get_json(self, path: str) -> Any:
        try:
            response = self._session.get(f"{self.base_url}{path}", timeout=self._timeout)
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "unknown")
                raise RaidHelperApiError(f"Raid-Helper rate limited the request (Retry-After: {retry_after})")
            response.raise_for_status()
            return response.json()
        except requests.Timeout as exc:
            raise RaidHelperApiError(f"Raid-Helper request timed out: {path}") from exc
        except requests.RequestException as exc:
            raise RaidHelperApiError(f"Raid-Helper request failed: {path}: {exc}") from exc
        except ValueError as exc:
            raise RaidHelperApiError(f"Raid-Helper returned malformed JSON: {path}") from exc

    def list_server_events(self, guild_id: str) -> list[dict[str, Any]]:
        payload = self._get_json(f"/servers/{guild_id}/events")
        if not isinstance(payload, dict) or not isinstance(payload.get("postedEvents"), list):
            raise RaidHelperApiError("Expected an object containing a postedEvents array")
        if not all(isinstance(item, dict) for item in payload["postedEvents"]):
            raise RaidHelperApiError("postedEvents contained a non-object item")
        return payload["postedEvents"]

    def get_event(self, event_id: str) -> dict[str, Any]:
        payload = self._get_json(f"/events/{event_id}")
        if not isinstance(payload, dict):
            raise RaidHelperApiError("Expected a JSON object for an event")
        return payload

