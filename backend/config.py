"""Application configuration.

Every setting can be overridden with an environment variable, which keeps the
defaults sensible for local development while allowing production tweaks
without code changes.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATABASE_DIR = BASE_DIR / "database"


class Config:
    """Default configuration (overridable via environment variables)."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret-key")

    # SQLite database file. Tests point this at a temporary file.
    DATABASE = os.environ.get("RFID_DATABASE", str(DATABASE_DIR / "tracking.db"))

    # Optional shared secret that scanner devices must send in the
    # `X-API-Key` header. Leave unset to accept scans from any device.
    SCANNER_API_KEY = os.environ.get("SCANNER_API_KEY") or None

    # A parcel with no scan for this many hours is flagged as stale.
    STALE_AFTER_HOURS = int(os.environ.get("STALE_AFTER_HOURS", "48"))

    # Pagination defaults for the parcel list / API.
    PER_PAGE_DEFAULT = int(os.environ.get("PER_PAGE_DEFAULT", "20"))
    PER_PAGE_MAX = 100

    # Scanner payloads are tiny JSON documents; 1 MB is plenty.
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024
