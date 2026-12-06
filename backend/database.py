"""SQLite helpers for the RFID Parcel Tracking System.

Keep all database code in this one file so it stays easy to read/modify.
"""
import os
import sqlite3

# backend/tracking.db (created automatically on first run)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "tracking.db")

# How long (seconds) to ignore a repeat scan of the same parcel.
# Override with the DUPLICATE_WINDOW_SECONDS environment variable.
DUPLICATE_WINDOW_SECONDS = int(os.environ.get("DUPLICATE_WINDOW_SECONDS", "10"))


def normalize_uid(uid):
    """Normalize an RFID UID to plain uppercase hex, no separators.

    Accepts '04:a3:b2:c1', '04 A3 B2 C1', '04-A3-B2-C1' or '04A3B2C1'
    and returns '04A3B2C1'. Returns '' for empty/None input.
    """
    if uid is None:
        return ""
    return "".join(ch for ch in str(uid).upper() if ch.isalnum())


def format_uid(uid):
    """Display a normalized UID with colons: '04A3B2C1' -> '04:A3:B2:C1'."""
    clean = normalize_uid(uid)
    return ":".join(clean[i:i + 2] for i in range(0, len(clean), 2))


def get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create tables if they do not exist yet."""
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS parcels (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                parcel_code      TEXT    NOT NULL UNIQUE,
                recipient_name   TEXT    NOT NULL,
                recipient_phone  TEXT    NOT NULL DEFAULT '',
                destination      TEXT    NOT NULL DEFAULT '',
                description      TEXT    NOT NULL DEFAULT '',
                rfid_uid         TEXT    NOT NULL UNIQUE,
                status           TEXT    NOT NULL DEFAULT 'Registered',
                current_checkpoint TEXT  NOT NULL DEFAULT '',
                created_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
                last_seen_at     TEXT
            );

            CREATE TABLE IF NOT EXISTS scan_events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                parcel_id   INTEGER REFERENCES parcels(id) ON DELETE SET NULL,
                rfid_uid    TEXT    NOT NULL,
                checkpoint  TEXT    NOT NULL DEFAULT 'Checkpoint-1',
                device_id   TEXT    NOT NULL DEFAULT '',
                status      TEXT    NOT NULL DEFAULT 'registered',
                scanned_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE INDEX IF NOT EXISTS idx_scans_parcel
                ON scan_events(parcel_id, scanned_at DESC);
            CREATE INDEX IF NOT EXISTS idx_scans_uid
                ON scan_events(rfid_uid, scanned_at DESC);
            """
        )
        conn.commit()
    finally:
        conn.close()


def parcel_to_dict(row):
    """Convert a parcels row (sqlite3.Row) to a plain dict for JSON/templates."""
    if row is None:
        return None
    data = dict(row)
    data["rfid_uid_display"] = format_uid(data["rfid_uid"])
    return data


def scan_to_dict(row):
    if row is None:
        return None
    data = dict(row)
    data["rfid_uid_display"] = format_uid(data["rfid_uid"])
    return data
