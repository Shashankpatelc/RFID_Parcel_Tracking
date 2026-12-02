"""Demo dataset used by ``flask seed-demo``.

Creates a realistic mix of parcels — registered, in transit (including one
stale shipment), out for delivery and delivered — with scan histories spread
over the last week so the dashboard charts have something to show. Re-running
the command refreshes the same demo parcels in place.
"""
from __future__ import annotations

from datetime import timedelta

from backend.database import execute
from backend.services.parcel_service import create_parcel, get_parcel_by_tag
from backend.services.scan_service import record_scan
from backend.utils import to_db_timestamp, utc_now

_DEVICE_BY_LOCATION = {
    "ORG-01": "ESP32-ORG-01",
    "MYS-HUB": "ESP32-HUB-01",
    "BLR-SC": "ESP32-SC-02",
    "HYD-HUB": "ESP32-HUB-03",
    "OFD-01": "ESP32-OFD-01",
    "DLV-01": "ESP32-DLV-01",
}

# Each journey is a list of (location_code, hours_ago) tuples, oldest first.
DEMO_PARCELS = [
    {
        "tag_uid": "04A1B2C3",
        "recipient_name": "Ananya Rao",
        "recipient_phone": "+91 98450 11223",
        "destination": "Indiranagar, Bengaluru 560038",
        "notes": "Fragile — keep upright.",
        "created_hours_ago": 72,
        "journey": [("ORG-01", 70), ("MYS-HUB", 60), ("BLR-SC", 30), ("OFD-01", 4)],
    },
    {
        "tag_uid": "04D5E6F7",
        "recipient_name": "Rahul Mehta",
        "recipient_phone": "+91 98200 44556",
        "destination": "Bandra West, Mumbai 400050",
        "created_hours_ago": 124,
        "journey": [("ORG-01", 120), ("MYS-HUB", 110), ("BLR-SC", 96), ("HYD-HUB", 78)],
    },
    {
        "tag_uid": "04A9B0C1",
        "recipient_name": "Priya Nair",
        "recipient_phone": "+91 98470 77889",
        "destination": "Kakkanad, Kochi 682030",
        "created_hours_ago": 54,
        "journey": [("ORG-01", 52), ("MYS-HUB", 47), ("BLR-SC", 26), ("DLV-01", 10)],
    },
    {
        "tag_uid": "04E3F4A5",
        "recipient_name": "Vikram Singh",
        "recipient_phone": "+91 98110 33445",
        "destination": "Hauz Khas, New Delhi 110016",
        "notes": "Signature required on delivery.",
        "created_hours_ago": 28,
        "journey": [("ORG-01", 26), ("MYS-HUB", 20), ("BLR-SC", 12), ("HYD-HUB", 2)],
    },
    {
        "tag_uid": "04C7D8E9",
        "recipient_name": "Sneha Iyer",
        "recipient_phone": "+91 94440 55667",
        "destination": "Adyar, Chennai 600020",
        "created_hours_ago": 10,
        "journey": [("ORG-01", 9), ("MYS-HUB", 3)],
    },
    {
        "tag_uid": "0411A2B3",
        "recipient_name": "Arjun Reddy",
        "recipient_phone": "+91 99490 66778",
        "destination": "Jubilee Hills, Hyderabad 500033",
        "created_hours_ago": 6,
        "journey": [("ORG-01", 5)],
    },
    {
        "tag_uid": "0422C3D4",
        "recipient_name": "Meera Krishnan",
        "recipient_phone": "+91 98220 77889",
        "destination": "Kothrud, Pune 411038",
        "created_hours_ago": 2,
        "journey": [],
    },
    {
        "tag_uid": "0433D4E5",
        "recipient_name": "Karan Shah",
        "recipient_phone": "+91 98250 88990",
        "destination": "Satellite, Ahmedabad 380015",
        "created_hours_ago": 98,
        "journey": [("ORG-01", 96), ("MYS-HUB", 88), ("BLR-SC", 60), ("HYD-HUB", 34),
                    ("DLV-01", 20)],
    },
    {
        "tag_uid": "0444E5F6",
        "recipient_name": "Divya Menon",
        "recipient_phone": "+91 98450 99001",
        "destination": "Kadri, Mangaluru 575002",
        "created_hours_ago": 46,
        "journey": [("ORG-01", 44), ("MYS-HUB", 40), ("OFD-01", 31), ("DLV-01", 30)],
    },
    {
        "tag_uid": "0455F607",
        "recipient_name": "Sanjay Gupta",
        "recipient_phone": "+91 94140 22334",
        "destination": "Malviya Nagar, Jaipur 302017",
        "notes": "Contains lithium battery — do not fly.",
        "created_hours_ago": 20,
        "journey": [("ORG-01", 18), ("MYS-HUB", 14), ("BLR-SC", 6)],
    },
]


def seed_demo(conn) -> dict:
    """Insert (or refresh) the demo parcels and their scan histories."""
    summary = {"parcels_created": 0, "parcels_refreshed": 0, "scans_recorded": 0}
    now = utc_now()

    for index, spec in enumerate(DEMO_PARCELS):
        parcel = get_parcel_by_tag(conn, spec["tag_uid"])
        if parcel is None:
            parcel = create_parcel(conn, {
                "tag_uid": spec["tag_uid"],
                "recipient_name": spec["recipient_name"],
                "recipient_phone": spec["recipient_phone"],
                "destination": spec["destination"],
                "origin_location_code": "ORG-01",
                "notes": spec.get("notes", ""),
            })
            summary["parcels_created"] += 1
        else:
            execute(conn, "DELETE FROM scans WHERE parcel_id = ?", (parcel["id"],))
            summary["parcels_refreshed"] += 1

        created_at = to_db_timestamp(now - timedelta(hours=spec.get("created_hours_ago", 24)))
        execute(conn, "UPDATE parcels SET status = 'registered', created_at = ?, updated_at = ? "
                      "WHERE id = ?", (created_at, created_at, parcel["id"]))

        for step, (location_code, hours_ago) in enumerate(spec["journey"]):
            record_scan(
                conn,
                tag_uid=spec["tag_uid"],
                device_id=_DEVICE_BY_LOCATION.get(location_code, "ESP32-GENERIC"),
                location_code=location_code,
                rssi=-52 - (step % 5) * 4 - (index % 3),
                scanned_at=to_db_timestamp(now - timedelta(hours=hours_ago)),
            )
            summary["scans_recorded"] += 1

    return summary
