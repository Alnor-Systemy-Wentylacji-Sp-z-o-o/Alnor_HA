"""Guard the boundary between protocol implementation and the HA adapter."""
import ast
from pathlib import Path
import unittest

from pyalnor import const, modes
from pyalnor.decoding import decode_firmware_version
from pyalnor.discovery import tcp_port_open


class MappingTests(unittest.TestCase):
    def test_firmware_and_mode_mappings(self):
        self.assertEqual(decode_firmware_version(0x1235), {
            'firmware_raw': 0x1235, 'firmware_version': 53, 'firmware_feature_version': 18})
        self.assertEqual(modes.MODE_TO_VALUE['boost'], 7)
        self.assertEqual(modes.BYPASS_TO_VALUE['auto'], 255)
        self.assertEqual(modes.MODE_STATES[12], 'medium_temporary')
        self.assertEqual(modes.ERROR_STATES[254], 'binding_active')


class ReachabilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_port_check_closes_connection(self):
        import asyncio
        closed = asyncio.Event()
        async def handle(reader, writer):
            await reader.read()
            writer.close()
            await writer.wait_closed()
            closed.set()
        server = await asyncio.start_server(handle, '127.0.0.1', 0)
        port = server.sockets[0].getsockname()[1]
        try:
            self.assertTrue(await tcp_port_open('127.0.0.1', port))
            await asyncio.wait_for(closed.wait(), 2)
        finally:
            server.close()
            await server.wait_closed()
        self.assertFalse(await tcp_port_open('127.0.0.1', port))
