"""Parse user-supplied time strings (MSK) into UTC datetimes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

MSK = timezone(timedelta(hours=3))


def parse_time(s: str, tz_offset_hours: int = 3) -> datetime:
    """Parse ``YYYY-MM-DD[ HH:MM[:SS]]`` as MSK (+03) and return aware UTC.

    Accepts a space or ``T`` as the date/time separator. A date with no time
    is taken as 00:00. A string carrying an explicit offset keeps it.
    """
    s = (s or "").strip()
    if not s:
        raise ValueError("time is empty; use YYYY-MM-DD[ HH:MM[:SS]]")
    try:
        dt = datetime.fromisoformat(s.replace(" ", "T"))
    except ValueError as exc:
        raise ValueError(
            f"cannot parse time {s!r}; use YYYY-MM-DD[ HH:MM[:SS]]"
        ) from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=tz_offset_hours)))
    return dt.astimezone(timezone.utc)
