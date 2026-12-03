"""Wire-level failure, cleanup, serialization and RF mailbox scenarios."""
import asyncio
from contextlib import asynccontextmanager
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from pyalnor import (AlnorModbusClient, AlnorConnectionError, AlnorProtocolError,
                    AlnorValidationError, probe_brdg, tcp_port_open)
from pyalnor import modbus_client

class Clock:
    def __init__(self):
        self.now = 0.0
    def time(self):
        return self.now
    async def sleep(self, seconds):
        self.now += seconds
        await asyncio.sleep(0)
    def proxy(self):
        return SimpleNamespace(**{**vars(asyncio), 'sleep': self.sleep,
                                  'get_running_loop': lambda: self})

@asynccontextmanager
async def gateway(reply):
    tasks = set()
    requests = []
    failures = []
    async def handle(reader, writer):
        task = asyncio.current_task()
        tasks.add(task)
        try:
            while True:
                header = await reader.readexactly(7)
                tid, _, length, uid = struct.unpack('>HHHB', header)
                pdu = await reader.readexactly(length - 1)
                requests.append((uid, pdu))
                result = reply(tid, uid, pdu)
                if result is None:  # Silent peer; wait for client's timeout/close.
                    await reader.read()
                    break
                raw, close = result
                writer.write(raw)
                await writer.drain()
                if close:
                    break
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        except Exception as error:
            failures.append(error)
        finally:
            writer.close()
            await writer.wait_closed()
            tasks.discard(task)
    server = await asyncio.start_server(handle, '127.0.0.1', 0)
    client = AlnorModbusClient('127.0.0.1', server.sockets[0].getsockname()[1], timeout=.1)
    try:
        yield client, requests
    finally:
        server.close()
        await server.wait_closed()
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks), 2)
        if failures:
            raise failures[0]

def frame(tid, uid, pdu):
    return struct.pack('>HHHB', tid, 0, len(pdu) + 1, uid) + pdu

class WireTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeouts_and_partial_frames_release_lock(self):
        for broken in (None, b'\x00', struct.pack('>HHHB', 1, 0, 5, 1) + b'\x03'):
            def reply(tid, uid, pdu):
                return None if broken is None else ((struct.pack('>H', tid) + broken[2:]) if len(broken) >= 2 else broken, True)
            async with gateway(reply) as (client, requests):
                with self.assertRaises(AlnorConnectionError):
                    await client.read_batch([('x', 1, 40004, 1)])
                self.assertFalse(client._lock.locked())
                # A subsequent operation can acquire the same lock after failure.
                with self.assertRaises(AlnorConnectionError):
                    await asyncio.wait_for(client.write_register(1, 41500, 2), 1)
                self.assertEqual(len(requests), 2)

    async def test_malformed_frames_and_write_echoes(self):
        cases = [
            (lambda t,u,p: struct.pack('>HHHB', t, 0, 1, u), 'length', 'read'),
            (lambda t,u,p: struct.pack('>HHHB', t, 0, 255, u), 'length', 'read'),
            (lambda t,u,p: frame(t, u+1, b'\x03\x02\x00\x01'), 'header', 'read'),
            (lambda t,u,p: frame(t, u, b'\x04\x02\x00\x01'), 'function', 'read'),
            (lambda t,u,p: frame(t, u, b'\x03'), 'holding', 'read'),
            (lambda t,u,p: frame(t, u, b'\x03\x04\x00\x01'), 'holding', 'read'),
            (lambda t,u,p: frame(t, u, b'\x03\x02\x00'), 'holding', 'read'),
            (lambda t,u,p: frame(t, u, b'\x06\x00\x00\x00\x00'), 'confirmation', 'one'),
            (lambda t,u,p: frame(t, u, b'\x10\x00\x00\x00\x00'), 'confirmation', 'many'),
        ]
        for respond, message, op in cases:
            with self.subTest(message=message, op=op):
                async with gateway(lambda t,u,p: (respond(t,u,p), False)) as (c, _):
                    with self.assertRaisesRegex(AlnorProtocolError, message):
                        if op == 'read':
                            await c.read_batch([('x', 1, 40004, 1)])
                        elif op == 'one':
                            await c.write_register(1, 41500, 2)
                        else:
                            await c.write_registers(1, 46001, [1])

    async def test_exception_single_write_and_missing_exception_code(self):
        for response, code in ((b'\x86\x02', 2), (b'\x86', -1)):
            async with gateway(lambda t,u,p: (frame(t,u,response), False)) as (c, _):
                with self.assertRaises(AlnorProtocolError) as caught:
                    await c.write_register(2, 41500, 2)
                self.assertEqual((caught.exception.exception_code, caught.exception.count), (code, 1))

    async def test_cancellation_closes_socket_and_releases_lock(self):
        async with gateway(lambda *args: None) as (c, requests):
            task = asyncio.create_task(c.read_batch([('x', 1, 40004, 1)]))
            while not requests:
                await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertFalse(c._lock.locked())

class MailboxTests(unittest.IsolatedAsyncioTestCase):
    async def read_mailbox(self, baseline, responses, *, expected=None, timeout=20, tag=149):
        values = iter([baseline, *responses])
        last = baseline
        def reply(tid, uid, pdu):
            nonlocal last
            if pdu[0] == 3:
                last = next(values, last)
                response = bytes((0x83, last)) if isinstance(last, int) else b'\x03\x14' + struct.pack('>10H', *last)
            else:
                self.assertEqual(struct.unpack('>HH', pdu[1:]), (40911, tag))
                response = pdu
            return frame(tid, uid, response), False
        clock = Clock()
        async with gateway(reply) as (c, requests):
            self.mailbox_requests = requests
            self.mailbox_clock = clock
            self.mailbox_client = c
            with patch.object(modbus_client, 'asyncio', clock.proxy()):
                result = await c.read_setting_by_tag(2, tag, expected_data_type=expected, response_timeout=timeout)
            self.assertFalse(c._lock.locked())
            return result, clock.now, requests

    async def test_tag_145_ack_before_and_after_trigger_does_not_abort_request(self):
        valid = [2,0,0,0,4,0,1,0,0,200]
        for expected in (None, 0):
            result, elapsed, requests = await self.read_mailbox(5, [5, 5, valid], expected=expected, tag=145)
            self.assertEqual(result, valid)
            self.assertEqual(elapsed, 1.5)
            writes = [pdu for uid, pdu in requests if pdu[0] == 6]
            self.assertEqual(writes, [struct.pack('>BHH', 6, 40911, 145)])
            self.assertTrue(all(uid == 2 for uid, pdu in requests))

    async def test_ack_after_existing_baseline_is_polled_with_same_tag(self):
        baseline = [100,0,0,0,200,0,1,0,15,200]
        valid = [0,0,0,0,4,0,1,0,0,200]
        result, elapsed, requests = await self.read_mailbox(baseline, [5, valid], tag=145)
        self.assertEqual(result, valid)
        self.assertEqual(elapsed, 1)
        self.assertEqual(sum(pdu[0] == 6 for uid, pdu in requests), 1)

    async def test_permanent_ack_times_out_and_other_exceptions_still_fail(self):
        with self.assertRaisesRegex(AlnorProtocolError, 'still reports ACK') as caught:
            await self.read_mailbox(5, [5], timeout=2, tag=145)
        self.assertEqual(self.mailbox_clock.now, 2)
        self.assertEqual(caught.exception.exception_code, 5)
        self.assertEqual((caught.exception.unit_id, caught.exception.function, caught.exception.address, caught.exception.count), (2,3,40901,10))
        self.assertIsInstance(caught.exception.__cause__, AlnorProtocolError)
        self.assertFalse(self.mailbox_client._lock.locked())
        self.assertEqual(sum(pdu[0] == 6 for uid, pdu in self.mailbox_requests), 1)
        for baseline, responses, writes in [(2, [], 0), ([0]*10, [2], 1)]:
            with self.assertRaises(AlnorProtocolError) as caught:
                await self.read_mailbox(baseline, responses, tag=145)
            self.assertEqual(caught.exception.exception_code, 2)
            self.assertFalse(self.mailbox_client._lock.locked())
            self.assertEqual(sum(pdu[0] == 6 for uid, pdu in self.mailbox_requests), writes)

    async def test_mailbox_changed_and_identical_with_or_without_expected_type(self):
        valid = [100, 0, 0, 0, 200, 0, 1, 0, 15, 1]
        empty = [0] * 10
        for expected in (None, 15):
            result, elapsed, requests = await self.read_mailbox(empty, [empty, valid], expected=expected)
            self.assertEqual(result, valid)
            self.assertEqual(elapsed, 1)
            result, elapsed, requests = await self.read_mailbox(valid, [valid], expected=expected)
            self.assertEqual(result, valid)
            self.assertEqual(elapsed, 10)
            self.assertEqual(len(requests), 22)
        for expected in (None, 15):
            with self.assertRaisesRegex(AlnorProtocolError, 'Timed out reading'):
                await self.read_mailbox(empty, [empty], expected=expected, timeout=1)

    async def test_uint8_zero_type_is_valid_but_empty_mailbox_is_not(self):
        valid = [2, 0, 0, 0, 4, 0, 1, 0, 0, 200]
        empty = [0] * 10
        for expected in (None, 0):
            result, elapsed, requests = await self.read_mailbox(empty, [empty, valid], expected=expected)
            self.assertEqual(result, valid)
            self.assertEqual(elapsed, 1)
            with self.assertRaisesRegex(AlnorProtocolError, 'Timed out reading'):
                await self.read_mailbox(empty, [empty], expected=expected, timeout=1)

    async def test_rf_transaction_cannot_be_interleaved_by_regular_read(self):
        polls = 0
        def reply(tid, uid, pdu):
            nonlocal polls
            address, count = struct.unpack('>HH', pdu[1:5])
            if pdu[0] == 6:
                response = pdu
            elif address == 40901:
                polls += 1
                values = [0]*10 if polls == 1 else [100,0,0,0,200,0,1,0,15,1]
                response = b'\x03\x14' + struct.pack('>10H', *values)
            else:
                response = b'\x03\x02\x00\x35'
            return frame(tid, uid, response), False
        clock = Clock()
        async with gateway(reply) as (c, requests):
            with patch.object(modbus_client, 'asyncio', clock.proxy()):
                result, regular = await asyncio.gather(
                    c.read_setting_by_tag(2, 149, expected_data_type=15),
                    c.read_batch([('version', 1, 40004, 1)]))
            self.assertEqual(result[0], 100)
            self.assertEqual(regular, {'version': [53]})
            self.assertEqual([struct.unpack('>H', pdu[1:3])[0] for _, pdu in requests],
                             [40901, 40911, 40901, 40004])

    async def test_write_status_transition_stale_success_failure_and_timeout(self):
        for statuses, deadline, error, elapsed in [
                ([0, 1, 2], 30, None, .75),
                ([2, 2, 2, 2, 2, 2], 30, None, 2.25),
                ([2, 3], 30, 'reported an error', .25),
                ([2, 2], 0, 'Timed out', .25)]:
            with self.subTest(statuses=statuses):
                sequence = iter(statuses)
                last = 2
                def reply(tid, uid, pdu):
                    nonlocal last
                    if pdu[0] == 3:
                        self.assertEqual(struct.unpack('>HH', pdu[1:]), (40954, 1))
                        last = next(sequence, last)
                        response = b'\x03\x02' + struct.pack('>H', last)
                    else:
                        self.assertEqual(pdu, struct.pack('>BHHB4H', 16, 40949, 4, 8, 149, 0, 151, 0))
                        response = pdu[:5]
                    return frame(tid, uid, response), False
                clock = Clock()
                async with gateway(reply) as (c, requests):
                    with patch.object(modbus_client, 'asyncio', clock.proxy()):
                        if error:
                            with self.assertRaisesRegex(AlnorProtocolError, error):
                                await c.write_setting_by_tag(2, 149, 151, status_timeout=deadline)
                        else:
                            await c.write_setting_by_tag(2, 149, 151, status_timeout=deadline)
                    self.assertEqual(clock.now, elapsed)
                    self.assertEqual(sum(pdu[0] == 16 for _, pdu in requests), 1)

class DefensiveTests(unittest.IsolatedAsyncioTestCase):
    async def test_validation_and_transaction_rollover(self):
        for args in [('',), ('host', 0), ('host', 502, 0)]:
            with self.assertRaises(AlnorValidationError):
                AlnorModbusClient(*args)
        c = AlnorModbusClient('host')
        c._transaction_id = 65535
        self.assertEqual(c._next_transaction_id(), 1)
        for value in (-1, 65536, 1.5):
            with self.assertRaises(AlnorValidationError):
                await c.write_register(1, 1, value)
        for tag in (0, 65536):
            with self.assertRaises(AlnorValidationError):
                await c.read_setting_by_tag(2, tag)
            with self.assertRaises(AlnorValidationError):
                await c.write_setting_by_tag(2, tag, 0)
        for low, high in ((-1, 0), (0, 65536)):
            with self.assertRaises(AlnorValidationError):
                await c.write_setting_by_tag(2, 149, low, high)

    async def test_transport_wrappers_keep_cause_for_every_operation(self):
        c = AlnorModbusClient('host')
        operations = [lambda: c.read_batch([('x', 1, 1, 1)]),
                      lambda: c.write_register(1, 1, 1), lambda: c.write_registers(1, 1, [1]),
                      lambda: c.read_setting_by_tag(2, 149), lambda: c.write_setting_by_tag(2, 149, 1)]
        for op in operations:
            for error in (OSError('lost'), struct.error('invalid frame')):
                with patch.object(modbus_client.asyncio, 'open_connection', new=AsyncMock(side_effect=error)):
                    with self.assertRaises(AlnorProtocolError if isinstance(error, struct.error) else AlnorConnectionError) as caught:
                        await op()
                    self.assertIs(caught.exception.__cause__, error)
                    self.assertFalse(c._lock.locked())

    async def test_writer_cleanup_ignores_oserror(self):
        writer = SimpleNamespace(close=Mock(), write=Mock(), drain=AsyncMock(),
                                 wait_closed=AsyncMock(side_effect=OSError('closed')))
        await AlnorModbusClient._close_writer(writer)
        writer.close.assert_called_once()
        for module in ('pyalnor.discovery', 'pyalnor.modbus_probe'):
            with patch(module + '.asyncio.open_connection', new=AsyncMock(return_value=(None, writer))):
                if module.endswith('discovery'):
                    self.assertTrue(await tcp_port_open('host', 502))
                else:
                    # Invalid stream read still executes the close path.
                    reader = SimpleNamespace(readexactly=AsyncMock(side_effect=OSError('lost')))
                    with patch(module + '.asyncio.open_connection', new=AsyncMock(return_value=(reader, writer))):
                        self.assertFalse(await probe_brdg('host'))

    async def test_probe_invalid_header_and_connection_failure(self):
        async with gateway(lambda t,u,p: (frame(t+1,u,b'\x03\x04\x00\x00\x00\x00'), False)) as (c, _):
            self.assertFalse(await probe_brdg(c.host, c.port))
        self.assertFalse(await probe_brdg(c.host, c.port, timeout=.1))
