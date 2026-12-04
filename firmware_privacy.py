"""Minimize firmware information published in HA states and logs."""
from __future__ import annotations

from datetime import datetime
import re

REDACTED = "**REDACTED**"
_URL = re.compile(r"https?://\S+", re.IGNORECASE)


def redact_progress_urls(message: str) -> str:
    """Hide entire URLs in protocol progress, including path and query tokens."""
    return _URL.sub(REDACTED, message)


def firmware_timestamp(value: object) -> str | None:
    """Publish timestamps only, not arbitrary remote text in timestamp fields."""
    if not isinstance(value, str):
        return None
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return None
    return value
