"""Schema, constraints and service-level persistence tests."""
import pytest

from backend.database import query_one
from backend.services import parcel_service
from backend.services.scan_service import record_scan


def _create(db, **overrides):
    payload = {
        "tag_uid": "04A3B2C1",
        "recipient_name": "Test Recipient",
        "destination": "Test Destination",
    }
    payload.update(overrides)
    return parcel_service.create_parcel(db, payload)


def test_init_creates_expected_tables(db):
    from backend.database import query_all

    tables = {row["name"] for row in
              query_all(db, "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"locations", "parcels", "scans"} <= tables


def test_default_checkpoints_are_seeded(db):
    locations = parcel_service.list_locations(db)
    codes = {location["code"] for location in locations}
    assert {"ORG-01", "MYS-HUB", "BLR-SC", "HYD-HUB", "OFD-01", "DLV-01"} <= codes


def test_created_parcel_starts_with_no_arrivals(db):
    parcel = _create(db)
    assert parcel["tracking_number"].startswith("RPT-")
    assert parcel["tag_uid"] == "04A3B2C1"
    assert parcel["origin_location_code"] == "ORG-01"
    assert parcel["scan_count"] == 0
    assert parcel["last_checkpoint_name"] is None
    assert parcel["last_scan_at"] is None


def test_tracking_numbers_are_unique(db):
    first = _create(db, tag_uid="04A3B2C1")
    second = _create(db, tag_uid="04A3B2C2")
    assert first["tracking_number"] != second["tracking_number"]


def test_tag_uid_is_normalised_to_canonical_hex(db):
    parcel = _create(db, tag_uid="a3:b4:c5:d6")
    assert parcel["tag_uid"] == "A3B4C5D6"


def test_duplicate_tag_rejected(db):
    _create(db, tag_uid="04A3B2C1")
    with pytest.raises(parcel_service.DuplicateParcelError):
        _create(db, tag_uid="04:a3:b2:c1")


def test_invalid_tag_rejected(db):
    with pytest.raises(parcel_service.ParcelError):
        _create(db, tag_uid="not-a-uid")


def test_missing_required_fields_reported_per_field(db):
    with pytest.raises(parcel_service.ParcelError) as excinfo:
        parcel_service.create_parcel(db, {"tag_uid": "04A3B2C1"})
    assert "recipient_name" in excinfo.value.errors
    assert "destination" in excinfo.value.errors


def test_deleting_parcel_cascades_to_scans(db):
    parcel = _create(db)
    record_scan(db, tag_uid=parcel["tag_uid"], device_id="test", location_code="MYS-HUB")
    assert query_one(db, "SELECT COUNT(*) AS n FROM scans")["n"] == 1

    assert parcel_service.delete_parcel(db, parcel["tracking_number"]) is True
    assert query_one(db, "SELECT COUNT(*) AS n FROM scans")["n"] == 0


def test_update_parcel_changes_allowed_fields_only(db):
    parcel = _create(db)
    updated = parcel_service.update_parcel(
        db, parcel["tracking_number"],
        {"recipient_name": "Renamed Person", "notes": "Updated",
         "tag_uid": "FFFFFFFF", "tracking_number": "HACKED"},
    )
    assert updated["recipient_name"] == "Renamed Person"
    assert updated["notes"] == "Updated"
    assert updated["tag_uid"] == parcel["tag_uid"]       # identity is immutable
    assert updated["tracking_number"] == parcel["tracking_number"]


def test_update_unknown_parcel_returns_none(db):
    assert parcel_service.update_parcel(db, "RPT-00000000-NOPE", {"notes": "x"}) is None


def test_scans_reflected_on_parcel(db):
    parcel = _create(db)
    record_scan(db, tag_uid=parcel["tag_uid"], device_id="test", location_code="MYS-HUB")
    refreshed = parcel_service.get_parcel(db, parcel["tracking_number"])
    assert refreshed["scan_count"] == 1
    assert refreshed["last_checkpoint_code"] == "MYS-HUB"
    assert refreshed["last_checkpoint_name"] == "Mysuru Distribution Hub"
    assert refreshed["last_scan_at"] is not None


def test_latest_checkpoint_wins(db):
    parcel = _create(db)
    record_scan(db, tag_uid=parcel["tag_uid"], device_id="test", location_code="MYS-HUB")
    record_scan(db, tag_uid=parcel["tag_uid"], device_id="test", location_code="BLR-SC")
    refreshed = parcel_service.get_parcel(db, parcel["tracking_number"])
    assert refreshed["scan_count"] == 2
    assert refreshed["last_checkpoint_code"] == "BLR-SC"


def test_awaiting_first_scan_filter(db):
    scanned = _create(db, tag_uid="04A3B2C1")
    _create(db, tag_uid="04A3B2C2")
    record_scan(db, tag_uid=scanned["tag_uid"], device_id="test", location_code="MYS-HUB")

    awaiting = parcel_service.list_parcels(db, awaiting_first_scan=True)
    assert awaiting["total"] == 1
    assert awaiting["items"][0]["tag_uid"] == "04A3B2C2"
