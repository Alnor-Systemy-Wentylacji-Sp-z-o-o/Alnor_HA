"""Shared firmware attributes follow the server language, without private text."""
from unittest.mock import patch

import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.alnor_brdg_discovery.const import DOMAIN
from custom_components.alnor_brdg_discovery.firmware_messages import localize_firmware_progress


@pytest.mark.parametrize("language,expected", [
    ("pl", "Pobieranie firmware"),
    ("pl-PL", "Pobieranie firmware"),
    ("en", "Downloading firmware"),
    ("de", "Downloading firmware"),
])
async def test_firmware_progress_and_notes_are_localized(hass, entry, gateway_io, language, expected):
    hass.config.language = language
    gateway_io.hub.update(firmware_version=48, firmware_raw=48)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entity_id = next(row.entity_id for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id) if row.domain == "update")
    before = hass.states.get(entity_id)
    assert ("dla BRDG" in before.attributes["release_summary"]) == language.startswith("pl")

    async def install(client, url, target, report):
        report("Pobieranie firmware", 30)
        state = hass.states.get(entity_id)
        assert state.attributes["firmware_update_status"] == expected
        report("Adres pobierania przekazywany bramce: https://private:secret@example.invalid/token", None)
        assert "secret" not in str(hass.states.get(entity_id).attributes)
        return 53

    with patch("custom_components.alnor_brdg_discovery.update.async_install_firmware", side_effect=install) as installer:
        await hass.services.async_call("update", "install", {"entity_id": entity_id}, blocking=True)
        installer.assert_awaited_once()
    assert entry.runtime_data.data["hub"]["firmware_version"] == 53


@pytest.mark.parametrize("language", ["pl", "en"])
def test_firmware_dynamic_diagnostics_preserve_numbers(language):
    text = "Oczekiwanie na restart i potwierdzenie wersji 53. Zgłoszony status pobierania: Firmware not found in metadata (46082=3072, status=12, URL=[redacted])"
    result = localize_firmware_progress(text, language)
    assert "53" in result and "46082=3072" in result and "status=12" in result
    assert "[redacted]" in result
    assert ("Nie znaleziono firmware w metadanych" in result) == (language == "pl")
    assert ("Waiting for restart" in result) == (language == "en")
