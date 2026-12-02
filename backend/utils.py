"""Date/time helpers shared by services, routes and templates.

All timestamps are stored in SQLite as UTC strings in the format
``YYYY-MM-DD HH:MM:SS`` so SQL date functions and Python parsing agree.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

DB_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


def utc_now() -> datetime:
    """Current UTC time as an aware datetime."""
    return datetime.now(timezone.utc)


def to_db_timestamp(value=None) -> str:
    """Normalise a datetime or ISO-8601 string to the canonical DB format (UTC).

    Accepts ``None`` (now), :class:`datetime`, and strings such as
    ``2026-12-02T10:30:00+05:30`` or ``2026-12-02T05:00:00Z``.
    """
    if value is None:
        dt = utc_now()
    elif isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    else:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"Invalid timestamp: {value!r}") from exc
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime(DB_TIMESTAMP_FORMAT)


def hours_ago(hours: float) -> str:
    """DB timestamp for ``hours`` hours before now (handy for seeding)."""
    return to_db_timestamp(utc_now() - timedelta(hours=hours))


def parse_db_timestamp(value) -> datetime:
    """Parse a stored timestamp back into an aware UTC datetime."""
    return datetime.strptime(str(value), DB_TIMESTAMP_FORMAT).replace(tzinfo=timezone.utc)


def format_display(value) -> str:
    """Human readable rendering, e.g. ``02 Dec 2026, 14:05 UTC``."""
    if not value:
        return "—"
    try:
        return parse_db_timestamp(value).strftime("%d %b %Y, %H:%M UTC")
    except (TypeError, ValueError):
        return str(value)


def time_ago(value, now: datetime | None = None) -> str:
    """Relative rendering, e.g. ``3h ago`` / ``just now`` / ``never``."""
    if not value:
        return "never"
    try:
        dt = parse_db_timestamp(value)
    except (TypeError, ValueError):
        return "never"
    seconds = int(((now or utc_now()) - dt).total_seconds())
    if seconds < 0:
        seconds = 0
    if seconds < 60:
        return "just now"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m ago"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h ago"
    days, hours = divmod(hours, 24)
    if days < 30:
        return f"{days}d ago"
    months, days = divmod(days, 30)
    return f"{months}mo ago"
