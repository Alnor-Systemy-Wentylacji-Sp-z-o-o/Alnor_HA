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


MODE_OFF = 0

MODE_AWAY = 1

MODE_LOW = 2

MODE_MEDIUM = 3

MODE_HIGH = 4

MODE_AUTO = 5

MODE_BOOST = 7


MODE_TO_VALUE = {
    "off": 0,
    "away": 1,
    "low": 2,
    "medium": 3,
    "high": 4,
    "auto": 5,
    "boost": 7,
}

VALUE_TO_MODE = {value: mode for mode, value in MODE_TO_VALUE.items()}

BYPASS_TO_VALUE = {
    "closed": 0,
    "open": 100,
    "auto": 255,
}

VALUE_TO_BYPASS = {value: mode for mode, value in BYPASS_TO_VALUE.items()}


MODE_STATES = {
    0: "off",
    1: "low",
    2: "medium",
    3: "high",
    11: "low_temporary",
    12: "medium_temporary",
    13: "high_temporary",
    21: "away",
    23: "boost",
    24: "auto",
}

ERROR_STATES = {
    0: "none",
    1: "unspecified",
    2: "emergency_stop",
    3: "supply_fan",
    4: "sensor_x22",
    5: "sensor_x23",
    6: "sensor_x21",
    7: "sensor_x20",
    8: "fan_2",
    254: "binding_active",
    255: "identify_active",
}

BINDING_STATES = {
    0: "idle",
    1: "outgoing_waiting",
    2: "outgoing_success",
    3: "incoming_waiting",
    4: "incoming_success",
    100: "no_response",
    101: "incompatible",
    102: "device_list_full",
    103: "invalid_uid",
    104: "failed_104",
    105: "failed_105",
    200: "aborted",
    201: "failed_201",
}
