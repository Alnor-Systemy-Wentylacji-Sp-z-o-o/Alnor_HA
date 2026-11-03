"""Home Assistant session adapter and approved firmware release metadata."""
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .pyalnor.firmware_manifest import (
    FirmwareManifestError,
    FirmwareRelease,
    async_fetch_firmware_manifest as _fetch_firmware_manifest,
    parse_firmware_manifest,
    validate_manifest_url,
)

BUILTIN_BRDG_RELEASE = FirmwareRelease(
    latest_version=53,
    release_url="http://su-cloud-production-fw.storage.googleapis.com/0001c848/53/firmware.bin",
    release_summary="Firmware 53 dla BRDG-02EM23. Aktualizacja przez Ethernet. Bramka pobierze firmware i uruchomi się ponownie.",
)

BUILTIN_BRDG_DOWNLOAD_URL = "http://su-cloud-production-fw.storage.googleapis.com/0001c848/53"


async def async_fetch_firmware_manifest(hass: HomeAssistant, url: str) -> FirmwareRelease:
    """Use HA's shared HTTP session; fetching and parsing belong to pyalnor."""
    return await _fetch_firmware_manifest(async_get_clientsession(hass), url)
