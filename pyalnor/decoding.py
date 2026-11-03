"""Shared decoding of BRDG register values."""


def decode_firmware_version(raw: int) -> dict[str, int]:
    """Decode register 40004 into the established snapshot fields."""
    return {
        'firmware_raw': raw,
        'firmware_version': raw & 0xFF,
        'firmware_feature_version': (raw >> 8) & 0xFF,
    }
