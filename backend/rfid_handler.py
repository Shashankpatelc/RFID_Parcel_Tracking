"""RFID tag UID helpers.

UIDs reach the backend in many shapes — raw byte arrays from firmware,
``"0xA3 0xB4"``, ``"a3:b4:c5:d6"`` … Everything downstream works with the
canonical form: **uppercase hex, no separators** (e.g. ``A3B4C5D6``).
"""
from __future__ import annotations

import re
import secrets

_HEX = re.compile(r"^[0-9A-F]+$")


def normalize_uid(raw) -> str:
    """Canonicalise any UID representation to uppercase hex without separators."""
    if raw is None:
        return ""
    if isinstance(raw, (bytes, bytearray)):
        return "".join(f"{byte:02X}" for byte in raw)
    text = str(raw).strip().upper()
    text = text.replace("0X", "")
    return re.sub(r"[^0-9A-F]", "", text)


def is_valid_uid(raw) -> bool:
    """True for 2–10 byte hex UIDs (even number of hex characters)."""
    uid = normalize_uid(raw)
    return bool(_HEX.match(uid)) and 4 <= len(uid) <= 20 and len(uid) % 2 == 0


def format_uid(raw, separator=":") -> str:
    """Pretty-print a UID for humans, e.g. ``04:A3:B2:C1``."""
    uid = normalize_uid(raw)
    if not uid:
        return "—"
    return separator.join(uid[i:i + 2] for i in range(0, len(uid), 2))


def uid_from_bytes(uid_bytes) -> str:
    """Convert the byte array reported by an MFRC522 reader to canonical hex."""
    return "".join(f"{byte:02X}" for byte in uid_bytes)


def random_uid(num_bytes: int = 4) -> str:
    """Generate a random canonical UID (used by tests and demos)."""
    return secrets.token_hex(num_bytes).upper()
