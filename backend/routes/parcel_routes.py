"""Parcel pages (server-rendered) and the JSON parcel API."""
from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, url_for)

from backend.database import get_db
from backend.services import parcel_service, scan_service

parcel_bp = Blueprint("parcels", __name__)


def _int_arg(name, default):
    try:
        return int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Server-rendered pages
# ---------------------------------------------------------------------------

@parcel_bp.route("/parcels")
def parcels_page():
    db = get_db()
    search = (request.args.get("search") or "").strip() or None
    awaiting = request.args.get("awaiting") == "1"

    result = parcel_service.list_parcels(
        db, search=search, awaiting_first_scan=awaiting,
        page=max(_int_arg("page", 1), 1), per_page=current_app.config["PER_PAGE_DEFAULT"],
    )
    return render_template(
        "parcels.html",
        parcels=result["items"],
        total=result["total"],
        page=result["page"],
        pages=result["pages"],
        search=search or "",
        awaiting=awaiting,
        active_page="parcels",
    )


@parcel_bp.route("/parcels/new", methods=["GET", "POST"])
def register_parcel():
    db = get_db()
    locations = parcel_service.list_locations(db)
    form, errors = {}, {}

    if request.method == "POST":
        form = request.form.to_dict()
        try:
            parcel = parcel_service.create_parcel(db, form)
        except parcel_service.ParcelError as exc:
            errors = exc.errors or {"form": str(exc)}
        else:
            flash(f"Parcel {parcel['tracking_number']} registered for "
                  f"{parcel['recipient_name']}.", "success")
            return redirect(url_for("parcels.parcel_details",
                                    tracking_number=parcel["tracking_number"]))

    return render_template("register_parcel.html", locations=locations, form=form,
                           errors=errors, active_page="parcels")


@parcel_bp.route("/parcels/<tracking_number>")
def parcel_details(tracking_number):
    db = get_db()
    parcel = parcel_service.get_parcel(db, tracking_number)
    if parcel is None:
        abort(404)

    scans = parcel_service.parcel_scans(db, parcel["id"])
    locations = parcel_service.list_locations(db)

    return render_template(
        "parcel_details.html",
        parcel=parcel,
        scans=scans,
        locations=locations,
        first_arrival=scans[0] if scans else None,
        latest_arrival=scans[-1] if scans else None,
        distinct_checkpoints=len({scan["location_id"] for scan in scans
                                  if scan["location_id"] is not None}),
        active_page="parcels",
    )


@parcel_bp.route("/parcels/<tracking_number>/scan", methods=["POST"])
def record_scan_form(tracking_number):
    """Record a checkpoint arrival from the web console (handy without hardware)."""
    db = get_db()
    parcel = parcel_service.get_parcel(db, tracking_number)
    if parcel is None:
        abort(404)

    location_code = (request.form.get("location_code") or "").strip() or None
    try:
        result = scan_service.record_scan(
            db, tag_uid=parcel["tag_uid"], device_id="web-console",
            location_code=location_code,
        )
    except scan_service.ScanError as exc:
        flash(str(exc), "error")
    else:
        flash(f"Arrival recorded at {result['scan']['location_name'] or 'an unknown checkpoint'}.",
              "success")

    return redirect(url_for("parcels.parcel_details", tracking_number=tracking_number))


@parcel_bp.route("/parcels/<tracking_number>/delete", methods=["POST"])
def delete_parcel_form(tracking_number):
    if parcel_service.delete_parcel(get_db(), tracking_number):
        flash(f"Parcel {tracking_number} and its arrival history were deleted.", "success")
    else:
        flash(f"Parcel {tracking_number} was not found.", "error")
    return redirect(url_for("parcels.parcels_page"))


@parcel_bp.route("/parcels/bulk-delete", methods=["POST"])
def bulk_delete_parcels():
    """Remove every parcel whose checkbox was ticked on the list page."""
    db = get_db()
    tracking_numbers = request.form.getlist("tracking_numbers")
    deleted = sum(1 for number in tracking_numbers if parcel_service.delete_parcel(db, number))

    if deleted:
        flash(f"Deleted {deleted} parcel{'s' if deleted != 1 else ''} and their arrival history.",
              "success")
    else:
        flash("No parcels were selected.", "error")

    search = (request.form.get("search") or "").strip()
    awaiting = request.form.get("awaiting") == "1"
    return redirect(url_for("parcels.parcels_page", search=search,
                            awaiting="1" if awaiting else None))


# ---------------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------------

@parcel_bp.route("/api/parcels", methods=["GET", "POST"])
def api_parcels():
    db = get_db()

    if request.method == "GET":
        search = (request.args.get("search") or "").strip() or None
        awaiting = request.args.get("awaiting") == "1"
        per_page = max(1, min(_int_arg("per_page", current_app.config["PER_PAGE_DEFAULT"]),
                              current_app.config["PER_PAGE_MAX"]))
        return jsonify(parcel_service.list_parcels(
            db, search=search, awaiting_first_scan=awaiting,
            page=max(_int_arg("page", 1), 1), per_page=per_page,
        ))

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_json",
                        "message": "Request body must be a JSON object."}), 400
    try:
        parcel = parcel_service.create_parcel(db, payload)
    except parcel_service.DuplicateParcelError as exc:
        return jsonify({"error": "duplicate_tag", "message": str(exc),
                        "errors": exc.errors}), 409
    except parcel_service.ParcelError as exc:
        return jsonify({"error": "validation_error", "message": str(exc),
                        "errors": exc.errors}), 400
    return jsonify({"parcel": parcel}), 201


@parcel_bp.route("/api/parcels/<tracking_number>", methods=["GET", "PATCH", "PUT", "DELETE"])
def api_parcel(tracking_number):
    db = get_db()
    parcel = parcel_service.get_parcel(db, tracking_number)
    if parcel is None:
        return jsonify({"error": "not_found",
                        "message": f"No parcel with tracking number {tracking_number}."}), 404

    if request.method == "GET":
        return jsonify({"parcel": parcel, "scans": parcel_service.parcel_scans(db, parcel["id"])})

    if request.method == "DELETE":
        parcel_service.delete_parcel(db, tracking_number)
        return "", 204

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_json",
                        "message": "Request body must be a JSON object."}), 400
    try:
        updated = parcel_service.update_parcel(db, tracking_number, payload)
    except parcel_service.ParcelError as exc:
        return jsonify({"error": "validation_error", "message": str(exc),
                        "errors": exc.errors}), 400
    return jsonify({"parcel": updated})
