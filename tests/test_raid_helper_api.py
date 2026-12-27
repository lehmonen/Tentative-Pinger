import requests

from raid_reminder.raid_helper_api import RaidHelperApiClient, RaidHelperApiError


class FakeResponse:
    status_code = 200
    headers = {}

    def __init__(self, value):
        self.value = value

    def raise_for_status(self):
        return None

    def json(self):
        return self.value


class FakeSession:
    def __init__(self, response):
        self.headers = {}
        self.response = response

    def get(self, url, timeout):
        return self.response


def test_list_server_events_reads_posted_events():
    client = RaidHelperApiClient("secret", session=FakeSession(FakeResponse({"postedEvents": [{"id": "1"}]})))
    assert client.list_server_events("guild") == [{"id": "1"}]


def test_malformed_event_list_is_rejected():
    client = RaidHelperApiClient("secret", session=FakeSession(FakeResponse({"events": []})))
    try:
        client.list_server_events("guild")
    except RaidHelperApiError as exc:
        assert "postedEvents" in str(exc)
    else:
        raise AssertionError("expected RaidHelperApiError")


def test_timeout_is_wrapped():
    class TimeoutSession(FakeSession):
        def get(self, url, timeout):
            raise requests.Timeout()

    client = RaidHelperApiClient("secret", session=TimeoutSession(FakeResponse({})))
    try:
        client.get_event("event")
    except RaidHelperApiError as exc:
        assert "timed out" in str(exc)
    else:
        raise AssertionError("expected RaidHelperApiError")

