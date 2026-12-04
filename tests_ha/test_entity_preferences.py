"""Registry defaults apply once; subsequent reloads respect user preferences."""
from unittest.mock import patch

import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.alnor_brdg_discovery.const import PRODUCT_VMD_02RPS66_2


@pytest.mark.parametrize("disabled,hidden", [(False, False), (False, True), (True, False), (True, True)])
async def test_steering_defaults_and_user_preferences_survive_reloads(hass, entry, gateway_io, disabled, hidden):
    gateway_io.hub.update(uids=[2], reported_bound_count=1)
    gateway_io.identity.return_value = (0x008248CE, PRODUCT_VMD_02RPS66_2)
    api = "custom_components.alnor_brdg_discovery.pyalnor.devices.AlnorDeviceApi"
    with (
        patch(api + ".read_speed_settings", return_value={}),
        patch(api + ".read_percent_setting", return_value=90),
        patch(api + ".read_fan_steering_method", return_value=0) as steering,
    ):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        registry = er.async_get(hass)
        sensor = next(row for row in er.async_entries_for_config_entry(registry, entry.entry_id)
                      if row.unique_id.endswith("_fan_steering_method"))
        assert sensor.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert sensor.hidden_by is er.RegistryEntryHider.INTEGRATION
        assert steering.await_count >= 1  # Internal CF detection still runs.
        disabled_by = er.RegistryEntryDisabler.USER if disabled else None
        hidden_by = er.RegistryEntryHider.USER if hidden else None
        registry.async_update_entity(sensor.entity_id, disabled_by=disabled_by, hidden_by=hidden_by)
        await hass.async_block_till_done()
        for _ in range(2):
            assert await hass.config_entries.async_reload(entry.entry_id)
            await hass.async_block_till_done()
            row = registry.async_get(sensor.entity_id)
            assert row.disabled_by == disabled_by
            assert row.hidden_by == hidden_by
            assert row.unique_id == sensor.unique_id
