"""Check observable exception contracts and compatibility imports."""
import asyncio
import unittest
from unittest.mock import AsyncMock, patch
import pyalnor as api
from pyalnor import exceptions
from pyalnor.modbus_client import AlnorModbusError
from pyalnor.firmware_manifest import FirmwareManifestError

class PublicApiTests(unittest.IsolatedAsyncioTestCase):
    def test_exports_and_compatibility(self):
        self.assertEqual(len(api.__all__), len(set(api.__all__)))
        for name in api.__all__:
            self.assertIsNotNone(getattr(api, name))
        self.assertIs(AlnorModbusError, exceptions.AlnorModbusError)
        self.assertIs(FirmwareManifestError, exceptions.FirmwareManifestError)
        self.assertTrue(issubclass(api.AlnorConnectionError, AlnorModbusError))
        self.assertTrue(issubclass(api.AlnorProtocolError, AlnorModbusError))
        self.assertTrue(issubclass(api.FirmwareUpdateError, ValueError))
        self.assertTrue(issubclass(api.AlnorValidationError, ValueError))

    async def test_validation_does_not_open_connection(self):
        client = api.AlnorModbusClient("localhost")
        with patch("pyalnor.modbus_client.asyncio.open_connection", new=AsyncMock()) as connect:
            for request in [("x", 0, 40000, 1), ("x", 1, 65535, 2), ("x", 1, 40000, 126)]:
                with self.assertRaises(api.AlnorValidationError):
                    await client.read_batch([request])
            self.assertEqual(await client.read_batch([]), {})
            connect.assert_not_called()

    async def test_connection_failure_keeps_cause(self):
        client = api.AlnorModbusClient("localhost")
        error = OSError("connection refused")
        with patch("pyalnor.modbus_client.asyncio.open_connection", new=AsyncMock(side_effect=error)):
            with self.assertRaises(api.AlnorConnectionError) as caught:
                await client.read_batch([("version", 1, 40004, 1)])
        self.assertIs(caught.exception.__cause__, error)
        self.assertIsNone(caught.exception.exception_code)

    async def test_cancellation_is_not_wrapped(self):
        client = api.AlnorModbusClient("localhost")
        with patch("pyalnor.modbus_client.asyncio.open_connection", new=AsyncMock(side_effect=asyncio.CancelledError)):
            with self.assertRaises(asyncio.CancelledError):
                await client.read_batch([("version", 1, 40004, 1)])

    async def test_invalid_firmware_arguments_do_not_contact_gateway(self):
        provider = unittest.mock.Mock()
        for target in (-1, 256, True):
            with self.assertRaises(api.AlnorValidationError):
                await api.async_install_firmware(provider, "http://example.com/fw", target, lambda *a: None)
        provider.assert_not_called()
        with self.assertRaises(api.AlnorValidationError):
            api.encode_firmware_url("http://example.com/" + chr(0x105))
