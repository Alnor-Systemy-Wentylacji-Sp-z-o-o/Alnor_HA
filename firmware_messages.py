"""Localize firmware progress at the HA boundary, after URL redaction.

pyalnor's callback remains unchanged for existing callers. Shared update entity
attributes use HA's server language; browser-specific messages use its locale.
"""

PAIRS = (
    ("Przygotowanie aktualizacji", "Preparing update"),
    ("Sprawdzanie modelu i wersji", "Checking model and version"),
    ("Adres pobierania przekazywany bramce", "Download address sent to gateway"),
    ("Zapis adresu firmware", "Writing firmware address"),
    ("Kontrola zapisanego adresu", "Verifying written address"),
    ("Uruchamianie aktualizacji", "Starting update"),
    ("Brak potwierdzenia polecenia; sprawdzanie wersji bramki", "Command not acknowledged; checking gateway version"),
    ("Aktualizacja zakończona", "Update completed"),
    ("Oczekiwanie na ponowne połączenie z bramką", "Waiting for gateway reconnection"),
    ("Oczekiwanie na restart i potwierdzenie wersji", "Waiting for restart and confirmation of version"),
    ("Zgłoszony status pobierania", "Reported download status"),
    ("Pobieranie firmware", "Downloading firmware"),
    ("Pobrano firmware; oczekiwanie na instalację i restart", "Firmware downloaded; waiting for installation and restart"),
    ("Oczekiwanie na potwierdzenie aktualizacji", "Waiting for update confirmation"),
    ("Nie potwierdzono poprawnego zakończenia aktualizacji firmware", "Successful firmware installation was not confirmed"),
    ("Nie znaleziono firmware w metadanych", "Firmware not found in metadata"),
    ("Nie znaleziono firmware", "Firmware not found"),
    ("Pobieranie nieudane: sprawdź dostęp bramki do Internetu i adres URL", "Download failed: check gateway Internet access and URL"),
    ("Nie znaleziono metadanych", "Metadata not found"),
    ("Nieprawidłowe metadane", "Invalid metadata"),
    ("Niezgodna suma kontrolna firmware", "Firmware checksum mismatch"),
    ("rejestrów", "registers"),
)


def localize_firmware_progress(status: str, language: str) -> str:
    """Normalize known callback phrases without changing numeric diagnostics."""
    for polish, english in PAIRS:
        status = status.replace(polish, english)
    if str(language).lower().replace("_", "-").split("-")[0] == "pl":
        # Longer phrases must precede substrings such as "Firmware not found".
        for polish, english in sorted(PAIRS, key=lambda pair: -len(pair[1])):
            status = status.replace(english, polish)
    return status


def firmware_summary(language: str) -> str:
    """Return only approved built-in release notes, never remote free text."""
    if str(language).lower().replace("_", "-").split("-")[0] == "pl":
        return "Firmware 53 dla BRDG-02EM23. Aktualizacja przez Ethernet. Bramka pobierze firmware i uruchomi się ponownie."
    return "Firmware 53 for BRDG-02EM23. Update over Ethernet. The gateway will download the firmware and restart."
