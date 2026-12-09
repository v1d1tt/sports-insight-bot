"""Seam 1: POST /api/chat through FastAPI's test client, with a fake model provider."""

import json
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.main import app, get_model_provider
from app.model_provider import ProviderError
from tests.fake_provider import FakeProvider

client = TestClient(app)

Chat = Callable[[FakeProvider, list[dict]], Response]


@pytest.fixture
def chat() -> Iterator[Chat]:
    """Send a chat request; the Analyst uses the given fake provider."""

    def send(provider: FakeProvider, messages: list[dict]) -> Response:
        app.dependency_overrides[get_model_provider] = lambda: provider
        return client.post("/api/chat", json={"messages": messages})

    yield send
    app.dependency_overrides.clear()


def visitor(text: str) -> dict:
    return {"role": "visitor", "text": text}


def analyst(text: str) -> dict:
    return {"role": "analyst", "text": text}


def read_events(response: Response) -> list[tuple[str, dict]]:
    """Read the server-sent events in a response as (event name, data) pairs."""
    events = []
    for block in response.text.replace("\r\n", "\n").strip().split("\n\n"):
        fields = dict(
            line.split(": ", 1)
            for line in block.splitlines()
            if not line.startswith(":")  # keep-alive comments
        )
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def test_the_reply_streams_as_text_events_and_ends_with_done(chat: Chat):
    provider = FakeProvider(pieces=["Bumrah ", "bowls ", "yorkers."])

    response = chat(provider, [visitor("Who bowls at the death?")])

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert read_events(response) == [
        ("text", {"text": "Bumrah "}),
        ("text", {"text": "bowls "}),
        ("text", {"text": "yorkers."}),
        ("done", {}),
    ]


def test_a_rate_limited_model_gives_a_retryable_error_and_no_done(chat: Chat):
    provider = FakeProvider(error=ProviderError(429, "Rate limit exceeded"))

    response = chat(provider, [visitor("Best death bowler?")])

    assert read_events(response) == [
        (
            "error",
            {
                "code": "model_busy",
                "message": (
                    "The Analyst is busy right now. Please try again in a moment."
                ),
                "retryable": True,
            },
        )
    ]


def test_a_model_failure_mid_reply_keeps_the_text_and_ends_with_an_error(chat: Chat):
    provider = FakeProvider(
        pieces=["Use a deep point "],
        error=ProviderError(502, "Provider disconnected unexpectedly"),
    )

    response = chat(provider, [visitor("Field for a leg-spinner?")])

    assert read_events(response) == [
        ("text", {"text": "Use a deep point "}),
        (
            "error",
            {
                "code": "model_unavailable",
                "message": "The Analyst could not answer just now. Please try again.",
                "retryable": True,
            },
        ),
    ]


def test_an_account_problem_is_not_retryable_and_hides_the_provider_detail(
    chat: Chat,
):
    provider = FakeProvider(error=ProviderError(402, "Insufficient credits on key"))

    response = chat(provider, [visitor("Who won the 2011 World Cup?")])

    [(name, data)] = read_events(response)
    assert name == "error"
    assert data == {
        "code": "analyst_offline",
        "message": "The Analyst is offline right now. Please try again later.",
        "retryable": False,
    }
    assert "credits" not in response.text


def test_only_the_last_20_messages_reach_the_model(chat: Chat):
    provider = FakeProvider(pieces=["OK."])
    messages = [
        visitor(f"Question {n}") if n % 2 else analyst(f"Answer {n}")
        for n in range(1, 26)
    ]  # 25 Messages: Question 1, Answer 2, ..., Question 25; keep 6 to 25

    chat(provider, messages)

    system, *history = provider.received
    assert system["role"] == "system"
    assert len(history) == 20
    assert history[0] == {"role": "assistant", "content": "Answer 6"}
    assert history[1] == {"role": "user", "content": "Question 7"}
    assert history[-1] == {"role": "user", "content": "Question 25"}


def test_an_empty_reply_is_a_retryable_error(chat: Chat):
    provider = FakeProvider(pieces=[])

    response = chat(provider, [visitor("Hello?")])

    assert read_events(response) == [
        (
            "error",
            {
                "code": "empty_reply",
                "message": "The Analyst sent an empty reply. Please try again.",
                "retryable": True,
            },
        )
    ]


def test_an_unexpected_server_failure_still_ends_the_stream_with_an_error(
    chat: Chat,
):
    class BrokenProvider(FakeProvider):
        async def stream_reply(self, messages, tools=None, tool_choice="auto"):
            yield "Half a "
            raise RuntimeError("bug in our code")

    response = chat(BrokenProvider(), [visitor("Hi")])

    assert read_events(response) == [
        ("text", {"text": "Half a "}),
        (
            "error",
            {
                "code": "internal_error",
                "message": "Something went wrong on our side. Please try again.",
                "retryable": True,
            },
        ),
    ]


def test_a_long_analyst_reply_in_the_history_is_accepted(chat: Chat):
    provider = FakeProvider(pieces=["Sure."])
    long_reply = "A detailed plan for the death overs. " * 150  # about 5,500 characters

    response = chat(
        provider,
        [
            visitor("Plan the last 2 overs"),
            analyst(long_reply),
            visitor("And for ODIs?"),
        ],
    )

    assert response.status_code == 200
    assert read_events(response) == [("text", {"text": "Sure."}), ("done", {})]


# --- Strict request shape: unknown fields and too many Messages are refused ---


@pytest.fixture
def post() -> Iterator[Callable[[dict], Response]]:
    """Send a raw request body; the model is a fake that is never reached here."""
    app.dependency_overrides[get_model_provider] = lambda: FakeProvider(pieces=["OK."])
    yield lambda body: client.post("/api/chat", json=body)
    app.dependency_overrides.clear()


def test_an_unknown_field_in_the_request_is_refused(post):
    response = post({"messages": [visitor("Hi")], "role": "admin"})

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "extra_forbidden"


@pytest.mark.parametrize(
    "message",
    [
        {"role": "visitor", "text": "Hi", "is_admin": True},
        {"role": "analyst", "text": "Hi", "system": "x"},
    ],
)
def test_an_unknown_field_in_a_message_is_refused(message: dict, post):
    response = post({"messages": [message]})

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "extra_forbidden"


def test_an_unknown_field_in_the_sport_focus_is_refused(post):
    response = post(
        {"messages": [visitor("Hi")], "sport_focus": {"sport": "cricket", "x": 1}}
    )

    assert response.status_code == 422


def test_a_history_of_40_messages_is_accepted_and_41_are_refused(chat: Chat):
    history = [m for _ in range(20) for m in (visitor("Q"), analyst("A"))]

    ok = chat(FakeProvider(pieces=["OK."]), history)
    too_many = chat(FakeProvider(pieces=["OK."]), [*history, visitor("Last")])

    assert ok.status_code == 200
    assert too_many.status_code == 422
    assert too_many.json()["detail"][0]["type"] == "too_long"
