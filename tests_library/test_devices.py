"""Device maps and commands, with transport failures and no HA dependency."""
import asyncio
import struct
import unittest
from unittest.mock import AsyncMock, patch

from pyalnor import AlnorDeviceApi, AlnorModbusError, AlnorSettingVerificationError
from pyalnor.const import (
    PRODUCT_VMD_02RPS66, PRODUCT_VMD_02RPS66_2, PRODUCT_VMI_02MC02,
    PRODUCT_VMS_02C05, PRODUCT_VMS_02HB04,
)


def float_words(value):
    high, low = struct.unpack('>HH', struct.pack('>f', value))
    return [low, high]


class Transport:
    def __init__(self):
        self.registers = {}
        self.fail = set()
        self.reads = []
        self.writes = []
        self.setting_value = 100
        self.mismatch = False

    async def read_batch(self, requests):
        self.reads.extend(requests)
        result = {}
        for name, uid, register, count in requests:
            if (register, count) in self.fail:
                raise AlnorModbusError('Optional register unavailable')
            result[name] = self.registers[(register, count)]
        return result

    async def write_register(self, *args):
        self.writes.append(('single', *args))
        await asyncio.sleep(0)

    async def write_registers(self, uid, register, values):
        self.writes.append(('multiple', uid, register, values))

    async def write_setting_by_tag(self, uid, tag, low, high):
        self.writes.append(('tag', uid, tag, low, high))
        if not self.mismatch:
            self.setting_value = low

    async def read_setting_by_tag(self, *args, **kwargs):
        return [self.setting_value, 0, 0, 0, 200, 0, 1, 0, 15, 1]


class DeviceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = Transport()
        self.api = AlnorDeviceApi(lambda: self.client)

    async def test_hub_identity_and_uid_filtering(self):
        self.client.registers = {(40002, 2): [0xC848, 1], (40004, 1): [0x1235],
                                 (43900, 2): [4, 4], (43902, 4): [0, 2, 247, 255],
                                 (40000, 4): [0x1234, 0x5678, 0xC8A0, 1]}
        hub = await self.api.read_hub()
        self.assertEqual(hub['firmware_version'], 53)
        self.assertEqual(hub['firmware_feature_version'], 18)
        self.assertEqual(hub['uids'], [2, 247])
        self.assertEqual(await self.api.read_identity(2), (0x56781234, PRODUCT_VMD_02RPS66_2))
        self.client.registers[(40002, 2)] = [1, 0]
        with self.assertRaises(AlnorModbusError):
            await self.api.read_hub()

    async def test_vmi_only_reads_co2(self):
        self.client.registers[(41000, 1)] = [650]
        self.assertEqual(await self.api.read_device(4, PRODUCT_VMI_02MC02), {'co2': 650})
        self.assertEqual(self.client.reads, [('co2', 4, 41000, 1)])

    def sensor_status(self):
        self.client.registers.update({(40101, 1): [0], (40102, 1): [65535],
                                      (40103, 1): [0], (40104, 1): [0]})

    async def test_co2_error_and_optional_status_failure(self):
        self.sensor_status()
        self.client.registers.update({(41000, 1): [0x8001], (41001, 1): [101]})
        result = await self.api.read_device(5, PRODUCT_VMS_02C05)
        self.assertIsNone(result['co2'])
        self.assertTrue(result['co2_sensor_error'])
        self.assertIsNone(result['battery_status'])
        self.assertIsNone(result['ventilation_demand'])
        self.client.fail.add((40101, 1))
        self.client.registers[(41000, 1)] = [700]
        self.assertEqual((await self.api.read_device(5, PRODUCT_VMS_02C05))['co2'], 700)

    async def test_rh_float_order_and_invalid_values(self):
        self.sensor_status()
        self.client.registers.update({(41000, 2): float_words(24.5), (41002, 1): [32],
                                      (41003, 2): float_words(7.08), (41005, 1): [20]})
        result = await self.api.read_device(6, PRODUCT_VMS_02HB04)
        self.assertEqual((result['temperature'], result['humidity'], result['dew_point']), (24.5, 32, 7.08))
        self.client.registers[(41000, 2)] = [0x7FFF, 0]
        self.client.registers[(41002, 1)] = [255]
        result = await self.api.read_device(6, PRODUCT_VMS_02HB04)
        self.assertIsNone(result['temperature'])
        self.assertIsNone(result['humidity'])
        self.assertTrue(result['humidity_sensor_error'])

    async def test_both_vmd_models_preserve_runtime_mapping(self):
        live = [0] * 28
        live[:5] = [12, 60, 65, 8, 20]
        for offset, value in ((5, 20), (7, 10), (9, 19), (11, 18), (19, 200), (21, 190)):
            live[offset:offset+2] = float_words(value)
        live[13:19] = [239, 1, 1, 50, 40, 239]
        live[23], live[25], live[26], live[27] = 239, 650, 239, 7
        self.client.registers.update({(41000, 28): live, (41040, 5): [80, 90, 88, 1000, 1100],
                                      (41500, 1): [3], (41550, 1): [255]})
        for product in (PRODUCT_VMD_02RPS66, PRODUCT_VMD_02RPS66_2):
            result = await self.api.read_device(2, product)
            self.assertEqual((result['actual_mode'], result['error_code'], result['timer_remaining']), (12, 8, 20))
            self.assertEqual((result['indoor_temperature'], result['supply_flow'], result['exhaust_flow']), (20, 200, 190))
            self.assertEqual((result['indoor_humidity'], result['co2'], result['filter_days']), (40, 650, 80))
            self.assertIsNone(result['preheater_demand'])
            self.assertIsNone(result['outdoor_humidity'])
        self.client.fail.add((41000, 28))
        result = await self.api.read_device(2, PRODUCT_VMD_02RPS66)
        self.assertNotIn('actual_mode', result)
        self.assertEqual(result['filter_days'], 80)
        self.assertEqual(result['requested_bypass_mode'], 255)

    async def test_speed_read_fallback_keeps_successful_registers(self):
        self.client.fail = {(42001, 8), (42004, 1)}
        self.client.registers.update({(42001 + i, 1): [i * 10] for i in range(8)})
        with patch('pyalnor.devices.asyncio.sleep', new=AsyncMock()):
            result = await self.api.read_speed_settings(2)
        self.assertEqual(result['low_supply'], 20)
        self.assertNotIn('low_exhaust', result)
        self.assertEqual(len(result), 7)

    async def test_commands_and_host_recovery(self):
        with patch('pyalnor.devices.asyncio.sleep', new=AsyncMock()):
            await self.api.start_binding(8, PRODUCT_VMS_02C05, 1)
        self.assertEqual(self.client.writes, [('multiple', 1, 43000, [0xC845, 1]), ('single', 1, 43004, 0x801)])
        # The API resolves the current client for each operation after recovery.
        self.client = Transport()
        await self.api.abort_binding()
        await self.api.reset_filter(2)
        await self.api.set_bypass(2, 255)
        await self.api.set_speed_setting(2, 'high_exhaust', 90)
        self.assertEqual(self.client.writes, [('single', 1, 43004, 200), ('single', 2, 42000, 0),
                                            ('single', 2, 41550, 255), ('single', 2, 42008, 90)])

    async def test_boost_read_write_and_verification_failure(self):
        self.assertEqual(await self.api.read_percent_setting(2, 149), 50)
        self.assertEqual(await self.api.write_percent_setting(2, 149, 75.5), 75.5)
        self.assertEqual(self.client.writes[-1], ('tag', 2, 149, 151, 0))
        self.client.mismatch = True
        with patch('pyalnor.devices.asyncio.sleep', new=AsyncMock()):
            with self.assertRaises(AlnorSettingVerificationError):
                await self.api.write_percent_setting(2, 150, 30)
        self.assertEqual(len(self.client.writes), 2)  # No automatic rewrite on mismatch.
