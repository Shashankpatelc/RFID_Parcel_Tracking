"""RFID-Based Parcel Tracking System - Flask backend.

Run it with:
    cd backend
    pip install -r requirements.txt
    python app.py

Then open http://localhost:5000
The ESP32 posts scans to http://<your-laptop-IP>:5000/api/scan

Duplicate-scan rule: a repeat scan of the same parcel at the same
checkpoint within DUPLICATE_WINDOW_SECONDS (default 10s, see
database.py) is acknowledged but NOT stored as a new scan event.
"""
import os
from datetime import datetime

from flask import Flask, jsonify, redirect, render_template, request, url_for

import database

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)

app = Flask(
    __name__,
    template_folder=os.path.join(PROJECT_DIR, "templates"),
    static_folder=os.path.join(PROJECT_DIR, "static"),
)

DEFAULT_CHECKPOINT = os.environ.get("DEFAULT_CHECKPOINT", "Checkpoint-1")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def next_parcel_code(conn):
    """Generate a simple human-friendly code like PRC-2026-0001."""
    year = datetime.now().year
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM parcels WHERE parcel_code LIKE ?",
        (f"PRC-{year}-%",),
    ).fetchone()
    return f"PRC-{year}-{row['c'] + 1:04d}"


def create_parcel(conn, data):
    """Insert a parcel. Returns (parcel_dict, error_message)."""
    recipient_name = (data.get("recipient_name") or "").strip()
    rfid_uid = database.normalize_uid(data.get("rfid_uid"))
    if not recipient_name:
        return None, "Recipient name is required."
    if not rfid_uid:
        return None, "RFID UID is required."
    if len(rfid_uid) < 4 or len(rfid_uid) % 2 != 0 or not all(
        c in "0123456789ABCDEF" for c in rfid_uid
    ):
        return None, "RFID UID must be hex characters (e.g. 04:A3:B2:C1)."

    existing = conn.execute(
        "SELECT id FROM parcels WHERE rfid_uid = ?", (rfid_uid,)
    ).fetchone()
    if existing:
        return None, f"This RFID UID ({database.format_uid(rfid_uid)}) is already assigned to a parcel."

    parcel_code = (data.get("parcel_code") or "").strip() or next_parcel_code(conn)
    try:
        cur = conn.execute(
            """
            INSERT INTO parcels
                (parcel_code, recipient_name, recipient_phone, destination,
                 description, rfid_uid, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                parcel_code,
                recipient_name,
                (data.get("recipient_phone") or "").strip(),
                (data.get("destination") or "").strip(),
                (data.get("description") or "").strip(),
                rfid_uid,
                (data.get("status") or "Registered").strip() or "Registered",
            ),
        )
        conn.commit()
    except Exception as exc:  # e.g. duplicate parcel_code
        conn.rollback()
        return None, f"Could not register parcel: {exc}"

    row = conn.execute("SELECT * FROM parcels WHERE id = ?", (cur.lastrowid,)).fetchone()
    return database.parcel_to_dict(row), None


def get_recent_scans(conn, limit=10):
    rows = conn.execute(
        """
        SELECT s.*, p.parcel_code, p.recipient_name
        FROM scan_events s
        LEFT JOIN parcels p ON p.id = s.parcel_id
        ORDER BY s.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [database.scan_to_dict(r) for r in rows]


def get_stats(conn):
    def one(query, params=()):
        return conn.execute(query, params).fetchone()[0]

    return {
        "total_parcels": one("SELECT COUNT(*) FROM parcels"),
        "scans_today": one(
            "SELECT COUNT(*) FROM scan_events WHERE date(scanned_at) = date('now', 'localtime')"
        ),
        "total_scans": one("SELECT COUNT(*) FROM scan_events"),
        "unknown_tags": one("SELECT COUNT(*) FROM scan_events WHERE status = 'unknown'"),
        "parcels_scanned_today": one(
            """
            SELECT COUNT(DISTINCT parcel_id) FROM scan_events
            WHERE date(scanned_at) = date('now', 'localtime') AND parcel_id IS NOT NULL
            """
        ),
        "duplicate_window_seconds": database.DUPLICATE_WINDOW_SECONDS,
    }


# ---------------------------------------------------------------------------
# Web pages
# ---------------------------------------------------------------------------
@app.route("/")
def dashboard():
    conn = database.get_connection()
    try:
        stats = get_stats(conn)
        recent_scans = get_recent_scans(conn, limit=10)
        recent_parcels = [
            database.parcel_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM parcels ORDER BY id DESC LIMIT 5"
            ).fetchall()
        ]
    finally:
        conn.close()
    return render_template(
        "dashboard.html", stats=stats, recent_scans=recent_scans, recent_parcels=recent_parcels
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    if request.method == "POST":
        conn = database.get_connection()
        try:
            parcel, error = create_parcel(conn, request.form)
            if parcel:
                return redirect(url_for("parcel_details", parcel_id=parcel["id"]))
        finally:
            conn.close()
    return render_template("register.html", error=error, form=request.form)


@app.route("/parcels")
def parcels():
    query = (request.args.get("q") or "").strip()
    conn = database.get_connection()
    try:
        if query:
            like = f"%{query}%"
            uid_like = f"%{database.normalize_uid(query)}%"
            rows = conn.execute(
                """
                SELECT * FROM parcels
                WHERE parcel_code LIKE ? OR recipient_name LIKE ?
                   OR destination LIKE ? OR rfid_uid LIKE ?
                ORDER BY id DESC
                """,
                (like, like, like, uid_like),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM parcels ORDER BY id DESC").fetchall()
        parcel_list = [database.parcel_to_dict(r) for r in rows]
    finally:
        conn.close()
    return render_template("parcels.html", parcels=parcel_list, q=query)


@app.route("/parcels/<int:parcel_id>")
def parcel_details(parcel_id):
    conn = database.get_connection()
    try:
        row = conn.execute("SELECT * FROM parcels WHERE id = ?", (parcel_id,)).fetchone()
        if row is None:
            return "Parcel not found", 404
        parcel = database.parcel_to_dict(row)
        history = [
            database.scan_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM scan_events WHERE parcel_id = ? ORDER BY id DESC",
                (parcel_id,),
            ).fetchall()
        ]
    finally:
        conn.close()
    return render_template("parcel_details.html", parcel=parcel, history=history)


@app.route("/parcels/<int:parcel_id>/delete", methods=["POST"])
def delete_parcel(parcel_id):
    conn = database.get_connection()
    try:
        conn.execute("DELETE FROM parcels WHERE id = ?", (parcel_id,))
        conn.commit()
    finally:
        conn.close()
    return redirect(url_for("parcels"))


@app.route("/simulate")
def simulate():
    """Test page: send a fake RFID scan to /api/scan without hardware."""
    return render_template("simulate.html")


# ---------------------------------------------------------------------------
# REST API (used by the ESP32 and by the simulate page)
# ---------------------------------------------------------------------------
@app.route("/api/health")
def api_health():
    return jsonify(status="ok", duplicate_window_seconds=database.DUPLICATE_WINDOW_SECONDS)


@app.route("/api/scan", methods=["POST"])
def api_scan():
    """Receive one RFID scan from the ESP32 (or the simulate page).

    Expected JSON: {"uid": "04:A3:B2:C1", "checkpoint": "Checkpoint-1",
                    "device_id": "ESP32-01"}
    Responses:
      200 {"status": "registered", "parcel": {...}}
      200 {"status": "duplicate",  "parcel": {...}, "message": ...}
      404 {"status": "unknown",    "uid": "..."}
      400 {"status": "error",      "message": ...}
    """
    data = request.get_json(silent=True) or {}
    # Accept form posts too, so the feature is easy to test with curl.
    if not data and request.form:
        data = request.form.to_dict()

    rfid_uid = database.normalize_uid(data.get("uid") or data.get("rfid_uid"))
    if not rfid_uid:
        return jsonify(status="error", message="Missing 'uid' in request."), 400

    checkpoint = (data.get("checkpoint") or DEFAULT_CHECKPOINT).strip() or DEFAULT_CHECKPOINT
    device_id = (data.get("device_id") or "").strip()

    conn = database.get_connection()
    try:
        parcel_row = conn.execute(
            "SELECT * FROM parcels WHERE rfid_uid = ?", (rfid_uid,)
        ).fetchone()

        if parcel_row is None:
            # Unknown tag: still record it so it shows up on the dashboard.
            conn.execute(
                """
                INSERT INTO scan_events (parcel_id, rfid_uid, checkpoint, device_id, status)
                VALUES (NULL, ?, ?, ?, 'unknown')
                """,
                (rfid_uid, checkpoint, device_id),
            )
            conn.commit()
            return jsonify(
                status="unknown",
                uid=database.format_uid(rfid_uid),
                message="Unknown RFID tag - not assigned to any parcel.",
            ), 404

        parcel = database.parcel_to_dict(parcel_row)

        # Duplicate-scan prevention for this parcel + checkpoint.
        last = conn.execute(
            """
            SELECT scanned_at FROM scan_events
            WHERE parcel_id = ? AND checkpoint = ?
            ORDER BY id DESC LIMIT 1
            """,
            (parcel["id"], checkpoint),
        ).fetchone()
        if last and last["scanned_at"]:
            try:
                last_dt = datetime.strptime(last["scanned_at"], "%Y-%m-%d %H:%M:%S")
                elapsed = (datetime.now() - last_dt).total_seconds()
            except ValueError:
                elapsed = None
            if elapsed is not None and elapsed < database.DUPLICATE_WINDOW_SECONDS:
                return jsonify(
                    status="duplicate",
                    parcel=parcel,
                    message=(
                        f"Duplicate scan ignored (same tag within "
                        f"{database.DUPLICATE_WINDOW_SECONDS}s)."
                    ),
                )

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO scan_events (parcel_id, rfid_uid, checkpoint, device_id, status)
            VALUES (?, ?, ?, ?, 'registered')
            """,
            (parcel["id"], rfid_uid, checkpoint, device_id),
        )
        conn.execute(
            """
            UPDATE parcels
            SET current_checkpoint = ?, last_seen_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (checkpoint, now, now, parcel["id"]),
        )
        conn.commit()

        parcel["current_checkpoint"] = checkpoint
        parcel["last_seen_at"] = now
        return jsonify(status="registered", parcel=parcel)
    finally:
        conn.close()


@app.route("/api/parcels", methods=["GET", "POST"])
def api_parcels():
    conn = database.get_connection()
    try:
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            parcel, error = create_parcel(conn, data)
            if error:
                return jsonify(status="error", message=error), 400
            return jsonify(status="created", parcel=parcel), 201

        query = (request.args.get("q") or "").strip()
        if query:
            like = f"%{query}%"
            uid_like = f"%{database.normalize_uid(query)}%"
            rows = conn.execute(
                """
                SELECT * FROM parcels
                WHERE parcel_code LIKE ? OR recipient_name LIKE ? OR rfid_uid LIKE ?
                ORDER BY id DESC
                """,
                (like, like, uid_like),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM parcels ORDER BY id DESC").fetchall()
        return jsonify(parcels=[database.parcel_to_dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/parcels/<int:parcel_id>")
def api_parcel(parcel_id):
    conn = database.get_connection()
    try:
        row = conn.execute("SELECT * FROM parcels WHERE id = ?", (parcel_id,)).fetchone()
        if row is None:
            return jsonify(status="error", message="Parcel not found"), 404
        parcel = database.parcel_to_dict(row)
        history = [
            database.scan_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM scan_events WHERE parcel_id = ? ORDER BY id DESC",
                (parcel_id,),
            ).fetchall()
        ]
        return jsonify(parcel=parcel, history=history)
    finally:
        conn.close()


@app.route("/api/stats")
def api_stats():
    conn = database.get_connection()
    try:
        return jsonify(get_stats(conn))
    finally:
        conn.close()


@app.route("/api/scans")
def api_scans():
    try:
        limit = min(int(request.args.get("limit", "20")), 200)
    except ValueError:
        limit = 20
    conn = database.get_connection()
    try:
        return jsonify(scans=get_recent_scans(conn, limit=limit))
    finally:
        conn.close()


if __name__ == "__main__":
    database.init_db()
    # 0.0.0.0 so the ESP32 on the same Wi-Fi can reach this server.
    app.run(host="0.0.0.0", port=5000, debug=True)
