# RFID Parcel Tracking — Dashboard & User Guide

This guide explains every option available in the RFID Parcel Tracking web
application: what each element of the **dashboard** shows, what every button
and filter on the other pages does, how parcel statuses change, and how to use
the scanner API. It is written for operators, demonstrators and reviewers — no
code knowledge is required.

---

## 1. The system at a glance

1. An RFID tag (a small sticker/fob with a unique UID such as `04:A3:B2:C1`)
   is attached to a parcel when it is registered in the web app.
2. ESP32 scanner nodes with MFRC522 readers sit at checkpoints (origin
   warehouse, sorting hubs, delivery depot). When a tagged parcel passes a
   checkpoint, the scanner reads the UID and sends it to the backend.
3. The backend stores the scan, moves the parcel to the status that belongs to
   that checkpoint, and the **dashboard** updates within seconds.

### 1.1 Parcel statuses

| Status | Badge colour | Meaning | How a parcel gets here |
| --- | --- | --- | --- |
| Registered | grey | Tag attached, parcel created, no hub scan yet | Registering the parcel, or a scan at an origin-stage checkpoint |
| In Transit | amber | Moving between hubs | A scan at any transit checkpoint |
| Out for Delivery | violet | Handed to the last-mile depot | A scan at an out-for-delivery checkpoint |
| Delivered | green | Journey complete | A scan at the delivery-confirmation checkpoint |
| Exception | red | Manually flagged problem (damaged, wrong address…) | Editing the parcel (API) — the next checkpoint scan clears it automatically |

Statuses only move **forward**. A stray scan at a hub can never turn a
delivered parcel back into "In Transit", and a parcel flagged as "Exception"
recovers automatically on its next scan.

---

## 2. Starting the application

```bash
pip install -r requirements.txt          # once
flask --app backend.app seed-demo        # optional: load one week of demo data
flask --app backend.app run --host 0.0.0.0 --port 5000
```

Then open `http://localhost:5000`. The database file
(`database/tracking.db`) is created and seeded with the default checkpoints
automatically on first start.

---

## 3. Navigation bar (available on every page)

| Element | What it does |
| --- | --- |
| RFID Parcel Tracking logo | Returns to the dashboard |
| Dashboard | Opens the live overview (section 4) |
| Parcels | Opens the searchable parcel list (section 5) |
| + Register parcel | Opens the registration form (section 6) |

Coloured message banners appear directly below the navigation bar after every
action (green = success, red = error), e.g. "Parcel RPT-20261202-7F3K
registered for Ananya Rao."

---

## 4. Dashboard page (`/`)

The dashboard is the live control room. It loads server-rendered and then
refreshes itself **every 10 seconds** — no manual reload needed.

### 4.1 Page header and live indicator

| Element | What it does |
| --- | --- |
| Title "Dashboard" | Page heading |
| Live pill (top right) | Shows "Live" on first load, then "Updated hh:mm:ss" after each automatic refresh. If the server cannot be reached it shows "Refresh failed — retrying" and keeps trying |

### 4.2 KPI cards (top row)

| Card | Big number shows | Small line below shows | Click target |
| --- | --- | --- | --- |
| Total parcels | Every registered parcel | "N registered, awaiting first scan" — clicking it opens the parcel list filtered to Registered parcels | Opens the full parcel list |
| In transit | Parcels currently In Transit + Out for Delivery | "N stale (no scan in 48h)" — in-transit parcels with no checkpoint read for longer than the configured threshold; clicking opens the In Transit list | Opens the parcel list filtered to In Transit |
| Delivered | Parcels that reached the delivery checkpoint | Delivery rate in percent = delivered parcels divided by all parcels | Opens the parcel list filtered to Delivered |
| Scans today | Checkpoint reads since midnight UTC | Total scans ever recorded | Not clickable |

### 4.3 Status breakdown card

- **Stacked bar** — one coloured segment per status; each segment's width is
  proportional to that status's share of all parcels. Hovering a segment shows
  a tooltip with the status name and exact count.
- **Legend** — one entry per status with its count, e.g. "In Transit · 4".
  **Clicking a legend entry opens the parcel list pre-filtered to that
  status** — the fastest way to drill into a group.
- **Average delivery time** — for delivered parcels, the average number of
  hours between their first and last scan. Shown as "—" when nothing has been
  delivered yet.

### 4.4 Scan activity card

- A bar chart of **scan counts per day for the last 7 days** (UTC days).
- The number above each bar is that day's scan count; the weekday label sits
  below it. Bars are scaled against the busiest day of the week, so the
  tallest bar always fills the chart.
- Days without any scans show a zero and a minimal bar, which makes quiet
  periods immediately visible.
- The chart re-renders on every automatic refresh.

### 4.5 Recent scans card

A table of the **8 most recent checkpoint reads**, newest first, refreshed
automatically:

| Column | Meaning |
| --- | --- |
| Time | Exact UTC timestamp plus a relative age such as "3h ago" |
| Tracking | Tracking number — click it to open that parcel's detail page |
| Recipient | Name of the person the parcel is addressed to |
| Checkpoint | Name of the location where the tag was read |
| Device | ID of the scanner that sent the read (e.g. `ESP32-HUB-01`, `web-console`, `simulator`) |
| Status | The parcel's status after that scan |

The **"View all parcels →"** button above the table opens the full parcel
list. If the table shows the empty-state message, no scans have been recorded
yet — record one from a parcel page or connect a scanner.

---

## 5. Parcels page (`/parcels`)

### 5.1 Header

Shows the total number of tracked parcels (or matches, when filters are
active) and the **+ Register parcel** button.

### 5.2 Search and filter bar

| Control | Behaviour |
| --- | --- |
| Search box | Free-text search across tracking number, recipient name, destination and tag UID. UIDs match in any format — `04a3b2c1`, `04:A3:B2:C1` and `0x04 0xA3…` all find the same parcel |
| Status dropdown | Restricts the list to one status: All statuses, Registered, In Transit, Out for Delivery, Delivered, Exception |
| Apply | Runs the search/filter |
| Clear | Appears only when a search or filter is active; resets the list |

### 5.3 Parcel table

| Column | Meaning |
| --- | --- |
| Checkbox | Ticks a parcel for bulk deletion (section 5.4) |
| Tracking | Tracking number; clicking opens the detail page |
| Recipient | Name plus phone number when provided |
| Destination | Delivery address / city |
| Tag UID | Canonical UID of the attached RFID tag, formatted with colons |
| Status | Current status badge |
| Last scan | Relative time of the most recent checkpoint read, or "—" for never-scanned parcels |
| Actions | **View** opens the detail page; **Delete** removes that single parcel (with confirmation) |

When more parcels exist than one page holds, pagination controls
(**← Prev**, "Page x of y", **Next →**) appear below the table.

### 5.4 Removing parcels — three options

Deletion is **permanent** and also removes the parcel's scan history. A
confirmation dialog protects every option.

**Option A — delete a single parcel from the list.** Click the red **Delete**
button on the parcel's row and confirm.

**Option B — bulk delete several parcels at once.**

1. Tick the checkbox of each parcel to remove — or tick the checkbox in the
   table header to select the whole page at once.
2. A red bulk bar appears above the table: "N selected" with three controls:
   **Delete selected**, **Clear selection**, and a reminder that scan history
   is removed too.
3. Click **Delete selected**, confirm the dialog, and all ticked parcels are
   deleted in one request. The page reloads with your search/status filters
   preserved and a green banner reporting how many parcels were removed.

**Option C — delete from the detail page.** Open the parcel and use
**Delete parcel** in the right-hand action panel (section 7.4).

**Recipe: remove all registered parcels.** On the Parcels page choose
*Registered* in the status dropdown and click **Apply**, tick the header
checkbox to select every listed parcel, then **Delete selected** and confirm.
Repeat for any further pages if the list is long.

Programmatic alternative: `DELETE /api/parcels/<tracking_number>` (section 9).

---

## 6. Register parcel page (`/parcels/new`)

Creates a tracking record and binds an RFID tag to it. The new parcel always
starts in **Registered** status.

| Field | Required | Rules and accepted values |
| --- | --- | --- |
| RFID tag UID | Yes | Any common UID format is accepted and normalised to uppercase hex — `04:A3:B2:C1`, `04a3b2c1`, `0x04 0xA3 0xB2 0xC1`. A UID already attached to another parcel is rejected |
| Origin checkpoint | No | Checkpoint where the parcel is tagged; defaults to the origin warehouse |
| Recipient name | Yes | 2–120 characters |
| Recipient phone | No | Digits with optional +, spaces, dashes or brackets, e.g. `+91 98450 12345` |
| Destination | Yes | 2–200 characters |
| Notes | No | Up to 500 characters of handling instructions (shown as a callout on the detail page) |

Invalid fields are outlined in red with an explanation under the field; the
form keeps everything you typed. On success a green banner appears and you are
redirected to the new parcel's detail page, which shows its generated tracking
number (`RPT-YYYYMMDD-XXXX`).

---

## 7. Parcel details page (`/parcels/<tracking_number>`)

### 7.1 Header

Tracking number (large, monospace), current **status badge**, and a one-line
summary "Recipient · Destination".

### 7.2 Information grid

| Item | Meaning |
| --- | --- |
| Tag UID | UID of the attached RFID tag, colon-formatted |
| Phone | Recipient phone number, if provided |
| Origin | Checkpoint where the parcel was registered |
| Registered | Creation timestamp (UTC) |
| Last update | Timestamp of the latest status change |
| Scans | Total number of checkpoint reads recorded |

If notes were entered during registration they appear in an indigo callout
below the grid.

### 7.3 Record scan at checkpoint

A dropdown listing every known checkpoint plus a **Scan** button. This
simulates a physical scanner reading the parcel's tag at the chosen
checkpoint — ideal for demos without hardware. The scan is stored with device
ID `web-console`, the timeline gains a new entry, and the status advances if
the checkpoint is further along the journey (a green banner reports the
change, e.g. "Status → In Transit").

### 7.4 Delete parcel

Red button below the scan form. After the confirmation dialog the parcel and
its entire scan history are removed and you are returned to the parcel list
with a confirmation banner.

### 7.5 Tracking timeline

Chronological (oldest at top) list of every scan:

- The **dot colour** reflects the checkpoint stage: grey = origin, amber =
  transit, violet = out for delivery, green = delivered.
- Each entry shows the checkpoint name and code, the exact UTC time and
  relative age, the scanner device ID and the Wi-Fi signal strength (RSSI)
  reported by the device.

An empty timeline ("No scans yet…") means the parcel is registered but has
not passed any checkpoint.

### 7.6 Journey progress

Four steps — Registered at origin, In transit, Out for delivery, Delivered —
with done steps filled green and the current step ringed in indigo, so the
parcel's position in the delivery pipeline is visible at a glance.

### 7.7 Scanner payload example

A ready-to-copy `curl` command showing exactly what an ESP32 scanner sends
for this tag. Replace `<server>` with the backend host name or IP address and
`MYS-HUB` with the checkpoint code of the scanner you are configuring.

---

## 8. Checkpoints and status mapping

Each checkpoint has a **stage**; the stage decides which status a scan there
produces:

| Code | Name | Stage | A scan here sets the parcel to |
| --- | --- | --- | --- |
| ORG-01 | Origin Warehouse — Mysuru | origin | Registered (no change if already moving) |
| MYS-HUB | Mysuru Distribution Hub | transit | In Transit |
| BLR-SC | Bengaluru Sorting Center | transit | In Transit |
| HYD-HUB | Hyderabad Regional Hub | transit | In Transit |
| OFD-01 | Out for Delivery — Local Depot | out_for_delivery | Out for Delivery |
| DLV-01 | Delivery Confirmation Point | delivered | Delivered |

To add a checkpoint, insert a row into the `locations` table (any SQLite
client) with a unique `code`, a `name` and one of the four stages, then
configure scanners with that code. Unknown codes are rejected by the API with
HTTP 422 until the checkpoint exists.

---

## 9. REST API reference

| Method and path | Purpose |
| --- | --- |
| POST /api/scans | Ingest one tag read (used by ESP32 scanners) |
| GET /api/scans?limit=20 | Most recent scans, newest first |
| POST /api/scans/simulate | Record a scan for a known parcel by tracking number or tag UID |
| GET /api/locations | List of checkpoints with code, name and stage |
| GET /api/parcels | List parcels; filters `status`, `search`, `page`, `per_page` |
| POST /api/parcels | Register a new parcel |
| GET /api/parcels/«tracking» | Parcel details including its full scan timeline |
| PATCH /api/parcels/«tracking» | Update recipient, phone, destination, notes or status |
| DELETE /api/parcels/«tracking» | Remove a parcel and its scans |
| GET /api/dashboard/stats | All dashboard metrics as one JSON document |

Scanner request example:

```bash
curl -X POST http://localhost:5000/api/scans \
  -H 'Content-Type: application/json' \
  -d '{"tag_uid":"04:A3:B2:C1","device_id":"ESP32-HUB-01","location_code":"MYS-HUB","rssi":-61}'
```

Response codes you will meet in practice:

| Code | Meaning |
| --- | --- |
| 201 | Scan accepted; the reply contains the scan, the updated parcel and whether the status changed |
| 400 | Malformed JSON, missing tag UID, or invalid timestamp |
| 401 | The backend has SCANNER_API_KEY set and the X-API-Key header is missing or wrong |
| 404 | unknown_tag — no parcel is registered to that UID |
| 409 | duplicate_tag — the UID is already attached to another parcel |
| 422 | unknown_location — the checkpoint code does not exist |

---

## 10. ESP32 scanner behaviour

Wiring (VSPI): SDA/SS → GPIO 5, SCK → 18, MOSI → 23, MISO → 19, RST → 22,
3.3V and GND to the reader; optional green LED on GPIO 25 and red LED on
GPIO 26. All settings live in the configuration block at the top of
`esp32_firmware/rfid_scanner/rfid_scanner.ino`.

| Behaviour | Detail |
| --- | --- |
| Tag debounce | The same UID resting on the reader is reported at most once every 4 seconds |
| Accepted scan | Green LED blinks twice; the read is stored and shown on the dashboard |
| Rejected scan | Red LED blinks three times — unknown tag (404), unknown checkpoint (422), auth failure (401) or network error |
| Retry policy | Up to 3 attempts with increasing delay for transient failures; 404/422 are not retried because repeating them cannot succeed |
| Wi-Fi | Automatic connection at boot and automatic reconnect whenever the link drops |
| Security | If SCANNER_API_KEY is configured on the server, set the same value in API_KEY in the sketch |

---

## 11. Configuration reference

| Environment variable | Default | Effect |
| --- | --- | --- |
| RFID_DATABASE | database/tracking.db | Path of the SQLite database file |
| SCANNER_API_KEY | not set | When set, every scan POST must include the matching X-API-Key header |
| STALE_AFTER_HOURS | 48 | Age after which an in-transit parcel without scans counts as stale |
| SECRET_KEY | dev value | Flask session signing key — set a real value in production |
| PER_PAGE_DEFAULT | 20 | Rows per page on the Parcels list |

---

## 12. Testing

```bash
python -m pytest -q
```

The suite covers the database schema and constraints, parcel validation,
status-transition rules, every REST endpoint, the scanner authentication, the
bulk-delete flow and all server-rendered pages. Each test runs against a fresh
temporary database.

---

## 13. Troubleshooting and FAQ

**A scanner read returns 404 unknown_tag.** The UID is not registered yet.
Register the parcel in the web app (or via POST /api/parcels) using exactly
that UID — any format is accepted and normalised.

**A scanner read returns 422 unknown_location.** LOCATION_CODE in the sketch
does not match any checkpoint code. Compare it with the table in section 8 or
with GET /api/locations.

**The dashboard numbers do not change.** The page refreshes every 10 seconds;
also confirm the browser can reach the server (the live pill shows "Refresh
failed — retrying" otherwise). Note that "Scans today" counts UTC days.

**A parcel is stuck on "Registered".** It simply has not passed a checkpoint
yet. Record a scan from its detail page or wait for a scanner read at a
transit-stage checkpoint.

**What does "stale" mean?** An In Transit / Out for Delivery parcel whose last
scan (or registration, if never scanned) is older than STALE_AFTER_HOURS. It
is a visual warning only — the status itself is not changed automatically.

**All timestamps look a few hours off.** Times are stored and displayed in
UTC. The relative ages ("3h ago") are always correct regardless of timezone.

**How do I reset the demo data?** Run `flask --app backend.app seed-demo`
again — it refreshes the same ten demo parcels in place. To start completely
from scratch, stop the server, delete `database/tracking.db` and start again.

**How do I remove everything at once?** Filter the parcel list to the group
you want gone, tick the header checkbox and use **Delete selected** (section
5.4), or delete the database file as above.

---

## 14. Project structure

```
backend/            Flask app, config, services (parcels, scans), REST routes
database/           schema.sql (tables + default checkpoints), tracking.db
esp32_firmware/     ESP32 + MFRC522 scanner sketch
frontend/           templates, stylesheet and JavaScript for the web UI
tests/              pytest suite (database layer, REST API, web pages)
docs/               this guide (Markdown and Word formats)
```
