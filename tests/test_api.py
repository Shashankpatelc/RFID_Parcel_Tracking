"""End-to-end tests of the JSON API and the server-rendered pages."""
from backend.utils import to_db_timestamp


def _create_parcel(client, **overrides):
    payload = {
        "tag_uid": "04A3B2C1",
        "recipient_name": "Ananya Rao",
        "recipient_phone": "+91 98450 11223",
        "destination": "Indiranagar, Bengaluru 560038",
        "origin_location_code": "ORG-01",
    }
    payload.update(overrides)
    response = client.post("/api/parcels", json=payload)
    assert response.status_code == 201, response.get_data(as_text=True)
    return response.get_json()["parcel"]


def _scan(client, **overrides):
    payload = {
        "tag_uid": "04A3B2C1",
        "device_id": "ESP32-HUB-01",
        "location_code": "MYS-HUB",
        "rssi": -61,
    }
    payload.update(overrides)
    return client.post("/api/scans", json=payload)


# ---------------------------------------------------------------------------
# Parcel API
# ---------------------------------------------------------------------------

def test_create_parcel_via_api(client):
    parcel = _create_parcel(client, tag_uid="04:a3:b2:c1")
    assert parcel["tracking_number"].startswith("RPT-")
    assert parcel["tag_uid"] == "04A3B2C1"
    assert parcel["origin_location_code"] == "ORG-01"
    assert parcel["scan_count"] == 0


def test_create_parcel_validation_error(client):
    response = client.post("/api/parcels", json={"tag_uid": "04A3B2C1"})
    assert response.status_code == 400
    body = response.get_json()
    assert body["error"] == "validation_error"
    assert "recipient_name" in body["errors"]


def test_create_parcel_duplicate_tag(client):
    _create_parcel(client)
    response = client.post("/api/parcels", json={
        "tag_uid": "04A3B2C1", "recipient_name": "Someone Else", "destination": "Somewhere",
    })
    assert response.status_code == 409
    assert response.get_json()["error"] == "duplicate_tag"


def test_create_parcel_rejects_non_object_body(client):
    response = client.post("/api/parcels", data="not json", content_type="application/json")
    assert response.status_code == 400
    assert response.get_json()["error"] == "invalid_json"


def test_list_and_filter_parcels(client):
    first = _create_parcel(client, tag_uid="04A3B2C1", recipient_name="Ananya Rao")
    _create_parcel(client, tag_uid="04A3B2C2", recipient_name="Rahul Mehta")
    _scan(client, tag_uid=first["tag_uid"])

    assert client.get("/api/parcels").get_json()["total"] == 2

    assert client.get("/api/parcels?search=rahul").get_json()["total"] == 1
    # search accepts UIDs in any formatting
    assert client.get("/api/parcels?search=a3:b2:c2").get_json()["total"] == 1

    # awaiting-first-scan filter returns only the unscanned parcel
    awaiting = client.get("/api/parcels?awaiting=1").get_json()
    assert awaiting["total"] == 1
    assert awaiting["items"][0]["recipient_name"] == "Rahul Mehta"


def test_get_parcel_detail_with_scans(client):
    parcel = _create_parcel(client)
    _scan(client)
    body = client.get(f"/api/parcels/{parcel['tracking_number']}").get_json()
    assert body["parcel"]["tracking_number"] == parcel["tracking_number"]
    assert body["parcel"]["last_checkpoint_code"] == "MYS-HUB"
    assert len(body["scans"]) == 1
    assert body["scans"][0]["location_name"] == "Mysuru Distribution Hub"


def test_get_unknown_parcel_returns_404_json(client):
    response = client.get("/api/parcels/RPT-00000000-NOPE")
    assert response.status_code == 404
    assert response.get_json()["error"] == "not_found"


def test_patch_parcel(client):
    parcel = _create_parcel(client)
    response = client.patch(f"/api/parcels/{parcel['tracking_number']}",
                            json={"recipient_name": "Renamed", "notes": "Updated"})
    assert response.status_code == 200
    body = response.get_json()["parcel"]
    assert body["recipient_name"] == "Renamed"
    assert body["notes"] == "Updated"


def test_patch_parcel_rejects_bad_phone(client):
    parcel = _create_parcel(client)
    response = client.patch(f"/api/parcels/{parcel['tracking_number']}",
                            json={"recipient_phone": "not-a-phone"})
    assert response.status_code == 400
    assert response.get_json()["error"] == "validation_error"


def test_delete_parcel(client):
    parcel = _create_parcel(client)
    assert client.delete(f"/api/parcels/{parcel['tracking_number']}").status_code == 204
    assert client.get(f"/api/parcels/{parcel['tracking_number']}").status_code == 404


# ---------------------------------------------------------------------------
# Scan API — every read registers a checkpoint arrival
# ---------------------------------------------------------------------------

def test_record_scan_registers_arrival(client):
    parcel = _create_parcel(client)
    response = _scan(client)
    assert response.status_code == 201
    body = response.get_json()
    assert body["scan"]["location_code"] == "MYS-HUB"
    assert body["scan"]["device_id"] == "ESP32-HUB-01"
    assert body["parcel"]["scan_count"] == 1
    assert body["parcel"]["last_checkpoint_code"] == "MYS-HUB"

    detail = client.get(f"/api/parcels/{parcel['tracking_number']}").get_json()
    assert len(detail["scans"]) == 1


def test_multiple_scans_update_latest_checkpoint(client):
    _create_parcel(client)
    _scan(client, location_code="MYS-HUB")
    body = _scan(client, location_code="BLR-SC").get_json()
    assert body["parcel"]["scan_count"] == 2
    assert body["parcel"]["last_checkpoint_code"] == "BLR-SC"


def test_scan_unknown_tag_returns_404(client):
    response = _scan(client, tag_uid="DEADBEEF")
    assert response.status_code == 404
    assert response.get_json()["error"] == "unknown_tag"


def test_scan_unknown_location_returns_422(client):
    _create_parcel(client)
    response = _scan(client, location_code="NOPE-99")
    assert response.status_code == 422
    assert response.get_json()["error"] == "unknown_location"


def test_scan_invalid_tag_uid_returns_400(client):
    response = _scan(client, tag_uid="not-a-uid")
    assert response.status_code == 400
    assert response.get_json()["error"] == "invalid_tag_uid"


def test_scan_accepts_iso_timestamps(client):
    _create_parcel(client)
    response = _scan(client, scanned_at="2026-01-02T10:30:00+05:30")
    assert response.status_code == 201
    assert response.get_json()["scan"]["scanned_at"] == "2026-01-02 05:00:00"


def test_simulate_scan_by_tracking_number(client):
    parcel = _create_parcel(client, tag_uid="04A3B2C1")
    response = client.post("/api/scans/simulate", json={
        "tracking_number": parcel["tracking_number"], "location_code": "BLR-SC",
    })
    assert response.status_code == 201
    body = response.get_json()
    assert body["scan"]["device_id"] == "simulator"
    assert body["parcel"]["last_checkpoint_code"] == "BLR-SC"


def test_simulate_scan_requires_location(client):
    parcel = _create_parcel(client)
    response = client.post("/api/scans/simulate", json={"tracking_number": parcel["tracking_number"]})
    assert response.status_code == 400


def test_simulate_scan_unknown_parcel_returns_404(client):
    response = client.post("/api/scans/simulate",
                           json={"tracking_number": "RPT-00000000-NOPE", "location_code": "MYS-HUB"})
    assert response.status_code == 404


def test_recent_scans_endpoint(client):
    _create_parcel(client)
    _scan(client)
    _scan(client, location_code="BLR-SC")
    body = client.get("/api/scans?limit=5").get_json()
    assert len(body["scans"]) == 2
    # newest first
    assert body["scans"][0]["location_code"] == "BLR-SC"


def test_locations_endpoint(client):
    body = client.get("/api/locations").get_json()
    codes = {location["code"] for location in body["locations"]}
    assert "MYS-HUB" in codes


def test_scanner_api_key_enforced_when_configured(tmp_path):
    from backend.app import create_app

    secured = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "secured.db"),
        "SCANNER_API_KEY": "s3cret",
    })
    secured_client = secured.test_client()
    secured_client.post("/api/parcels", json={
        "tag_uid": "04A3B2C1", "recipient_name": "Ananya Rao", "destination": "Bengaluru",
    })

    payload = {"tag_uid": "04A3B2C1", "device_id": "ESP32", "location_code": "MYS-HUB"}
    assert secured_client.post("/api/scans", json=payload).status_code == 401
    response = secured_client.post("/api/scans", json=payload, headers={"X-API-Key": "s3cret"})
    assert response.status_code == 201


# ---------------------------------------------------------------------------
# Dashboard API
# ---------------------------------------------------------------------------

def test_dashboard_stats(client):
    _create_parcel(client, tag_uid="04A3B2C1")
    _create_parcel(client, tag_uid="04A3B2C2")
    _scan(client, tag_uid="04A3B2C1", location_code="MYS-HUB", scanned_at=to_db_timestamp())
    _scan(client, tag_uid="04A3B2C2", location_code="BLR-SC", scanned_at=to_db_timestamp())

    stats = client.get("/api/dashboard/stats").get_json()
    assert stats["total_parcels"] == 2
    assert stats["awaiting_first_scan"] == 0
    assert stats["checkpoints"] == 6
    assert stats["scans_today"] == 2
    assert stats["scans_total"] == 2
    assert len(stats["activity"]) == 7
    assert sum(day["count"] for day in stats["activity"]) == 2
    arrivals = {row["code"]: row["count"] for row in stats["arrivals_by_checkpoint"]}
    assert arrivals["MYS-HUB"] == 1
    assert arrivals["BLR-SC"] == 1
    assert arrivals["ORG-01"] == 0          # checkpoints with no arrivals are listed too
    assert len(stats["recent_scans"]) == 2


def test_dashboard_stats_counts_awaiting_parcels(client):
    _create_parcel(client, tag_uid="04A3B2C1")
    _create_parcel(client, tag_uid="04A3B2C2")
    _scan(client, tag_uid="04A3B2C1")

    stats = client.get("/api/dashboard/stats").get_json()
    assert stats["total_parcels"] == 2
    assert stats["awaiting_first_scan"] == 1


# ---------------------------------------------------------------------------
# Server-rendered pages
# ---------------------------------------------------------------------------

def test_dashboard_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Dashboard" in response.data
    assert b"Recent checkpoint arrivals" in response.data


def test_parcels_page_renders_with_results(client):
    _create_parcel(client, recipient_name="Ananya Rao")
    response = client.get("/parcels?search=ananya")
    assert response.status_code == 200
    assert b"Ananya Rao" in response.data


def test_parcels_page_awaiting_filter(client):
    scanned = _create_parcel(client, tag_uid="04A3B2C1", recipient_name="Ananya Rao")
    _create_parcel(client, tag_uid="04A3B2C2", recipient_name="Rahul Mehta")
    _scan(client, tag_uid=scanned["tag_uid"])

    response = client.get("/parcels?awaiting=1")
    assert response.status_code == 200
    assert b"Rahul Mehta" in response.data
    assert b"Ananya Rao" not in response.data


def test_register_parcel_page_renders(client):
    response = client.get("/parcels/new")
    assert response.status_code == 200
    assert b"Register parcel" in response.data


def test_register_parcel_via_web_form(client):
    response = client.post("/parcels/new", data={
        "tag_uid": "04:a3:b2:c1",
        "recipient_name": "Web User",
        "recipient_phone": "+91 90000 00000",
        "destination": "Jayanagar, Bengaluru",
        "origin_location_code": "ORG-01",
        "notes": "",
    })
    assert response.status_code == 302
    location = response.headers["Location"]
    assert location.startswith("/parcels/RPT-")

    detail = client.get(location)
    assert detail.status_code == 200
    assert b"Web User" in detail.data


def test_register_parcel_form_shows_validation_errors(client):
    response = client.post("/parcels/new", data={"tag_uid": "", "recipient_name": ""})
    assert response.status_code == 200
    assert b"Tag UID is required." in response.data
    assert b"Recipient name must be" in response.data


def test_parcel_detail_page_shows_timeline(client):
    parcel = _create_parcel(client)
    _scan(client, location_code="MYS-HUB")
    response = client.get(f"/parcels/{parcel['tracking_number']}")
    assert response.status_code == 200
    assert b"Mysuru Distribution Hub" in response.data
    assert b"Checkpoints reached" in response.data


def test_parcel_detail_404_renders_error_page(client):
    response = client.get("/parcels/RPT-00000000-NOPE")
    assert response.status_code == 404
    assert b"404" in response.data


def test_record_scan_via_web_form(client):
    parcel = _create_parcel(client)
    response = client.post(f"/parcels/{parcel['tracking_number']}/scan",
                           data={"location_code": "BLR-SC"})
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/parcels/{parcel['tracking_number']}")

    body = client.get(f"/api/parcels/{parcel['tracking_number']}").get_json()
    assert body["parcel"]["last_checkpoint_code"] == "BLR-SC"
    assert body["scans"][0]["device_id"] == "web-console"


def test_delete_parcel_via_web_form(client):
    parcel = _create_parcel(client)
    response = client.post(f"/parcels/{parcel['tracking_number']}/delete")
    assert response.status_code == 302
    assert client.get(f"/api/parcels/{parcel['tracking_number']}").status_code == 404


def test_parcels_list_offers_removal_controls(client):
    parcel = _create_parcel(client)
    html = client.get("/parcels").get_data(as_text=True)
    assert f"/parcels/{parcel['tracking_number']}/delete" in html   # per-row delete
    assert "/parcels/bulk-delete" in html                            # bulk delete form
    assert 'name="tracking_numbers"' in html                         # row checkboxes


def test_bulk_delete_parcels_via_web_form(client):
    first = _create_parcel(client, tag_uid="04A3B2C1")
    second = _create_parcel(client, tag_uid="04A3B2C2")
    third = _create_parcel(client, tag_uid="04A3B2C3")

    response = client.post("/parcels/bulk-delete", data={
        "tracking_numbers": [first["tracking_number"], second["tracking_number"]],
        "awaiting": "",
    })
    assert response.status_code == 302

    remaining = client.get("/api/parcels").get_json()
    assert remaining["total"] == 1
    assert remaining["items"][0]["tracking_number"] == third["tracking_number"]


def test_bulk_delete_without_selection_is_a_noop(client):
    parcel = _create_parcel(client)
    response = client.post("/parcels/bulk-delete", data={"awaiting": ""})
    assert response.status_code == 302
    assert client.get(f"/api/parcels/{parcel['tracking_number']}").status_code == 200


def test_bulk_delete_removes_scan_history_too(client):
    parcel = _create_parcel(client)
    _scan(client, tag_uid=parcel["tag_uid"])
    client.post("/parcels/bulk-delete", data={"tracking_numbers": [parcel["tracking_number"]]})
    stats = client.get("/api/dashboard/stats").get_json()
    assert stats["total_parcels"] == 0
    assert stats["scans_total"] == 0
