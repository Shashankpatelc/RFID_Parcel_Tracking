"""Checkpoint arrivals: scan ingestion and dashboard analytics.

Every tag read is one arrival: "parcel X reached checkpoint Y at time T,
read by device D". There are no parcel statuses — the scan history is the
single source of truth for where a product has been.
"""
from __future__ import annotations

from datetime import timedelta

from backend.database import execute, query_all, query_one
from backend.rfid_handler import is_valid_uid, normalize_uid
from backend.services.parcel_service import (
    get_location_by_code,
    get_parcel,
    get_parcel_by_tag,
)
from backend.utils import to_db_timestamp, utc_now

_SCAN_SELECT = """
    SELECT s.*,
           p.tracking_number, p.recipient_name, p.destination,
           l.name AS location_name, l.code AS location_code
    FROM scans s
    JOIN parcels p ON p.id = s.parcel_id
    LEFT JOIN locations l ON l.id = s.location_id
"""


class ScanError(ValueError):
    """Raised for invalid scan payloads; carries an HTTP status and error code."""

    def __init__(self, message: str, status_code: int = 400, error_code: str = "invalid_scan"):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class UnknownTagError(ScanError):
    """No parcel is registered for the scanned tag."""

    def __init__(self, tag_uid: str):
        super().__init__(f"No parcel is registered to tag {tag_uid}.",
                         status_code=404, error_code="unknown_tag")
        self.tag_uid = tag_uid


class UnknownLocationError(ScanError):
    """The scanner reported a checkpoint code the backend does not know."""

    def __init__(self, code: str):
        super().__init__(f"Unknown checkpoint code '{code}'.",
                         status_code=422, error_code="unknown_location")
        self.location_code = code


def _coerce_rssi(value):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------

def record_scan(conn, *, tag_uid, device_id=None, location_code=None,
                rssi=None, scanned_at=None) -> dict:
    """Register that a product reached a checkpoint.

    Returns ``{"scan": <arrival row>, "parcel": <refreshed parcel>}``.
    """
    uid = normalize_uid(tag_uid)
    if not is_valid_uid(uid):
        raise ScanError(f"Invalid tag UID '{tag_uid}'.", 400, "invalid_tag_uid")

    parcel = get_parcel_by_tag(conn, uid)
    if parcel is None:
        raise UnknownTagError(uid)

    location = None
    if location_code:
        location = get_location_by_code(conn, location_code)
        if location is None:
            raise UnknownLocationError(str(location_code).strip().upper())

    try:
        stamp = to_db_timestamp(scanned_at)
    except ValueError as exc:
        raise ScanError(str(exc), 400, "invalid_timestamp") from exc

    device = str(device_id or "unknown-device").strip()[:64] or "unknown-device"
    cursor = execute(
        conn,
        """INSERT INTO scans (parcel_id, location_id, device_id, tag_uid, rssi, scanned_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (parcel["id"], location["id"] if location else None, device, uid,
         _coerce_rssi(rssi), stamp),
    )

    return {
        "scan": get_scan(conn, cursor.lastrowid),
        "parcel": get_parcel(conn, parcel["tracking_number"]),
    }


def get_scan(conn, scan_id: int):
    row = query_one(conn, _SCAN_SELECT + " WHERE s.id = ?", (scan_id,))
    return dict(row) if row else None


def recent_scans(conn, limit: int = 10) -> list:
    limit = max(1, min(int(limit or 10), 100))
    rows = query_all(conn, _SCAN_SELECT + " ORDER BY s.scanned_at DESC, s.id DESC LIMIT ?", (limit,))
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

def activity_series(conn, days: int = 7) -> list:
    """Arrival counts per UTC day for the last ``days`` days (zero-filled)."""
    days = max(1, min(int(days or 7), 90))
    start = utc_now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    rows = query_all(
        conn,
        "SELECT date(scanned_at) AS day, COUNT(*) AS count FROM scans "
        "WHERE scanned_at >= ? GROUP BY day",
        (start.strftime("%Y-%m-%d %H:%M:%S"),),
    )
    counts = {row["day"]: row["count"] for row in rows}

    series = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        key = day.strftime("%Y-%m-%d")
        series.append({"date": key, "label": day.strftime("%a"), "count": counts.get(key, 0)})

    peak = max((item["count"] for item in series), default=0)
    for item in series:
        item["pct"] = round(item["count"] / peak * 100, 1) if peak else 0.0
    return series


def arrivals_by_checkpoint(conn) -> list:
    """Arrival count per checkpoint (including checkpoints with none yet)."""
    rows = query_all(
        conn,
        """SELECT l.code AS code, l.name AS name, COUNT(s.id) AS count
           FROM locations l
           LEFT JOIN scans s ON s.location_id = l.id
           GROUP BY l.id, l.code, l.name
           ORDER BY count DESC, l.id ASC""",
    )
    peak = max((row["count"] for row in rows), default=0)
    return [
        {
            "code": row["code"],
            "name": row["name"],
            "count": row["count"],
            "pct": round(row["count"] / peak * 100, 1) if peak else 0.0,
        }
        for row in rows
    ]


def dashboard_stats(conn, days: int = 7) -> dict:
    """Everything the dashboard needs, in one round of queries."""
    total = query_one(conn, "SELECT COUNT(*) AS n FROM parcels")["n"]
    checkpoints = query_one(conn, "SELECT COUNT(*) AS n FROM locations")["n"]
    scans_total = query_one(conn, "SELECT COUNT(*) AS n FROM scans")["n"]
    scans_today = query_one(
        conn, "SELECT COUNT(*) AS n FROM scans WHERE date(scanned_at) = date('now')"
    )["n"]
    awaiting = query_one(
        conn,
        """SELECT COUNT(*) AS n FROM parcels p
           WHERE NOT EXISTS (SELECT 1 FROM scans s WHERE s.parcel_id = p.id)""",
    )["n"]

    return {
        "generated_at": utc_now().replace(microsecond=0).isoformat(),
        "total_parcels": total,
        "checkpoints": checkpoints,
        "awaiting_first_scan": awaiting,
        "scans_today": scans_today,
        "scans_total": scans_total,
        "activity": activity_series(conn, days),
        "arrivals_by_checkpoint": arrivals_by_checkpoint(conn),
        "recent_scans": recent_scans(conn, 8),
    }
