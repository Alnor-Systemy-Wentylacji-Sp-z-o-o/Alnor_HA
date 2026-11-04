"""Test actual library imports and Modbus TCP frames without HA or hardware."""

import asyncio
import struct
import unittest

from pyalnor import AlnorModbusClient, AlnorModbusError, probe_brdg


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests = []
        self.exception = None
        self.bad_transaction = False
        self.product = 0x0001C848
        self.active = set()
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.client = AlnorModbusClient("127.0.0.1", self.port)

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        if self.active:
            await asyncio.gather(*self.active)

    async def handle(self, reader, writer):
        task = asyncio.current_task()
        self.active.add(task)
        try:
            while True:
                header = await reader.readexactly(7)
                tid, _, length, unit = struct.unpack(">HHHB", header)
                pdu = await reader.readexactly(length - 1)
                function = pdu[0]
                address, count = struct.unpack(">HH", pdu[1:5])
                self.requests.append((unit, function, address, count, pdu))
                if self.exception is not None:
                    response = bytes([function | 0x80, self.exception])
                elif function == 3:
                    values = ([self.product & 65535, self.product >> 16]
                              if address == 40002 else [48] * count)
                    response = bytes([3, count * 2]) + struct.pack(f">{count}H", *values)
                elif function == 6:
                    response = pdu
                else:
                    response = pdu[:5]
                writer.write(struct.pack(">HHHB", tid + int(self.bad_transaction), 0,
                                         len(response) + 1, unit) + response)
                await writer.drain()
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()
            await writer.wait_closed()
            self.active.discard(task)

    async def test_read_and_write_frames(self):
        data = await self.client.read_batch([("product", 1, 40002, 2), ("fw", 1, 40004, 1)])
        self.assertEqual(data, {"product": [0xC848, 1], "fw": [48]})
        await self.client.write_register(2, 41500, 3)
        await self.client.write_registers(1, 46001, [0x6874, 0x7470, 0])
        self.assertEqual([r[1] for r in self.requests], [3, 3, 6, 16])
        self.assertEqual(self.requests[-1][4], struct.pack(">BHHB3H", 16, 46001, 3, 6, 0x6874, 0x7470, 0))

    async def test_exception_retains_context(self):
        self.exception = 2
        with self.assertRaises(AlnorModbusError) as result:
            await self.client.write_registers(1, 46001, [1, 2])
        self.assertEqual(result.exception.exception_code, 2)
        self.assertEqual((result.exception.unit_id, result.exception.function,
                          result.exception.address, result.exception.count), (1, 16, 46001, 2))
        self.assertIn("FC16", str(result.exception))
        self.assertIn("46001", str(result.exception))
        self.assertEqual(len(self.requests), 1)

    async def test_bad_transaction_is_rejected(self):
        self.bad_transaction = True
        with self.assertRaisesRegex(AlnorModbusError, "header"):
            await self.client.read_batch([("fw", 1, 40004, 1)])

    async def test_probe_checks_product(self):
        self.assertTrue(await probe_brdg("127.0.0.1", self.port))
        self.product = 123
        self.assertFalse(await probe_brdg("127.0.0.1", self.port))
        self.exception = 2
        self.assertFalse(await probe_brdg("127.0.0.1", self.port))

    async def test_invalid_values_do_not_connect(self):
        for values in ([], [-1], [65536], [1.5], [0] * 124):
            with self.assertRaises(ValueError):
                await self.client.write_registers(1, 46001, values)
        self.assertEqual(self.requests, [])
