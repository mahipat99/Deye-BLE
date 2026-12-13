"""Small helpers with no Home Assistant dependency (unit-testable)."""

from __future__ import annotations

import re

_MAC_RE = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
# Loggers named AP_<serial>, or D followed by 9 serial characters.
_LOGGER_NAME_RE = re.compile(r"^(AP_.+|D[0-9A-Z]{9})$")


def is_logger_name(name: str) -> bool:
    """Return True if ``name`` looks like a Deye logger's Bluetooth name."""
    return bool(_LOGGER_NAME_RE.match(name.strip()))


def normalize_address(value: str) -> str | None:
    """Return an upper-case ``AA:BB:CC:DD:EE:FF`` address, or None if invalid.

    Accepts ``:`` or ``-`` separators and surrounding whitespace.
    """
    address = value.strip().upper().replace("-", ":")
    return address if _MAC_RE.match(address) else None


def backoff_delay(
    failures: int, after: int, base: float, maximum: float
) -> float:
    """Seconds to wait before retrying a block that keeps failing.

    No delay until ``after`` consecutive failures, then ``base`` seconds,
    doubling with each further failure up to ``maximum``.
    """
    if failures < after:
        return 0.0
    return float(min(base * 2 ** (failures - after), maximum))
