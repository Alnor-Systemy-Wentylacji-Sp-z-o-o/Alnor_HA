"""Commands, optional blocks, invalid data and feedback edge cases."""
import asyncio
import unittest
from unittest.mock import AsyncMock, patch
from pyalnor import (AlnorDeviceApi, AlnorModbusError, AlnorProtocolError,
                    AlnorValidationError, AlnorSettingVerificationError,
                    effective_mode, mode_confirmed)
from pyalnor.const import (PRODUCT_VMD_02RPS66, PRODUCT_VMI_02MC02,
                          PRODUCT_VMS_02C05, PRODUCT_VMS_02HB04)
from test_devices import Transport, float_words

class DeviceEdgeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.transport = Transport()
        self.api = AlnorDeviceApi(lambda: self.transport)

    async def test_empty_hub_and_bound_list_with_count_cap(self):
        t = self.transport
        t.registers = {(40002, 2): [0xC848, 1], (40004, 1): [53],
                       (43900, 2): [0, 0], (43901, 1): [0]}
        self.assertEqual((await self.api.read_hub())['uids'], [])
        self.assertEqual(await self.api.read_bound_uids(), [])
        t.registers.update({(43901, 1): [100], (43902, 32): [0, 1, 2, 247, 248] + [3]*27})
        uids = await self.api.read_bound_uids()
        self.assertEqual(uids, [2, 247] + [3]*27)
        self.assertEqual(t.reads[-1], ('uids', 1, 43902, 32))

    async def test_command_validation_does_not_write(self):
        for operation in [lambda: self.api.start_binding(1, 1, 1),
                          lambda: self.api.start_binding(2, 1, 2),
                          lambda: self.api.set_speed_setting(2, 'missing', 50),
                          lambda: self.api.set_speed_setting(2, 'low_supply', 101),
                          lambda: self.api.set_bypass(2, 1),
                          lambda: self.api.async_set_vmd_mode(2, 6),
                          lambda: self.api.async_set_vmd_mode(2, 1, 30),
                          lambda: self.api.async_set_vmd_mode(2, 2, 256),
                          lambda: self.api.async_set_vmd_mode(2, 3, 0),
                          lambda: self.api.async_set_vmd_mode(2, 4, 1.5),
                          lambda: self.api.write_percent_setting(2, 1, 50),
                          lambda: self.api.write_percent_setting(2, 149, 101)]:
            with self.assertRaises(AlnorValidationError):
                await operation()
        self.assertEqual(self.transport.writes, [])

    async def test_normal_special_and_timed_modes_use_distinct_registers(self):
        for mode in (0, 1, 2, 3, 4, 5, 7):
            await self.api.async_set_vmd_mode(2, mode)
        for mode, duration in ((2, 255), (3, 1080), (4, 30)):
            await self.api.async_set_vmd_mode(2, mode, duration)
        self.assertEqual(self.transport.writes,
                         [('single', 2, 41500, m) for m in (0,1,2,3,4,5,7)] +
                         [('single', 2, 41501, 255), ('single', 2, 41502, 1080), ('single', 2, 41503, 30)])

    async def test_mode_serialization_and_failure_releases_lock(self):
        entered, release = asyncio.Event(), asyncio.Event()
        writes = []
        async def write(uid, register, value):
            writes.append((register, value))
            if value == 10:
                entered.set()
                await release.wait()
                raise AlnorModbusError('write rejected')
        api = AlnorDeviceApi(lambda: self.transport, write_register=write)
        first = asyncio.create_task(api.async_set_vmd_mode(2, 2, 10))
        await entered.wait()
        second = asyncio.create_task(api.async_set_vmd_mode(2, 3))
        await asyncio.sleep(0)
        self.assertEqual(writes, [(41501, 10)])
        release.set()
        with self.assertRaises(AlnorModbusError):
            await first
        await second
        self.assertEqual(writes, [(41501, 10), (41500, 3)])

    async def test_speed_block_success_and_retry_eventual_success(self):
        self.transport.registers[(42001, 8)] = list(range(8))
        speeds = await self.api.read_speed_settings(2)
        self.assertEqual(speeds['high_exhaust'], 7)
        attempts = []
        async def read(requests):
            name, uid, register, count = requests[0]
            attempts.append((register, count))
            if count == 8 or attempts.count((register, count)) < 2:
                raise AlnorModbusError('busy')
            return {name: [register - 42001]}
        self.transport.read_batch = read
        with patch('pyalnor.devices.asyncio.sleep', new=AsyncMock()):
            self.assertEqual(await self.api.read_speed_settings(2), speeds)

    async def test_optional_family_blocks_fail_independently(self):
        self.transport.fail = {(40101, 1), (41000, 1), (41000, 2),
                               (41000, 28), (41040, 5), (41500, 1), (41550, 1)}
        for product in (PRODUCT_VMI_02MC02, PRODUCT_VMS_02C05, PRODUCT_VMS_02HB04):
            self.assertEqual(await self.api.read_device(2, product), {})
        self.assertEqual(await self.api.read_device(2, PRODUCT_VMD_02RPS66), {'requested_bypass_mode': None})
        self.assertEqual(await self.api.read_device(2, 0), {})

    async def test_rh_sentinels_and_physical_limits(self):
        t = self.transport
        t.registers.update({(40101, 1): [0], (40102, 1): [90], (40103, 1): [0], (40104, 1): [0],
                            (41000, 2): float_words(-300), (41002, 1): [50],
                            (41003, 2): [0, 0x7fff], (41005, 1): [101]})
        result = await self.api.read_device(2, PRODUCT_VMS_02HB04)
        self.assertIsNone(result['temperature'])
        self.assertIsNone(result['dew_point'])
        self.assertIsNone(result['ventilation_demand'])
        self.assertEqual(result['battery_status'], 90)
        t.registers[(41000, 2)] = []
        self.assertNotIn('temperature', await self.api.read_device(2, PRODUCT_VMS_02HB04))

    async def test_percent_metadata_invalid_length_type_range_and_verification(self):
        t = self.transport
        for words in ([1], [100,0,0,0,200,0,1,0,14,1]):
            t.read_setting_by_tag = AsyncMock(return_value=words)
            with self.assertRaises(AlnorProtocolError):
                await self.api.read_percent_setting(2, 149)
            with self.assertRaises(AlnorSettingVerificationError) as caught:
                await self.api.write_percent_setting(2, 149, 50)
            self.assertIsInstance(caught.exception.__cause__, AlnorProtocolError)
        t.read_setting_by_tag = AsyncMock(return_value=[201,0,0,0,200,0,1,0,15,1])
        with self.assertRaisesRegex(AlnorProtocolError, 'out-of-range'):
            await self.api.read_percent_setting(2, 149)

class ModeTests(unittest.TestCase):
    def test_feedback_fallback_unknown_and_timed_confirmation(self):
        mapping = {0:0, 1:2, 2:3, 3:4, 11:2, 12:3, 13:4, 21:1, 23:7, 24:5}
        for actual, requested in mapping.items():
            self.assertEqual(effective_mode({'actual_mode': actual, 'requested_mode': 99}), requested)
            self.assertEqual(mode_confirmed({'actual_mode': actual}, requested), actual not in (11,12,13))
            self.assertFalse(mode_confirmed({'actual_mode': actual}, 99))
        self.assertEqual(effective_mode({'actual_mode': 99, 'requested_mode': 3}), 3)
        for snapshot in ({}, {'actual_mode': 99}, {'requested_mode': 99}):
            self.assertIsNone(effective_mode(snapshot))
            self.assertFalse(mode_confirmed(snapshot, 3))
