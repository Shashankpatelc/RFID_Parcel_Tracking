# RFID-Based Parcel Tracking System (ESP32 + RC522 + Flask)

One ESP32 + one RC522 reader at a single checkpoint. The laptop runs Flask,
SQLite and the website; the ESP32 only reads RFID tags and POSTs their UIDs
to Flask over local Wi-Fi. No cloud, no paid services.

```
RFID tag -> RC522 -> ESP32 --Wi-Fi/HTTP POST--> Flask REST API -> SQLite -> Web dashboard
```

## Folder structure

```
esp32/rfid_scanner.ino      ESP32 firmware (Phase 1 test + Phase 4 Wi-Fi mode)
backend/app.py              Flask app: pages + REST API
backend/database.py         SQLite setup, UID normalization, duplicate window
backend/requirements.txt
backend/tracking.db         SQLite database (auto-created on first run)
templates/                  base, dashboard, register, parcels, parcel_details, simulate
static/css/style.css
static/js/dashboard.js      dashboard auto-refresh (polls /api/stats, /api/scans)
```

Features: register parcels & assign RFID UIDs · auto-identify scanned parcels ·
unknown-tag detection · scan timestamps · latest checkpoint + full scan history ·
search by parcel ID / recipient / RFID UID · dashboard statistics ·
duplicate scans within a configurable interval are ignored
(`DUPLICATE_WINDOW_SECONDS`, default **10**, in `backend/database.py`).

---

## PHASE 1 — Wiring + verify RFID scanning (do this first)

> ⚠️ **RC522 runs at 3.3V. Connect VCC to the ESP32 `3V3` pin — NEVER 5V/VBUS.**

ESP32 DevKit (default VSPI) wiring:

| RC522 pin | ESP32 pin | | RC522 pin | ESP32 pin |
|---|---|---|---|---|
| SDA (SS) | GPIO 5 | | RST | GPIO 22 |
| SCK | GPIO 18 | | VCC | **3V3** |
| MOSI | GPIO 23 | | GND | GND |
| MISO | GPIO 19 | | IRQ | not connected |

If your board isn't a DevKit V1 (e.g. ESP32-S3), check its pinout and change
`SS_PIN` / `RST_PIN` / `SPI.begin(...)` at the top of the sketch — nothing else.

1. Wire it up on the breadboard as above. Double-check VCC→3V3 and GND→GND.
2. Arduino IDE: install library **MFRC522** (Library Manager → search "MFRC522").
   Board → *ESP32 Dev Board Module* (or your exact board).
3. Open `esp32/rfid_scanner.ino`. Leave `ENABLE_WIFI = false` for this test.
4. Upload (USB cable), then open **Serial Monitor @ 115200 baud**.
   You should see `MFRC522 firmware version: 0x92` (not `0x00`/`0xFF` — that
   means wiring/power problem) and `RC522 OK`.
5. Hold a card/tag to the reader. Expected output:

   ```
   Card detected. UID: 04:A3:B2:C1
   ```

6. Write down each tag's UID — you'll paste these into the website in Phase 3.
   **✅ Confirm to your assistant that scanning works before continuing** (or
   report exactly what the Serial Monitor shows if it doesn't).

## PHASE 2 + 3 — Backend & website (laptop)

```bash
cd backend
pip install -r requirements.txt
python app.py
```

Open <http://localhost:5000>:

- **Dashboard** — total parcels, scans today, parcels scanned today,
  unknown-tag count, latest scans (auto-refreshes every 5 s), recent parcels.
- **Register Parcel** — recipient, phone, destination, status, and the RFID
  UID from Phase 1. Parcel codes (e.g. `PRC-2026-0001`) are auto-generated.
- **Parcels** — list + search by parcel ID, recipient, destination or RFID UID.
- **Parcel details** — full info, latest checkpoint, complete scan history.
- **Test Scan** — simulate a scan from the browser (same API the ESP32 uses),
  handy for testing without hardware.

## PHASE 4 — Connect ESP32 to Flask

1. Start Flask as above; note your laptop's LAN IP (`ipconfig` on Windows,
   `ip addr` on Linux/macOS) — e.g. `192.168.1.100`. Phone and ESP32 must be
   on the same Wi-Fi network as the laptop. Allow Python/Flask through the
   laptop firewall if prompted.
2. In `esp32/rfid_scanner.ino` set:

   ```cpp
   const bool ENABLE_WIFI = true;
   const char *WIFI_SSID = "YOUR_WIFI_NAME";
   const char *WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
   const char *SERVER_URL = "http://192.168.1.100:5000/api/scan"; // your laptop IP!
   ```

3. Upload again. The Serial Monitor now shows Wi-Fi connecting, then per scan:

   ```
   Card detected. UID: 04:A3:B2:C1
   POST http://192.168.1.100:5000/api/scan  body: {"uid":"04:A3:B2:C1","checkpoint":"Checkpoint-1","device_id":"ESP32-01"}
   HTTP 200  response: {"status": "registered", ...}
   >> Parcel identified by server.
   ```

   `HTTP 404` = unknown tag (still recorded, shown in red on the dashboard).

## PHASE 5 — Test checklist

- [ ] Registered tag → parcel identified, checkpoint + timestamp updated.
- [ ] Unknown tag → 404, appears as "Unknown tag" on dashboard.
- [ ] Same tag rescanned immediately → `duplicate`, no new history entry
      (wait >10 s, or change `DUPLICATE_WINDOW_SECONDS`, to record again).
- [ ] Parcel page shows the full scan history in order.
- [ ] Search finds parcels by ID and by UID (with or without colons).

## API reference

| Endpoint | Description |
|---|---|
| `POST /api/scan` | `{uid, checkpoint, device_id}` → `200 registered` / `200 duplicate` / `404 unknown` / `400 error` |
| `GET /api/parcels?q=` · `POST /api/parcels` | list/search · register (JSON) |
| `GET /api/parcels/<id>` | parcel + scan history |
| `GET /api/stats` · `GET /api/scans?limit=20` · `GET /api/health` | dashboard data |

Quick backend test without hardware:

```bash
curl -X POST http://localhost:5000/api/scan -H "Content-Type: application/json" \
  -d '{"uid":"04:A3:B2:C1","checkpoint":"Checkpoint-1","device_id":"ESP32-01"}'
```

## Troubleshooting

- **Serial shows firmware `0x00`/`0xFF`** → RC522 not responding: check 3.3V
  (not 5V), GND, and SDA/SCK/MOSI/MISO/RST wiring.
- **ESP32 can't reach server** → same Wi-Fi? Correct laptop IP in `SERVER_URL`
  (not `localhost`)? Flask running (`0.0.0.0:5000`)? Firewall allowing Python?
- **UID mismatch** → UIDs are normalized (case/separators ignored), so
  `04:a3:b2:c1`, `04 A3 B2 C1` and `04A3B2C1` are the same tag.
- **Change duplicate window** → set `DUPLICATE_WINDOW_SECONDS` env var or edit
  `backend/database.py`.
