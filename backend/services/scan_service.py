"""Scan ingestion, status transitions and dashboard analytics."""
from __future__ import annotations

from datetime import timedelta

from backend.database import execute, query_all, query_one
from backend.rfid_handler import is_valid_uid, normalize_uid
from backend.services.parcel_service import (
    STATUSES,
    STATUS_RANK,
    get_location_by_code,
    get_parcel_by_tag,
)
from backend.utils import to_db_timestamp, utc_now

# Which parcel status a checkpoint scan at each location stage produces.
STAGE_STATUS = {
    "origin": "registered",
    "transit": "in_transit",
    "out_for_delivery": "out_for_delivery",
    "delivered": "delivered",
}

_SCAN_SELECT = """
    SELECT s.*,
           p.tracking_number, p.recipient_name, p.destination, p.status,
           l.name AS location_name, l.code AS location_code, l.stage AS stage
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


def next_status(current_status: str, stage) -> str:
    """A scan can only move a parcel forward (or recover it from ``exception``)."""
    candidate = STAGE_STATUS.get(stage or "")
    if candidate is None:
        return current_status
    if STATUS_RANK[candidate] > STATUS_RANK.get(current_status, -1):
        return candidate
    return current_status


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
    """Persist one tag read and advance the parcel's status if appropriate.

    Returns ``{"scan", "parcel", "status_changed", "previous_status", "new_status"}``.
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

    previous = parcel["status"]
    new_status = next_status(previous, location["stage"] if location else None)
    if new_status != previous:
        execute(conn, "UPDATE parcels SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, stamp, parcel["id"]))

    updated_parcel = {
        **parcel,
        "status": new_status,
        "updated_at": stamp if new_status != previous else parcel["updated_at"],
        "scan_count": parcel.get("scan_count", 0) + 1,
        "last_scan_at": stamp,
    }
    return {
        "scan": get_scan(conn, cursor.lastrowid),
        "parcel": updated_parcel,
        "status_changed": new_status != previous,
        "previous_status": previous,
        "new_status": new_status,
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
    """Scan counts per UTC day for the last ``days`` days (zero-filled)."""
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


def dashboard_stats(conn, days: int = 7, stale_hours: int = 48) -> dict:
    """Everything the dashboard needs, in one round of queries."""
    total = query_one(conn, "SELECT COUNT(*) AS n FROM parcels")["n"]

    by_status = {status: 0 for status in STATUSES}
    for row in query_all(conn, "SELECT status, COUNT(*) AS n FROM parcels GROUP BY status"):
        by_status[row["status"]] = row["n"]

    scans_total = query_one(conn, "SELECT COUNT(*) AS n FROM scans")["n"]
    scans_today = query_one(
        conn, "SELECT COUNT(*) AS n FROM scans WHERE date(scanned_at) = date('now')"
    )["n"]

    stale = query_one(
        conn,
        """SELECT COUNT(*) AS n FROM parcels p
           WHERE p.status IN ('in_transit', 'out_for_delivery')
             AND COALESCE((SELECT MAX(scanned_at) FROM scans s WHERE s.parcel_id = p.id),
                          p.created_at) < datetime('now', ?)""",
        (f"-{int(stale_hours)} hours",),
    )["n"]

    avg_row = query_one(
        conn,
        """SELECT AVG((julianday(last_scan) - julianday(first_scan)) * 24.0) AS hours
           FROM (SELECT parcel_id, MIN(scanned_at) AS first_scan, MAX(scanned_at) AS last_scan
                 FROM scans GROUP BY parcel_id) t
           JOIN parcels p ON p.id = t.parcel_id
           WHERE p.status = 'delivered'""",
    )
    avg_hours = round(avg_row["hours"], 1) if avg_row and avg_row["hours"] is not None else None

    delivered = by_status.get("delivered", 0)
    return {
        "generated_at": utc_now().replace(microsecond=0).isoformat(),
        "total_parcels": total,
        "active_parcels": by_status.get("in_transit", 0) + by_status.get("out_for_delivery", 0),
        "by_status": by_status,
        "scans_today": scans_today,
        "scans_total": scans_total,
        "stale_parcels": stale,
        "stale_after_hours": int(stale_hours),
        "delivery_rate": round(delivered / total * 100, 1) if total else 0.0,
        "avg_delivery_hours": avg_hours,
        "activity": activity_series(conn, days),
        "recent_scans": recent_scans(conn, 8),
    }
