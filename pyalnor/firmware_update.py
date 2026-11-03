"""BRDG Ethernet self-update protocol (Remote Access rev. 22, pp. 59–61)."""

from __future__ import annotations

import asyncio
import time

from .const import BRDG_PRODUCT_ID, BRDG_UNIT_ID
from .modbus_client import AlnorModbusError

DOWNLOAD_ERRORS = {
    3: "Nie znaleziono firmware",
    4: "Błąd pobierania: sprawdź dostęp bramki do Internetu i adres URL",
    10: "Nie znaleziono metadanych",
    11: "Nieprawidłowe metadane",
    12: "Nie znaleziono firmware w metadanych",
    13: "Niezgodna suma kontrolna firmware",
}


def encode_firmware_url(url: str) -> list[int]:
    """Encode the NUL-terminated HTTP URL, first character in the high byte."""
    if not url.startswith("http://"):
        raise ValueError("Bramka wymaga adresu HTTP")
    data = url.encode("ascii")
    if b"\0" in data or len(data) > 161:
        raise ValueError("Nieprawidłowa długość adresu firmware")
    # The documented range is capacity, not a required write length. Include
    # the terminator even when the URL ends exactly on a register boundary.
    # Avoid touching unused trailing registers on older gateway firmware.
    data += b"\0"
    if len(data) % 2:
        data += b"\0"
    return [int.from_bytes(data[i:i + 2], "big") for i in range(0, len(data), 2)]


async def async_install_firmware(get_client, url, target, report, *, timeout=300):
    """Start once and confirm installation from 40004, tolerating reboot gaps."""
    words = encode_firmware_url(url)
    report("Sprawdzanie modelu i wersji: FC03, 40002–40004", None)
    current = await get_client().read_batch([
        ("product", BRDG_UNIT_ID, 40002, 2),
        ("version", BRDG_UNIT_ID, 40004, 1),
    ])
    product = current["product"][0] | current["product"][1] << 16
    if product != BRDG_PRODUCT_ID:
        raise ValueError("Aktualizacja jest przeznaczona wyłącznie dla BRDG-02EM23")
    if current["version"][0] & 0xFF >= target:
        raise ValueError("Bramka ma już tę lub nowszą wersję firmware")
    report(f"Adres pobierania przekazywany bramce: {url}", None)
    url_end = 46000 + len(words)
    report(f"Zapis adresu firmware: FC16, 46001–{url_end} ({len(words)} rejestrów)", None)
    await get_client().write_registers(BRDG_UNIT_ID, 46001, words)
    report(f"Kontrola zapisanego adresu: FC03, 46001–{url_end}", None)
    check = await get_client().read_batch([("url", BRDG_UNIT_ID, 46001, len(words))])
    if check["url"] != words:
        raise ValueError("Bramka nie potwierdziła zapisu adresu firmware")
    report("Uruchamianie aktualizacji: FC06, 46000 = 1", None)
    try:
        # Never retry this command: a lost reply may mean the reboot started.
        await get_client().write_register(BRDG_UNIT_ID, 46000, 1)
    except AlnorModbusError as err:
        if getattr(err, "exception_code", None) is not None:
            raise
        report("Brak potwierdzenia polecenia; sprawdzanie wersji bramki", None)
    deadline = time.monotonic() + timeout
    last_download_error = None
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
            if getattr(err, "exception_code", None) is not None:
                raise
            report("Oczekiwanie na ponowne połączenie z bramką", None)
            continue
        status, progress = divmod(state["status"][0], 256)
        if status in DOWNLOAD_ERRORS:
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
    message = "Nie potwierdzono wersji firmware w ciągu 5 minut. Sprawdź bramkę przed ponowieniem aktualizacji"
    if last_download_error:
        message += f". Ostatni zgłoszony błąd pobierania: {last_download_error}"
    raise ValueError(message)
