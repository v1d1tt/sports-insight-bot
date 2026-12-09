"""A daily cap on chat requests: a safety net for the model bill.

The Vercel firewall limits each IP address, but nothing else limits all
Visitors together. This cap does: after DAILY_CHAT_LIMIT requests on one UTC
day, every chat request gets a clear error event until the next day.

The count lives in memory. On Vercel (serverless) each warm instance has its
own count, and a new instance starts from zero. So the cap is per warm
instance: a best-effort brake, not a global guarantee. A global guarantee needs
shared storage (for example a database), which this project does not have.
"""

from datetime import UTC, date, datetime

from app.events import ErrorEvent

DAILY_LIMIT_REACHED = ErrorEvent(
    code="daily_limit_reached",
    message=(
        "The Analyst has answered as many questions as it can for today. "
        "Please come back tomorrow."
    ),
    retryable=False,
)


class DailyCounter:
    """Counts requests for the current UTC day and refuses those over the limit."""

    def __init__(self) -> None:
        self._day: date | None = None
        self._count = 0

    def take(self, limit: int, now: datetime | None = None) -> bool:
        """Count one request. False when today's limit is already used up."""
        today = (now or datetime.now(UTC)).date()
        if today != self._day:  # a new day starts from zero
            self._day, self._count = today, 0
        if self._count >= limit:
            return False
        self._count += 1
        return True
