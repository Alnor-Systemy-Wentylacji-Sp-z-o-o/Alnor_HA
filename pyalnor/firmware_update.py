"""BRDG Ethernet self-update protocol (Remote Access rev. 22, pp. 59–61)."""

from __future__ import annotations

import asyncio
import time

from .const import BRDG_PRODUCT_ID, BRDG_UNIT_ID
from collections.abc import Callable
from .modbus_client import AlnorModbusClient
from .exceptions import AlnorModbusError, AlnorValidationError, FirmwareUpdateError, FirmwareUpdateTimeout, AlnorProtocolError

DOWNLOAD_ERRORS = {
    3: "Firmware not found",
    4: "Download failed: check gateway Internet access and URL",
    10: "Metadata not found",
    11: "Invalid metadata",
    12: "Firmware not found in metadata",
    13: "Firmware checksum mismatch",
}


def encode_firmware_url(url: str) -> list[int]:
    """Encode the NUL-terminated HTTP URL, first character in the high byte."""
    if not url.startswith("http://"):
        raise AlnorValidationError("Gateway firmware URL must use HTTP")
    try:
        data = url.encode("ascii")
    except UnicodeEncodeError as err:
        raise AlnorValidationError("Firmware URL must contain ASCII characters only") from err
    if b"\0" in data or len(data) > 161:
        raise AlnorValidationError("Firmware URL must contain at most 161 ASCII bytes and no NUL")
    # The documented range is capacity, not a required write length. Include
    # the terminator even when the URL ends exactly on a register boundary.
    # Avoid touching unused trailing registers on older gateway firmware.
    data += b"\0"
    if len(data) % 2:
        data += b"\0"
    return [int.from_bytes(data[i:i + 2], "big") for i in range(0, len(data), 2)]


async def async_install_firmware(
    get_client: Callable[[], AlnorModbusClient], url: str, target: int,
    report: Callable[[str, int | None], None], *, timeout: float = 300,
) -> int:
    """Start once and confirm installation from 40004, tolerating reboot gaps."""
    if type(target) is not int or not 0 <= target <= 255:
        raise AlnorValidationError("Target firmware version must be an integer in range 0-255")
    if timeout < 0:
        raise AlnorValidationError("Firmware timeout must be non-negative")
    words = encode_firmware_url(url)
    report("Sprawdzanie modelu i wersji: FC03, 40002–40004", None)
    current = await get_client().read_batch([
        ("product", BRDG_UNIT_ID, 40002, 2),
        ("version", BRDG_UNIT_ID, 40004, 1),
    ])
    product = current["product"][0] | current["product"][1] << 16
    if product != BRDG_PRODUCT_ID:
        raise FirmwareUpdateError("Firmware update requires a BRDG-02EM23 gateway")
    if current["version"][0] & 0xFF >= target:
        raise FirmwareUpdateError("Gateway already has the target or a newer firmware version")
    report(f"Adres pobierania przekazywany bramce: {url}", None)
    url_end = 46000 + len(words)
    report(f"Zapis adresu firmware: FC16, 46001–{url_end} ({len(words)} rejestrów)", None)
    await get_client().write_registers(BRDG_UNIT_ID, 46001, words)
    report(f"Kontrola zapisanego adresu: FC03, 46001–{url_end}", None)
    check = await get_client().read_batch([("url", BRDG_UNIT_ID, 46001, len(words))])
    if check["url"] != words:
        raise FirmwareUpdateError("Gateway did not confirm the firmware URL write")
    report("Uruchamianie aktualizacji: FC06, 46000 = 1", None)
    try:
        # Never retry this command: a lost reply may mean the reboot started.
        await get_client().write_register(BRDG_UNIT_ID, 46000, 1)
    except AlnorModbusError as err:
        if isinstance(err, AlnorProtocolError) or getattr(err, "exception_code", None) is not None:
            raise
        report("Brak potwierdzenia polecenia; sprawdzanie wersji bramki", None)
    deadline = time.monotonic() + timeout
    last_download_error = None
    last_download_status = None
    while time.monotonic() < deadline:
        await asyncio.sleep(2)
        try:
            version = await get_client().read_batch([("version", BRDG_UNIT_ID, 40004, 1)])
            raw = version["version"][0]
            if raw & 0xFF == target:
                report("Aktualizacja zakończona", 100)
                return raw
            state = await get_client().read_batch([("status", BRDG_UNIT_ID, 46082, 1)])
        except AlnorModbusError as err:
            if isinstance(err, AlnorProtocolError) or getattr(err, "exception_code", None) is not None:
                raise
            report("Oczekiwanie na ponowne połączenie z bramką", None)
            continue
        status, progress = divmod(state["status"][0], 256)
        if status in DOWNLOAD_ERRORS:
            last_download_status = status
            # Firmware 48 can retain status 3 while a successful self-update
            # is already underway. Only the installed version confirms success;
            # retain the status for diagnostics if confirmation times out.
            last_download_error = (
                f"{DOWNLOAD_ERRORS[status]} (46082={state['status'][0]}, "
                f"status={status}, URL={url})"
            )
            report(
                f"Oczekiwanie na restart i potwierdzenie wersji {target}. "
                f"Zgłoszony status pobierania: {last_download_error}", None
            )
            continue
        if status == 1:
            report("Pobieranie firmware", min(progress, 100))
        elif status == 2:
            report("Pobrano firmware; oczekiwanie na instalację i restart", None)
        else:
            report("Oczekiwanie na potwierdzenie aktualizacji", None)
    message = f"Target firmware version {target} was not confirmed within {timeout:g} seconds; check the gateway before retrying"
    if last_download_error:
        message += f". Last reported download error: {last_download_error}"
    raise FirmwareUpdateTimeout(message, target_version=target, last_download_status=last_download_status)
