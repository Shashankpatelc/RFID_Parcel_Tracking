# RFID Parcel Tracking — Dashboard & User Guide

This guide explains every option available in the RFID Parcel Tracking web
application. The idea is deliberately simple:

**An RFID tag is attached to a product. When a scanner reads that tag at a
checkpoint, the system registers that the product reached that checkpoint,
with the exact time and the scanner that saw it. That is the whole job —
everything in the app exists to record and show these checkpoint arrivals.**

---

## 1. The system at a glance

1. A product (parcel) gets an RFID tag — a small sticker or fob with a unique
   UID such as `04:A3:B2:C1` — when it is registered in the web app.
2. ESP32 scanner nodes with MFRC522 readers sit at checkpoints (warehouse,
   sorting hubs, delivery depot). When a tagged product passes a checkpoint,
   the scanner reads the UID and sends it to the backend.
3. The backend stores one arrival record — *product X reached checkpoint Y at
   time T, read by device D* — and the dashboard updates within seconds.

There are no delivery statuses to manage: the list of checkpoints a product
has reached, with timestamps, **is** its tracking information.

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
action (green = success, red = error), e.g. "Arrival recorded at Mysuru
Distribution Hub."

---

## 4. Dashboard page (`/`)

The dashboard is the live control room. It loads server-rendered and then
refreshes itself **every 10 seconds** — no manual reload needed.

### 4.1 Page header and live indicator

| Element | What it does |
| --- | --- |
| Title "Dashboard" | Page heading, with a one-line reminder of what the system does |
| Live pill (top right) | Shows "Live" on first load, then "Updated hh:mm:ss" after each automatic refresh. If the server cannot be reached it shows "Refresh failed — retrying" and keeps trying |

### 4.2 KPI cards (top row)

| Card | Big number shows | Small line below shows | Click target |
| --- | --- | --- | --- |
| Total parcels | Every registered product | "products with an RFID tag attached" | Opens the full parcel list |
| Arrivals today | Checkpoint arrivals since midnight UTC | Total arrivals ever recorded | Not clickable |
| Checkpoints | Number of scanner locations in the network | "scanner locations in the network" | Not clickable |
| Awaiting first scan | Products with no checkpoint arrival yet | "no checkpoint arrival recorded yet" | Opens the parcel list filtered to those products |

### 4.3 Arrivals by checkpoint card

One horizontal bar per checkpoint, longest bar first:

- The **bar length** is proportional to that checkpoint's share of arrivals
  (scaled against the busiest checkpoint).
- The **number on the right** is the exact arrival count for that checkpoint.
- Checkpoints with no arrivals yet are listed too, with a count of 0 — useful
  for spotting a scanner that is offline or misconfigured.
- The card re-renders on every automatic refresh.

### 4.4 Scan activity card

- A bar chart of **arrival counts per day for the last 7 days** (UTC days).
- The number above each bar is that day's arrival count; the weekday label
  sits below it. Bars are scaled against the busiest day of the week.
- Days without arrivals show a zero and a minimal bar, which makes quiet
  periods immediately visible.

### 4.5 Recent checkpoint arrivals card

A table of the **8 most recent tag reads**, newest first, refreshed
automatically:

| Column | Meaning |
| --- | --- |
| Time | Exact UTC timestamp plus a relative age such as "3h ago" |
| Tracking | Tracking number — click it to open that product's detail page |
| Recipient | Name of the person the product is addressed to |
| Checkpoint | Name of the location where the tag was read |
| Device | ID of the scanner that sent the read (e.g. `ESP32-HUB-01`, `web-console`, `simulator`) |

The **"View all parcels →"** button above the table opens the full parcel
list. If the table shows the empty-state message, no tag has been scanned yet
— record an arrival from a parcel page or connect a scanner.

---

## 5. Parcels page (`/parcels`)

### 5.1 Header

Shows the total number of tracked parcels (or matches, when filters are
active) and the **+ Register parcel** button.

### 5.2 Search and filter bar

| Control | Behaviour |
| --- | --- |
| Search box | Free-text search across tracking number, recipient name, destination and tag UID. UIDs match in any format — `04a3b2c1`, `04:A3:B2:C1` and `0x04 0xA3…` all find the same parcel |
| "Awaiting first scan only" checkbox | Restricts the list to products that have not reached any checkpoint yet |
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
| Arrivals | How many checkpoints this product has reached so far |
| Last checkpoint | Name of the most recent checkpoint it was scanned at, or "—" if never scanned |
| Last seen | Relative time of the most recent arrival, or "—" if never scanned |
| Actions | **View** opens the detail page; **Delete** removes that single parcel (with confirmation) |

When more parcels exist than one page holds, pagination controls
(**← Prev**, "Page x of y", **Next →**) appear below the table.

### 5.4 Removing parcels — three options

Deletion is **permanent** and also removes the parcel's arrival history. A
confirmation dialog protects every option.

**Option A — delete a single parcel from the list.** Click the red **Delete**
button on the parcel's row and confirm.

**Option B — bulk delete several parcels at once.**

1. Tick the checkbox of each parcel to remove — or tick the checkbox in the
   table header to select the whole page at once.
2. A red bulk bar appears above the table: "N selected" with three controls:
   **Delete selected**, **Clear selection**, and a reminder that the arrival
   history is removed too.
3. Click **Delete selected**, confirm the dialog, and all ticked parcels are
   deleted in one request. The page reloads with your search/filter preserved
   and a green banner reporting how many parcels were removed.

**Option C — delete from the detail page.** Open the parcel and use
**Delete parcel** in the right-hand action panel (section 7.4).

**Recipe: remove every product awaiting its first scan.** On the Parcels page
tick *Awaiting first scan only* and click **Apply**, tick the header checkbox
to select every listed parcel, then **Delete selected** and confirm. Repeat
for any further pages if the list is long.

Programmatic alternative: `DELETE /api/parcels/<tracking_number>` (section 9).

---

## 6. Register parcel page (`/parcels/new`)

Creates the product record and binds an RFID tag to it.

| Field | Required | Rules and accepted values |
| --- | --- | --- |
| RFID tag UID | Yes | Any common UID format is accepted and normalised to uppercase hex — `04:A3:B2:C1`, `04a3b2c1`, `0x04 0xA3 0xB2 0xC1`. A UID already attached to another parcel is rejected |
| Origin checkpoint | No | Checkpoint where the product is tagged; defaults to the first checkpoint (origin warehouse) |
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

Tracking number (large, monospace) and a pill that summarises progress at a
glance: **"Last checkpoint: Mysuru Distribution Hub"** or **"Awaiting first
scan"** for products that have not been scanned yet. Below it a one-line
summary "Recipient · Destination".

### 7.2 Information grid

| Item | Meaning |
| --- | --- |
| Tag UID | UID of the attached RFID tag, colon-formatted |
| Phone | Recipient phone number, if provided |
| Tagged at | Checkpoint where the product was registered |
| Registered | Creation timestamp (UTC) |
| Last checkpoint | Most recent checkpoint the product reached |
| Arrivals | Total number of checkpoint arrivals recorded |

If notes were entered during registration they appear in an indigo callout
below the grid.

### 7.3 Record arrival at checkpoint

A dropdown listing every known checkpoint plus a **Record** button. This
simulates a physical scanner reading the product's tag at the chosen
checkpoint — ideal for demos without hardware. The arrival is stored with
device ID `web-console`, the timeline gains a new entry and a green banner
confirms "Arrival recorded at …".

### 7.4 Delete parcel

Red button below the record form. After the confirmation dialog the parcel and
its entire arrival history are removed and you are returned to the parcel list
with a confirmation banner.

### 7.5 Checkpoints reached (timeline)

Chronological list (oldest at top, newest at the bottom) of every arrival:

- The **latest entry is highlighted** with a green dot and a "latest" pill.
- Each entry shows the checkpoint name and code, the exact UTC time and
  relative age, the scanner device ID and the Wi-Fi signal strength (RSSI)
  reported by the device.

An empty timeline ("No arrivals yet…") means the product is registered but has
not passed any checkpoint.

### 7.6 Arrival summary

Compact statistics next to the timeline: **First arrival**, **Latest
arrival**, **Distinct checkpoints** reached, and **Total arrivals**.

### 7.7 Scanner payload example

A ready-to-copy `curl` command showing exactly what an ESP32 scanner sends for
this tag. Replace `<server>` with the backend host name or IP address and
`MYS-HUB` with the checkpoint code of the scanner you are configuring.

---

## 8. Checkpoints

Checkpoints are the places scanners are installed. Each has a unique code that
scanners must send with every read:

| Code | Name | Description |
| --- | --- | --- |
| ORG-01 | Origin Warehouse — Mysuru | Products are tagged and dispatched from here |
| MYS-HUB | Mysuru Distribution Hub | City-level sorting hub |
| BLR-SC | Bengaluru Sorting Center | Regional sorting center |
| HYD-HUB | Hyderabad Regional Hub | Regional hub for northbound freight |
| OFD-01 | Local Delivery Depot | Last-mile delivery depot |
| DLV-01 | Delivery Point | Final handover point |

To add a checkpoint, insert a row into the `locations` table (any SQLite
client) with a unique `code` and a `name`, then configure scanners with that
code. Unknown codes are rejected by the API with HTTP 422 until the checkpoint
exists.

---

## 9. REST API reference

| Method and path | Purpose |
| --- | --- |
| POST /api/scans | Register one checkpoint arrival (used by ESP32 scanners) |
| GET /api/scans?limit=20 | Most recent arrivals, newest first |
| POST /api/scans/simulate | Register an arrival for a known parcel by tracking number or tag UID |
| GET /api/locations | List of checkpoints with code and name |
| GET /api/parcels | List parcels; filters `search`, `awaiting`, `page`, `per_page` |
| POST /api/parcels | Register a new parcel |
| GET /api/parcels/«tracking» | Parcel details including its full arrival timeline |
| PATCH /api/parcels/«tracking» | Update recipient, phone, destination, notes or origin checkpoint |
| DELETE /api/parcels/«tracking» | Remove a parcel and its arrivals |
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
| 201 | Arrival recorded; the reply contains the new arrival row and the refreshed parcel |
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
| Accepted arrival | Green LED blinks twice; the arrival is stored and shown on the dashboard |
| Rejected arrival | Red LED blinks three times — unknown tag (404), unknown checkpoint (422), auth failure (401) or network error |
| Retry policy | Up to 3 attempts with increasing delay for transient failures; 404/422 are not retried because repeating them cannot succeed |
| Wi-Fi | Automatic connection at boot and automatic reconnect whenever the link drops |
| Security | If SCANNER_API_KEY is configured on the server, set the same value in API_KEY in the sketch |

---

## 11. Configuration reference

| Environment variable | Default | Effect |
| --- | --- | --- |
| RFID_DATABASE | database/tracking.db | Path of the SQLite database file |
| SCANNER_API_KEY | not set | When set, every scan POST must include the matching X-API-Key header |
| SECRET_KEY | dev value | Flask session signing key — set a real value in production |
| PER_PAGE_DEFAULT | 20 | Rows per page on the Parcels list |

---

## 12. Testing

```bash
python -m pytest -q
```

The suite covers the database schema and constraints, parcel validation,
arrival recording, every REST endpoint, the scanner authentication, the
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
failed — retrying" otherwise). Note that "Arrivals today" counts UTC days.

**Where do I see which checkpoints a product reached?** Open the product from
the Parcels list — the "Checkpoints reached" timeline lists every arrival with
its checkpoint, time and scanner, newest entry highlighted.

**A product shows "Awaiting first scan".** It is registered but no scanner has
read its tag yet. Record an arrival from its detail page, or wait for it to
pass a checkpoint.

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
backend/            Flask app, config, services (parcels, arrivals), REST routes
database/           schema.sql (tables + default checkpoints), tracking.db
esp32_firmware/     ESP32 + MFRC522 scanner sketch
frontend/           templates, stylesheet and JavaScript for the web UI
tests/              pytest suite (database layer, REST API, web pages)
docs/               this guide (Markdown and Word formats)
```
