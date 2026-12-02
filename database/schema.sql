-- ---------------------------------------------------------------------------
-- RFID Parcel Tracking — SQLite schema
--
-- Conventions:
--   * all timestamps are UTC strings in the form 'YYYY-MM-DD HH:MM:SS'
--   * a location's `stage` decides which parcel status a scan there produces
-- ---------------------------------------------------------------------------

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS locations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    stage       TEXT NOT NULL DEFAULT 'transit'
                CHECK (stage IN ('origin', 'transit', 'out_for_delivery', 'delivered')),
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
    status             TEXT NOT NULL DEFAULT 'registered'
                       CHECK (status IN ('registered', 'in_transit',
                                         'out_for_delivery', 'delivered', 'exception')),
    origin_location_id INTEGER REFERENCES locations (id),
    notes              TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at         TEXT NOT NULL DEFAULT (datetime('now'))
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
CREATE INDEX IF NOT EXISTS idx_parcels_status   ON parcels (status);

-- Default checkpoint network, seeded on first run (safe to extend).
INSERT OR IGNORE INTO locations (code, name, stage, description) VALUES
    ('ORG-01',  'Origin Warehouse — Mysuru',        'origin',           'Parcels are tagged and dispatched from here'),
    ('MYS-HUB', 'Mysuru Distribution Hub',          'transit',          'City-level sorting hub'),
    ('BLR-SC',  'Bengaluru Sorting Center',         'transit',          'Regional sorting center'),
    ('HYD-HUB', 'Hyderabad Regional Hub',           'transit',          'Regional hub for northbound freight'),
    ('OFD-01',  'Out for Delivery — Local Depot',   'out_for_delivery', 'Last-mile delivery depot'),
    ('DLV-01',  'Delivery Confirmation Point',      'delivered',        'Final scan confirming delivery');
