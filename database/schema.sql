-- ---------------------------------------------------------------------------
-- RFID Parcel Tracking — SQLite schema
--
-- Core idea: an RFID tag is attached to a product (parcel). Every time a
-- scanner reads that tag at a checkpoint, one row is added to `scans` —
-- registering that the product reached that checkpoint at that time.
--
-- Conventions:
--   * all timestamps are UTC strings in the form 'YYYY-MM-DD HH:MM:SS'
-- ---------------------------------------------------------------------------

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS locations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    description TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS parcels (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    tracking_number    TEXT NOT NULL UNIQUE,
    tag_uid            TEXT NOT NULL UNIQUE,
    recipient_name     TEXT NOT NULL,
    recipient_phone    TEXT,
    destination        TEXT NOT NULL,
    origin_location_id INTEGER REFERENCES locations (id),
    notes              TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS scans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    parcel_id   INTEGER NOT NULL REFERENCES parcels (id) ON DELETE CASCADE,
    location_id INTEGER REFERENCES locations (id),
    device_id   TEXT NOT NULL,
    tag_uid     TEXT NOT NULL,
    rssi        INTEGER,
    scanned_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_scans_parcel     ON scans (parcel_id, scanned_at);
CREATE INDEX IF NOT EXISTS idx_scans_scanned_at ON scans (scanned_at);

-- Default checkpoint network, seeded on first run (safe to extend).
INSERT OR IGNORE INTO locations (code, name, description) VALUES
    ('ORG-01',  'Origin Warehouse — Mysuru', 'Products are tagged and dispatched from here'),
    ('MYS-HUB', 'Mysuru Distribution Hub',   'City-level sorting hub'),
    ('BLR-SC',  'Bengaluru Sorting Center',  'Regional sorting center'),
    ('HYD-HUB', 'Hyderabad Regional Hub',    'Regional hub for northbound freight'),
    ('OFD-01',  'Local Delivery Depot',      'Last-mile delivery depot'),
    ('DLV-01',  'Delivery Point',            'Final handover point');
