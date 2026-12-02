# RFID Parcel Tracking

An end-to-end parcel tracking system built around passive RFID tags: **ESP32 + MFRC522
scanners** read tag UIDs at checkpoints and stream them to a **Flask + SQLite backend**,
which advances each parcel's status and powers a **live web dashboard**.

```
 ┌────────────────┐   Wi-Fi / HTTP POST    ┌──────────────────────┐        ┌──────────────┐
 │ ESP32 scanner  │ ─────────────────────▶ │  Flask backend       │ ◀───── │ Web browser  │
 │ + MFRC522      │   {"tag_uid": "..."}   │  REST API + pages    │  poll  │ dashboard    │
 └────────────────┘                        └──────────┬───────────┘        └──────────────┘
                                                      │ SQLite
                                                      ▼
                                             database/tracking.db
```

## Features

- **Parcel registry** — attach an RFID tag UID to a recipient/destination; tracking numbers are
  generated automatically (`RPT-YYYYMMDD-XXXX`).
- **Checkpoint scanning** — every tag read is stored with device, checkpoint, signal strength
  and timestamp; parcel status advances automatically
  (`registered → in_transit → out_for_delivery → delivered`) and never regresses.
- **Live dashboard** — KPI cards, status breakdown, 7-day scan activity chart and a recent-scans
  feed that auto-refreshes every 10 seconds; stale shipments are flagged.
- **Parcel timeline** — per-parcel scan history, journey progress and one-click scan simulation
  from the web console (handy without hardware).
- **Parcel removal** — delete a single parcel straight from the list or its detail page, or tick
  several rows and bulk-delete them in one action (scan history is removed with the parcel).
- **Scanner-friendly REST API** — JSON in/out, meaningful status codes, optional shared
  `X-API-Key` secret for devices.
- **ESP32 firmware** — ready-to-flash Arduino sketch with Wi-Fi reconnect, tag debouncing,
  retry with backoff and green/red LED feedback.
- **Tested** — pytest suite covering the database layer, the REST API and the web pages.

## Project structure

```
├── backend/
│   ├── app.py                  # Flask app factory, error pages, `flask seed-demo` CLI
│   ├── config.py               # configuration (env-var overridable)
│   ├── database.py             # SQLite connections, schema bootstrap, query helpers
│   ├── rfid_handler.py         # tag UID parsing / normalisation / formatting
│   ├── seed_demo.py            # realistic demo dataset
│   ├── routes/
│   │   ├── dashboard_routes.py # `/` and `/api/dashboard/stats`
│   │   ├── parcel_routes.py    # parcel pages + `/api/parcels` CRUD
│   │   └── scan_routes.py      # `/api/scans` (scanners), `/api/scans/simulate`, `/api/locations`
│   └── services/
│       ├── parcel_service.py   # parcel validation, persistence, queries
│       └── scan_service.py     # scan ingestion, status rules, analytics
├── database/
│   ├── schema.sql              # tables, indexes, default checkpoints
│   └── tracking.db             # SQLite database (created on first run, git-ignored)
├── esp32_firmware/
│   └── rfid_scanner/rfid_scanner.ino   # ESP32 + MFRC522 scanner firmware
├── frontend/
│   ├── static/css/style.css
│   ├── static/js/dashboard.js  # live polling + rendering
│   ├── static/js/parcels.js    # row selection + bulk delete
│   └── templates/…             # dashboard, parcels, register, details, error
├── docs/
│   ├── DASHBOARD_USER_GUIDE.md   # every dashboard/page option explained
│   ├── DASHBOARD_USER_GUIDE.docx # Word export of the guide
│   └── build_docx.py             # regenerates the .docx from the Markdown
└── tests/
    ├── test_database.py        # schema + service layer
    └── test_api.py             # REST API + server-rendered pages
```

## Quickstart

Requires **Python 3.10+**.

```bash
# 1. Install dependencies
python -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt

# 2. (Optional) load a week of realistic demo parcels and scans
flask --app backend.app seed-demo

# 3. Run the dev server
flask --app backend.app run --host 0.0.0.0 --port 5000
```

Open <http://localhost:5000> — the dashboard is live immediately. Use **Register parcel**
to attach a tag UID to a recipient, then record scans from the parcel page or from a real
ESP32 scanner.

## REST API

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/scans` | Ingest one tag read (used by scanners) |
| `GET` | `/api/scans?limit=20` | Most recent scans |
| `POST` | `/api/scans/simulate` | Record a scan by tracking number / tag UID |
| `GET` | `/api/locations` | Checkpoint list (`code`, `name`, `stage`) |
| `GET/POST` | `/api/parcels` | List (filters: `status`, `search`, `page`, `per_page`) / create |
| `GET/PATCH/DELETE` | `/api/parcels/<tracking_number>` | Read (with timeline) / update / delete |
| `GET` | `/api/dashboard/stats` | Aggregated dashboard metrics |

### Scanner payload

```bash
curl -X POST http://localhost:5000/api/scans \
  -H 'Content-Type: application/json' \
  -d '{"tag_uid":"04:A3:B2:C1","device_id":"ESP32-HUB-01","location_code":"MYS-HUB","rssi":-61}'
```

Responses: `201` on success (includes the scan, updated parcel and whether the status changed),
`404 unknown_tag` when the UID has no parcel, `422 unknown_location` for an unknown checkpoint,
`401` when `SCANNER_API_KEY` is configured and the `X-API-Key` header is missing/wrong.

### Register a parcel

```bash
curl -X POST http://localhost:5000/api/parcels \
  -H 'Content-Type: application/json' \
  -d '{"tag_uid":"04A3B2C1","recipient_name":"Ananya Rao",
       "recipient_phone":"+91 98450 11223","destination":"Bengaluru",
       "origin_location_code":"ORG-01"}'
```

## ESP32 scanner node

**Parts:** ESP32 dev board · MFRC522 (RC522) reader · 2 LEDs + 330 Ω resistors (optional).

**Wiring (VSPI):**

| MFRC522 | ESP32 |
| --- | --- |
| SDA/SS | GPIO 5 |
| SCK | GPIO 18 |
| MOSI | GPIO 23 |
| MISO | GPIO 19 |
| RST | GPIO 22 |
| 3.3V / GND | 3V3 / GND |

Green LED → GPIO 25, red LED → GPIO 26 (both optional).

**Setup:**

1. Install the **MFRC522** library (by GithubCommunity) via the Arduino Library Manager.
2. Open `esp32_firmware/rfid_scanner/rfid_scanner.ino` and edit the configuration block:
   Wi-Fi credentials, `BACKEND_URL`, `DEVICE_ID`, `LOCATION_CODE` (one of the checkpoint codes,
   e.g. `MYS-HUB`) and `API_KEY` if the backend requires one.
3. Flash to the board:

   ```bash
   arduino-cli compile --fqbn esp32:esp32:esp32 esp32_firmware/rfid_scanner
   arduino-cli upload  --fqbn esp32:esp32:esp32 -p /dev/ttyUSB0 esp32_firmware/rfid_scanner
   ```

Behaviour: each new tag is POSTed immediately (re-reads of the same tag are debounced for 4 s),
the green LED blinks on acceptance, the red LED on rejection; transient failures are retried
with backoff, while `404`/`422` responses stop retries immediately.

## Configuration

All settings are environment variables (see `backend/config.py`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `RFID_DATABASE` | `database/tracking.db` | SQLite file path |
| `SCANNER_API_KEY` | *(unset — open)* | Shared secret required from scanners |
| `STALE_AFTER_HOURS` | `48` | Age after which an in-transit parcel is flagged stale |
| `SECRET_KEY` | dev value | Flask session signing (set in production) |
| `PER_PAGE_DEFAULT` | `20` | Page size for parcel lists |

## Data model

- **locations** — checkpoints with a unique `code` and a `stage`
  (`origin`, `transit`, `out_for_delivery`, `delivered`) that maps scans to parcel statuses.
- **parcels** — tracking number, unique tag UID, recipient, destination, current `status`,
  origin checkpoint, timestamps.
- **scans** — one row per tag read: parcel, checkpoint, device id, UID, RSSI, UTC timestamp.

Add your own checkpoints with plain SQL (`INSERT INTO locations ...`) — scans at a location
with stage `transit` mark parcels in transit, `out_for_delivery` marks them out for delivery,
and `delivered` completes the journey.

## Documentation

The complete user guide — every dashboard option, page, filter, action, status rule and API
endpoint explained — lives in [`docs/DASHBOARD_USER_GUIDE.md`](docs/DASHBOARD_USER_GUIDE.md).
A Word version is available at `docs/DASHBOARD_USER_GUIDE.docx`; regenerate it after editing
the Markdown with `python docs/build_docx.py`.

## Testing

```bash
python -m pytest -q
```

The suite spins up an isolated app backed by a temporary SQLite file per test and covers the
schema, validation rules, status transitions, the full REST API and every server-rendered page.

## Production notes

- Run behind a WSGI server, e.g. `gunicorn "backend.app:create_app()"` (add `gunicorn` to
  `requirements.txt` if you go this route), behind HTTPS.
- Set `SECRET_KEY` and `SCANNER_API_KEY`, and point scanners at the HTTPS endpoint.
- SQLite comfortably handles a single-site deployment; the service layer is isolated in
  `backend/services/`, so swapping in PostgreSQL mainly means replacing the query layer.
