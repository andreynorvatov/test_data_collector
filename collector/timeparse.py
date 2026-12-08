"""Parse user-supplied time strings (MSK) into UTC datetimes."""

from __future__ import annotations

import re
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


_LAST_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*([smhd]?)\s*$", re.IGNORECASE)
_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_last(spec: str) -> timedelta:
    """Parse a look-back duration like ``10`` (minutes), ``30s``, ``2h``, ``1d``.

    A bare number means minutes (matching "за 10 минут").
    """
    m = _LAST_RE.match(spec or "")
    if not m:
        raise ValueError(
            f"cannot parse duration {spec!r}; use e.g. 10, 10m, 5m, 30s, 2h"
        )
    value = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "m").lower()
    return timedelta(seconds=value * _UNIT_SECONDS[unit])


def last_window(spec: str, now_utc: datetime | None = None) -> tuple[datetime, datetime]:
    """Return ``(start_utc, end_utc)`` for the last ``spec`` ending now."""
    end = now_utc or datetime.now(timezone.utc)
    return end - parse_last(spec), end
