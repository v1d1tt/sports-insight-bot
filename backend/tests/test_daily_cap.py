"""The daily cap on chat requests (a safety net for the model bill)."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.daily_cap import DailyCounter
from app.main import app, get_model_provider
from tests.fake_provider import FakeProvider
from tests.test_chat_api import read_events, visitor

client = TestClient(app)


def at(day: int, hour: int = 12) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=UTC)


# --- The counter ---


def test_the_counter_allows_requests_up_to_the_limit_then_refuses():
    counter = DailyCounter()

    results = [counter.take(2, at(9)) for _ in range(4)]

    assert results == [True, True, False, False]


def test_the_counter_starts_again_on_the_next_utc_day():
    counter = DailyCounter()
    counter.take(1, at(9, hour=23))
    assert counter.take(1, at(9, hour=23)) is False

    assert counter.take(1, at(10, hour=0)) is True


# --- Through POST /api/chat ---


@pytest.fixture
def provider() -> Iterator[FakeProvider]:
    fake = FakeProvider(turns=[["OK."]] * 3)
    app.dependency_overrides[get_model_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_model_provider, None)


def chat() -> list[tuple[str, dict]]:
    return read_events(client.post("/api/chat", json={"messages": [visitor("Hi")]}))


def test_requests_over_the_daily_limit_get_a_clear_error_and_no_model_call(
    provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DAILY_CHAT_LIMIT", "2")

    assert chat()[-1] == ("done", {})
    assert chat()[-1] == ("done", {})
    third = chat()

    assert third == [
        (
            "error",
            {
                "code": "daily_limit_reached",
                "message": (
                    "The Analyst has answered as many questions as it can for "
                    "today. Please come back tomorrow."
                ),
                "retryable": False,
            },
        )
    ]
    assert len(provider.calls) == 2


def test_a_request_the_server_refuses_as_invalid_does_not_use_the_cap(
    provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DAILY_CHAT_LIMIT", "1")

    bad = client.post("/api/chat", json={"messages": []})

    assert bad.status_code == 422
    assert chat()[-1] == ("done", {})


def test_the_default_daily_limit_is_500(monkeypatch: pytest.MonkeyPatch):
    from app.config import Settings

    monkeypatch.delenv("DAILY_CHAT_LIMIT", raising=False)

    assert Settings().daily_chat_limit == 500
