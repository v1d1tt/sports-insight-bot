"""Shared test setup: no test may reach the real injection screen (the network)."""

from collections.abc import Iterator

import pytest

from app.daily_cap import DailyCounter
from app.main import app, get_daily_counter, get_injection_screen
from tests.fake_screen import FakeScreen


@pytest.fixture(autouse=True)
def screen() -> Iterator[FakeScreen]:
    """A screen that lets everything through. Tests change its verdict."""
    fake = FakeScreen()
    app.dependency_overrides[get_injection_screen] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_injection_screen, None)


@pytest.fixture(autouse=True)
def daily_counter() -> Iterator[DailyCounter]:
    """A fresh daily counter for each test, so no test uses up another's cap."""
    fresh = DailyCounter()
    app.dependency_overrides[get_daily_counter] = lambda: fresh
    yield fresh
    app.dependency_overrides.pop(get_daily_counter, None)
