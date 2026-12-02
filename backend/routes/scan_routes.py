"""Scanner-facing JSON API: scan ingestion, simulation and checkpoint list."""
from flask import Blueprint, current_app, jsonify, request

from backend.database import get_db
from backend.services import parcel_service, scan_service

scan_bp = Blueprint("scans", __name__)


def _unauthorized():
    """Enforce the optional shared scanner secret (``X-API-Key`` header)."""
    expected = current_app.config.get("SCANNER_API_KEY")
    if expected and request.headers.get("X-API-Key") != expected:
        return jsonify({"error": "unauthorized",
                        "message": "Missing or invalid X-API-Key header."}), 401
    return None


def _error(exc):
    return jsonify({"error": exc.error_code, "message": str(exc)}), exc.status_code


@scan_bp.route("/api/scans", methods=["GET", "POST"])
def api_scans():
    db = get_db()

    if request.method == "GET":
        try:
            limit = int(request.args.get("limit", 20))
        except ValueError:
            limit = 20
        return jsonify({"scans": scan_service.recent_scans(db, limit)})

    denied = _unauthorized()
    if denied:
        return denied

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_json",
                        "message": "Request body must be a JSON object."}), 400
    try:
        result = scan_service.record_scan(
            db,
            tag_uid=payload.get("tag_uid"),
            device_id=payload.get("device_id"),
            location_code=payload.get("location_code"),
            rssi=payload.get("rssi"),
            scanned_at=payload.get("scanned_at"),
        )
    except scan_service.ScanError as exc:
        return _error(exc)
    return jsonify(result), 201


@scan_bp.route("/api/scans/simulate", methods=["POST"])
def api_simulate_scan():
    """Record a scan by tracking number — lets the demo run without hardware."""
    denied = _unauthorized()
    if denied:
        return denied

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_json",
                        "message": "Request body must be a JSON object."}), 400

    tracking_number = (payload.get("tracking_number") or "").strip()
    tag_uid = (payload.get("tag_uid") or "").strip()
    location_code = payload.get("location_code")
    if not location_code:
        return jsonify({"error": "validation_error",
                        "message": "location_code is required."}), 400

    db = get_db()
    if tracking_number:
        parcel = parcel_service.get_parcel(db, tracking_number)
    else:
        parcel = parcel_service.get_parcel_by_tag(db, tag_uid)
    if parcel is None:
        return jsonify({"error": "not_found",
                        "message": "No parcel matches the supplied tracking_number/tag_uid."}), 404

    try:
        result = scan_service.record_scan(
            db,
            tag_uid=parcel["tag_uid"],
            device_id="simulator",
            location_code=location_code,
            rssi=payload.get("rssi", -60),
            scanned_at=payload.get("scanned_at"),
        )
    except scan_service.ScanError as exc:
        return _error(exc)
    return jsonify(result), 201


@scan_bp.route("/api/locations", methods=["GET"])
def api_locations():
    """Checkpoint list — scanners can fetch this to validate their config."""
    return jsonify({"locations": parcel_service.list_locations(get_db())})
