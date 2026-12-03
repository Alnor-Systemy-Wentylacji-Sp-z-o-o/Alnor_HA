"""PRS v35 CF tags and Remote Access rev22 mailbox encoding."""
import math
import struct
import unittest
from pyalnor import AlnorDeviceApi, AlnorProtocolError, AlnorValidationError, AlnorSettingVerificationError
from pyalnor.devices import _decode_flow_setting, FLOW_SETTING_TAGS


def mailbox(value=120.5, minimum=0, maximum=1000, step=0.1, dtype=0x11):
    result = []
    for item in (value, minimum, maximum, step):
        raw = struct.unpack('<I', struct.pack('<f', item))[0] if dtype == 0xF0 else round(item * 10)
        result.extend((raw & 65535, raw >> 16))
    return result + [dtype, 200]


class FlowTests(unittest.IsolatedAsyncioTestCase):
    def test_tags_and_decoding(self):
        self.assertEqual(list(FLOW_SETTING_TAGS.values()), list(range(252, 262)))
        for dtype in (0x11, 0x21, 0xF0):
            self.assertEqual(_decode_flow_setting(mailbox(dtype=dtype))['value'], 120.5)
        bad = [[], mailbox()[:-1], mailbox()[:-1] + [0], mailbox(dtype=15),
               mailbox(value=-1, dtype=0xF0), mailbox(value=math.nan, dtype=0xF0),
               mailbox(step=0), mailbox(maximum=1001), mailbox(value=1001)]
        for words in bad:
            with self.subTest(words=words), self.assertRaises(AlnorProtocolError):
                _decode_flow_setting(words)

    async def test_method_and_tag_validation(self):
        class Client:
            words = [2,0,0,0,4,0,1,0,0,200]
            async def read_setting_by_tag(self, uid, tag, **kwargs):
                return self.words
        client = Client()
        api = AlnorDeviceApi(lambda: client)
        self.assertEqual(await api.read_fan_steering_method(2), 2)
        for dtype in (0x10, 0x20):
            client.words = [2,0,0,0,4,0,1,0,dtype,200]
            self.assertEqual(await api.read_fan_steering_method(2), 2)
        for words in ([], [2,0,0,0,4,0,1,0,1,200], [2,0,0,0,4,0,1,0,0,0],
                      [5,0,0,0,4,0,1,0,0,200], [2,1,0,0,4,0,1,0,0,200]):
            client.words = words
            with self.assertRaises(AlnorProtocolError):
                await api.read_fan_steering_method(2)
        with self.assertRaises(AlnorValidationError):
            await api.read_flow_setting(2, 1)
        with self.assertRaises(AlnorValidationError):
            await api.write_flow_setting(2, 135, 100)
        client.words = mailbox()
        self.assertEqual((await api.read_flow_setting(2, 135))['value'], 120.5)

    async def test_write_uses_tag_encoding_and_verifies(self):
        class Client:
            dtype = 0x11
            value = 120.5
            mismatch = False
            maximum = 1000
            step = 0.1
            writes = []
            async def read_setting_by_tag(self, uid, tag, **kwargs):
                return mailbox(self.value, maximum=self.maximum, step=self.step, dtype=self.dtype)
            async def write_setting_by_tag(self, uid, tag, low, high):
                self.writes.append((uid, tag, low, high))
                if not self.mismatch:
                    raw = low | (high << 16)
                    self.value = struct.unpack('<f', struct.pack('<I', raw))[0] if self.dtype == 0xF0 else raw * 0.1
        client = Client()
        api = AlnorDeviceApi(lambda: client)
        for dtype in (0x11, 0xF0):
            client.dtype = dtype
            self.assertAlmostEqual(await api.write_flow_setting(2, 254, 234.5), 234.5)
            self.assertEqual(client.writes[-1][:2], (2, 254))
        for value in (True, '10', math.nan, math.inf, -1, 1001):
            with self.subTest(value=value), self.assertRaises(AlnorValidationError):
                await api.write_flow_setting(2, 254, value)
        client.mismatch = True
        with self.assertRaises(AlnorSettingVerificationError):
            await api.write_flow_setting(2, 254, 12.5)
        client.value, client.maximum, client.step = 0, 0.35, 0.2
        with self.assertRaises(AlnorValidationError):
            await api.write_flow_setting(2, 254, 0.35)
