import logging
from collections.abc import AsyncIterable, AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import httpx2
from fastapi import Depends, FastAPI, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field

from app.analyst import BoardState, ChatMessage, SportFocus, stream_reply
from app.config import SettingsDep
from app.daily_cap import DAILY_LIMIT_REACHED, DailyCounter
from app.events import AnalystEvent, BlockedEvent
from app.injection_screen import InjectionScreen, OpenRouterScreen
from app.input_guard import guard_request
from app.model_provider import ModelProvider
from app.openrouter import OpenRouterProvider

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # One HTTP client for the app's whole life. A warm Vercel instance then
    # reuses its open connection to OpenRouter (no new TLS handshake per chat).
    timeout = httpx2.Timeout(30.0, connect=5.0)
    async with httpx2.AsyncClient(timeout=timeout) as client:
        app.state.http_client = client
        yield


app = FastAPI(title="Sports Insight Bot API", lifespan=lifespan)


class Health(BaseModel):
    status: Literal["ok"]


@app.get("/api/health")
def health() -> Health:
    # Only the status: the model name and other settings stay private.
    return Health(status="ok")


class ChatRequest(BaseModel):
    """The recent Messages of one Chat, oldest first, ending with the Visitor's."""

    # Unknown fields are refused (422), not ignored.
    model_config = ConfigDict(extra="forbid")

    # The page sends at most MAX_HISTORY (20) Messages; 40 leaves room and stops abuse.
    messages: Annotated[list[ChatMessage], Field(min_length=1, max_length=40)]
    sport_focus: SportFocus = Field(default_factory=SportFocus)
    # Sent with "Ask the Analyst about this field": the Board as it now stands.
    board: BoardState | None = None


# Vercel refuses request bodies over 4.5 MB with HTTP 413 before our code runs.
# The same limit here makes local runs answer the same way. The page turns a 413
# into a clear message (chat-stream.ts), because on Vercel no code of ours can.
MAX_CHAT_BODY_BYTES = 4_500_000


def get_model_provider(request: Request, settings: SettingsDep) -> ModelProvider:
    return OpenRouterProvider(
        client=request.app.state.http_client,
        api_key=settings.openrouter_api_key,
        model=settings.openrouter_model,
    )


ModelProviderDep = Annotated[ModelProvider, Depends(get_model_provider)]

# One counter for the life of this process (per warm instance on Vercel).
daily_counter = DailyCounter()


def get_daily_counter() -> DailyCounter:
    return daily_counter


DailyCounterDep = Annotated[DailyCounter, Depends(get_daily_counter)]


def get_injection_screen(request: Request, settings: SettingsDep) -> InjectionScreen:
    return OpenRouterScreen(
        client=request.app.state.http_client,
        api_key=settings.openrouter_api_key,
        reader_model=settings.openrouter_model,
    )


InjectionScreenDep = Annotated[InjectionScreen, Depends(get_injection_screen)]


@app.post(
    "/api/chat",
    response_class=EventSourceResponse,
    max_body_size=MAX_CHAT_BODY_BYTES,
)
async def chat(
    chat_request: ChatRequest,
    provider: ModelProviderDep,
    screen: InjectionScreenDep,
    settings: SettingsDep,
    counter: DailyCounterDep,
) -> AsyncIterable[ServerSentEvent]:
    # First, before any model call: the daily cap on the whole bill.
    if not counter.take(settings.daily_chat_limit):
        logger.warning("Daily chat limit reached (%d)", settings.daily_chat_limit)
        yield _sse(DAILY_LIMIT_REACHED)
        return
    refused = await guard_request(chat_request.messages, screen)
    if refused:
        yield _sse(refused)
        return
    events = stream_reply(
        chat_request.messages, provider, chat_request.sport_focus, chat_request.board
    )
    async for event in events:
        yield _sse(event)


def _sse(event: AnalystEvent | BlockedEvent) -> ServerSentEvent:
    """One server-sent event: the event's type is its name, the rest its data."""
    return ServerSentEvent(event=event.type, data=event.model_dump(exclude={"type"}))
