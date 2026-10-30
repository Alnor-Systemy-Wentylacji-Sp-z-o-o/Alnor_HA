"""Translate VMD actual modes to the requested-mode vocabulary."""

ACTUAL_TO_REQUESTED = {
    0: 0, 1: 2, 2: 3, 3: 4,
    11: 2, 12: 3, 13: 4,
    21: 1, 23: 7, 24: 5,
}


def effective_mode(device: dict) -> int | None:
    """Prefer actual 41000; 41500 is a gateway cache, not device feedback."""
    actual = device.get("actual_mode")
    if actual in ACTUAL_TO_REQUESTED:
        return ACTUAL_TO_REQUESTED[actual]
    requested = device.get("requested_mode")
    return requested if requested in (0, 1, 2, 3, 4, 5, 7) else None


def mode_confirmed(device: dict, expected: int) -> bool:
    """Only device feedback confirms an ordinary command, never gateway cache."""
    actual = device.get("actual_mode")
    return actual not in (11, 12, 13) and ACTUAL_TO_REQUESTED.get(actual) == expected
