"""Calendar-date classification uses the server's configured IANA timezone."""
from datetime import date, datetime, timezone
from typing import Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_ZONE = "America/Fortaleza"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class LocalCalendar:
    def __init__(self, zone: str = DEFAULT_ZONE, clock: Callable[[], datetime] = utc_now):
        try:
            self.zone = ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
            raise ValueError("invalid or unavailable IANA timezone") from exc
        self.clock = clock

    def today(self) -> date:
        stamp = self.clock()
        if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
            raise ValueError("clock must supply an aware datetime")
        return stamp.astimezone(self.zone).date()
