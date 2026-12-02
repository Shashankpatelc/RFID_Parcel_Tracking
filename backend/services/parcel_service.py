"""Parcel persistence, validation and status rules."""
from __future__ import annotations

import math
import re
import secrets

from backend.database import execute, query_all, query_one
from backend.rfid_handler import format_uid, is_valid_uid, normalize_uid
from backend.utils import to_db_timestamp, utc_now

STATUSES = ("registered", "in_transit", "out_for_delivery", "delivered", "exception")

STATUS_LABELS = {
    "registered": "Registered",
    "in_transit": "In Transit",
    "out_for_delivery": "Out for Delivery",
    "delivered": "Delivered",
    "exception": "Exception",
}

# Higher rank = further along the journey. "exception" sits below everything so
# that a fresh checkpoint scan automatically recovers the parcel.
STATUS_RANK = {
    "exception": -1,
    "registered": 0,
    "in_transit": 1,
    "out_for_delivery": 2,
    "delivered": 3,
}

_TRACKING_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no ambiguous glyphs
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\s\-()]{5,19}$")

_PARCEL_SELECT = """
    SELECT p.*,
           l.name AS origin_location_name,
           l.code AS origin_location_code,
           (SELECT COUNT(*) FROM scans s WHERE s.parcel_id = p.id) AS scan_count,
           (SELECT MAX(scanned_at) FROM scans s WHERE s.parcel_id = p.id) AS last_scan_at
    FROM parcels p
    LEFT JOIN locations l ON l.id = p.origin_location_id
"""


class ParcelError(ValueError):
    """Raised when parcel data is invalid; ``errors`` maps field -> message."""

    def __init__(self, message: str, errors: dict | None = None):
        super().__init__(message)
        self.errors = errors


class DuplicateParcelError(ParcelError):
    """Raised when a tag UID is already assigned to another parcel."""


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------

def tracking_number_exists(conn, tracking_number: str) -> bool:
    return query_one(conn, "SELECT 1 FROM parcels WHERE tracking_number = ?",
                     (tracking_number,)) is not None


def generate_tracking_number(conn) -> str:
    """Generate a unique, human-friendly tracking number like ``RPT-20261202-7F3K``."""
    stamp = utc_now().strftime("%Y%m%d")
    for _ in range(25):
        suffix = "".join(secrets.choice(_TRACKING_ALPHABET) for _ in range(4))
        candidate = f"RPT-{stamp}-{suffix}"
        if not tracking_number_exists(conn, candidate):
            return candidate
    raise ParcelError("Could not generate a unique tracking number, please retry.")


def get_location_by_code(conn, code):
    if not code:
        return None
    row = query_one(conn, "SELECT * FROM locations WHERE code = ?",
                    (str(code).strip().upper(),))
    return dict(row) if row else None


def list_locations(conn):
    return [dict(row) for row in query_all(conn, "SELECT * FROM locations ORDER BY id")]


def get_parcel(conn, tracking_number):
    row = query_one(conn, _PARCEL_SELECT + " WHERE p.tracking_number = ?", (tracking_number,))
    return dict(row) if row else None


def get_parcel_by_tag(conn, tag_uid):
    uid = normalize_uid(tag_uid)
    if not uid:
        return None
    row = query_one(conn, _PARCEL_SELECT + " WHERE p.tag_uid = ?", (uid,))
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_parcel(conn, data: dict, *, partial: bool = False):
    """Validate parcel input.

    Returns ``(cleaned_fields, field_errors)``. With ``partial=True`` only the
    keys present in ``data`` are validated (used by PATCH / updates).
    """
    errors: dict = {}
    cleaned: dict = {}

    def present(key: str) -> bool:
        return not partial or key in data

    if not partial:
        uid = normalize_uid(data.get("tag_uid"))
        if not uid:
            errors["tag_uid"] = "Tag UID is required."
        elif not is_valid_uid(uid):
            errors["tag_uid"] = "Tag UID must be 2–10 bytes of hex, e.g. 04:A3:B2:C1."
        else:
            cleaned["tag_uid"] = uid

    if present("recipient_name"):
        name = str(data.get("recipient_name") or "").strip()
        if not 2 <= len(name) <= 120:
            errors["recipient_name"] = "Recipient name must be 2–120 characters."
        else:
            cleaned["recipient_name"] = name

    if present("recipient_phone"):
        phone = str(data.get("recipient_phone") or "").strip()
        if phone and not _PHONE_RE.match(phone):
            errors["recipient_phone"] = "Enter a valid phone number, e.g. +91 98450 12345."
        else:
            cleaned["recipient_phone"] = phone or None

    if present("destination"):
        destination = str(data.get("destination") or "").strip()
        if not 2 <= len(destination) <= 200:
            errors["destination"] = "Destination must be 2–200 characters."
        else:
            cleaned["destination"] = destination

    if present("notes"):
        notes = str(data.get("notes") or "").strip()
        if len(notes) > 500:
            errors["notes"] = "Notes must be 500 characters or fewer."
        else:
            cleaned["notes"] = notes or None

    if present("origin_location_code") or present("origin_location"):
        raw = data.get("origin_location_code") or data.get("origin_location")
        if raw:
            location = get_location_by_code(conn, raw)
            if location is None:
                errors["origin_location_code"] = f"Unknown checkpoint code '{raw}'."
            else:
                cleaned["origin_location_id"] = location["id"]
        else:
            cleaned["origin_location_id"] = None

    if partial and present("status"):
        status = str(data.get("status") or "").strip().lower()
        if status not in STATUSES:
            errors["status"] = f"Status must be one of: {', '.join(STATUSES)}."
        else:
            cleaned["status"] = status

    return cleaned, errors


# ---------------------------------------------------------------------------
# Mutations
# ---------------------------------------------------------------------------

def create_parcel(conn, data: dict) -> dict:
    """Register a new parcel for an RFID tag. Starts in ``registered`` status."""
    cleaned, errors = validate_parcel(conn, data)
    if not errors:
        existing = query_one(conn, "SELECT tracking_number FROM parcels WHERE tag_uid = ?",
                             (cleaned["tag_uid"],))
        if existing:
            raise DuplicateParcelError(
                f"Tag {format_uid(cleaned['tag_uid'])} is already assigned to parcel "
                f"{existing['tracking_number']}.",
                {"tag_uid": "This tag is already assigned to another parcel."},
            )
    if errors:
        raise ParcelError("Please fix the highlighted fields.", errors)

    origin_id = cleaned.pop("origin_location_id", None)
    if origin_id is None:
        row = query_one(conn, "SELECT id FROM locations WHERE stage = 'origin' ORDER BY id LIMIT 1")
        origin_id = row["id"] if row else None

    tracking_number = generate_tracking_number(conn)
    now = to_db_timestamp()
    execute(
        conn,
        """INSERT INTO parcels (tracking_number, tag_uid, recipient_name, recipient_phone,
                                 destination, status, origin_location_id, notes,
                                 created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, 'registered', ?, ?, ?, ?)""",
        (
            tracking_number,
            cleaned["tag_uid"],
            cleaned["recipient_name"],
            cleaned.get("recipient_phone"),
            cleaned["destination"],
            origin_id,
            cleaned.get("notes"),
            now,
            now,
        ),
    )
    return get_parcel(conn, tracking_number)


def update_parcel(conn, tracking_number: str, changes: dict):
    """Update editable fields of a parcel. Returns ``None`` when it doesn't exist.

    Identity fields (tracking number, tag UID) are immutable.
    """
    parcel = get_parcel(conn, tracking_number)
    if parcel is None:
        return None

    cleaned, errors = validate_parcel(conn, changes, partial=True)
    if errors:
        raise ParcelError("Please fix the highlighted fields.", errors)
    if not cleaned:
        return parcel

    assignments = ", ".join(f"{key} = ?" for key in cleaned)
    params = list(cleaned.values()) + [to_db_timestamp(), tracking_number]
    execute(conn, f"UPDATE parcels SET {assignments}, updated_at = ? WHERE tracking_number = ?", params)
    return get_parcel(conn, tracking_number)


def delete_parcel(conn, tracking_number: str) -> bool:
    cursor = execute(conn, "DELETE FROM parcels WHERE tracking_number = ?", (tracking_number,))
    return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------

def list_parcels(conn, status=None, search=None, page=1, per_page=20) -> dict:
    """Paginated, filterable parcel list.

    ``search`` matches tracking number, tag UID, recipient and destination.
    """
    where, params = [], []
    if status in STATUSES:
        where.append("p.status = ?")
        params.append(status)
    if search:
        term = f"%{search.strip()}%"
        where.append(
            "(p.tracking_number LIKE ? OR p.recipient_name LIKE ? OR p.destination LIKE ?"
        )
        params.extend([term, term, term])
        # Only treat the query as a UID when it plausibly is one, so free text
        # like "rahul" doesn't collapse to a single hex character and match everything.
        if is_valid_uid(search):
            where[-1] += " OR p.tag_uid LIKE ?"
            params.append(f"%{normalize_uid(search)}%")
        where[-1] += ")"
    clause = f" WHERE {' AND '.join(where)}" if where else ""

    total = query_one(conn, "SELECT COUNT(*) AS n FROM parcels p" + clause, params)["n"]
    per_page = max(1, min(int(per_page or 20), 100))
    pages = max(1, math.ceil(total / per_page)) if total else 1
    page = max(1, min(int(page or 1), pages))

    rows = query_all(
        conn,
        _PARCEL_SELECT + clause + " ORDER BY p.created_at DESC, p.id DESC LIMIT ? OFFSET ?",
        params + [per_page, (page - 1) * per_page],
    )
    return {
        "items": [dict(row) for row in rows],
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": pages,
    }


def parcel_scans(conn, parcel_id: int) -> list:
    """Chronological scan history for a parcel (with checkpoint details)."""
    rows = query_all(
        conn,
        """SELECT s.*, l.name AS location_name, l.code AS location_code, l.stage AS stage
           FROM scans s
           LEFT JOIN locations l ON l.id = s.location_id
           WHERE s.parcel_id = ?
           ORDER BY s.scanned_at ASC, s.id ASC""",
        (parcel_id,),
    )
    return [dict(row) for row in rows]
