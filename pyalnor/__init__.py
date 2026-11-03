"""Asynchronous Alnor BRDG protocol library, independent of Home Assistant."""

from .modbus_client import (
    AlnorModbusClient,
    AlnorModbusError,
    AlnorSettingVerificationError,
)
from .modbus_probe import probe_brdg
from .firmware_update import async_install_firmware, encode_firmware_url
from .modes import effective_mode, mode_confirmed
from .devices import AlnorDeviceApi

__all__ = [
    "AlnorModbusClient",
    "AlnorDeviceApi",
    "AlnorModbusError",
    "AlnorSettingVerificationError",
    "probe_brdg",
    "async_install_firmware",
    "encode_firmware_url",
    "effective_mode",
    "mode_confirmed",
]

from .exceptions import (
    AlnorError, AlnorValidationError, AlnorConnectionError, AlnorProtocolError,
    FirmwareManifestError, FirmwareUpdateError, FirmwareUpdateTimeout,
)
from .firmware_manifest import (
    FirmwareRelease, async_fetch_firmware_manifest, parse_firmware_manifest,
    validate_manifest_url,
)
from .decoding import decode_firmware_version
from .discovery import tcp_port_open

__all__ += [
    "AlnorError", "AlnorValidationError", "AlnorConnectionError", "AlnorProtocolError",
    "FirmwareManifestError", "FirmwareUpdateError", "FirmwareUpdateTimeout",
    "FirmwareRelease", "async_fetch_firmware_manifest", "parse_firmware_manifest",
    "validate_manifest_url", "decode_firmware_version", "tcp_port_open",
]
