"""Exercise real update protocol with a fake gateway; never contact hardware."""
import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
import time

tree = ast.parse((Path(__file__).resolve().parents[1] / "firmware_update.py").read_text(encoding="utf-8"))
tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
class ModbusError(Exception):
    pass

async def no_sleep(_):
    pass

scope = dict(asyncio=SimpleNamespace(sleep=no_sleep), time=time,
             BRDG_PRODUCT_ID=0x1C848, BRDG_UNIT_ID=1, AlnorModbusError=ModbusError)
exec(compile(tree, "firmware_update.py", "exec"), scope)
manifest = ast.parse((Path(__file__).resolve().parents[1] / 'firmware_manifest.py').read_text(encoding='utf-8'))
url = next(ast.literal_eval(n.value) for n in manifest.body if isinstance(n, ast.Assign)
           and any(isinstance(t, ast.Name) and t.id == 'BUILTIN_BRDG_DOWNLOAD_URL' for t in n.targets))
assert url == 'http://su-cloud-production-fw.storage.googleapis.com/0001c848/53'
encode = scope["encode_firmware_url"]
assert encode(url)[:4] == [0x6874, 0x7470, 0x3a2f, 0x2f73]
assert len(encode(url)) == (len(url) + 2) // 2
assert b"".join(w.to_bytes(2, "big") for w in encode(url)).rstrip(b"\0").decode() == url
for length in (72, 73, 160, 161):
    value = 'http://' + 'a' * (length - 7)
    raw = b''.join(w.to_bytes(2, 'big') for w in encode(value))
    assert raw[:length] == value.encode()
    assert raw[length] == 0
    assert len(raw) <= 162
try:
    encode('http://' + 'a' * 155)
except ValueError:
    pass
else:
    raise AssertionError('Oversized URL accepted')

class Gateway:
    def __init__(self, version=52, product=0x1C848, error=False, mismatch=False, lost_reply=False):
        self.version, self.product = version, product
        self.error, self.mismatch, self.lost_reply = error, mismatch, lost_reply
        self.writes, self.poll, self.words = [], 0, []

    async def read_batch(self, requests):
        result = {}
        for name, unit, address, count in requests:
            assert unit == 1
            if name == "product":
                result[name] = [self.product & 65535, self.product >> 16]
            elif name == "url":
                assert count == len(self.words)
                result[name] = [] if self.mismatch else self.words
            elif name == "status":
                result[name] = [(self.error << 8) if self.error else (2 << 8 | 100)]
            else:
                if any(w[0] == 46000 for w in self.writes):
                    self.poll += 1
                    if self.poll == 2:
                        raise ModbusError("Reboot")
                result[name] = [53 if self.poll >= 3 else self.version]
        return result

    async def write_registers(self, unit, address, words):
        self.writes.append((address, words))
        self.words = words

    async def write_register(self, unit, address, value):
        self.writes.append((address, value))
        if self.lost_reply:
            raise ModbusError("Reply lost")

async def main():
    # Reproduce the reported rejection of a padded 81-register write, then
    # verify the minimal terminated URL can pass this simulated constraint.
    class LimitedGateway(Gateway):
        async def write_registers(self, unit, address, words):
            if len(words) > 40:
                err = ModbusError('Modbus exception 2')
                err.exception_code = 2
                raise err
            await super().write_registers(unit, address, words)
    limited = LimitedGateway()
    assert await scope['async_install_firmware'](lambda: limited, url, 53, lambda *args: None) == 53
    class RejectUrlGateway(Gateway):
        async def write_registers(self, unit, address, words):
            err = ModbusError('Modbus exception 2')
            err.exception_code = 2
            raise err
    reject_url = RejectUrlGateway()
    try:
        await scope['async_install_firmware'](lambda: reject_url, url, 53, lambda *args: None)
    except ModbusError:
        assert reject_url.writes == []
    else:
        raise AssertionError('Rejected URL did not stop installation')
    # An explicit rejection must not be mistaken for reboot/accepted command.
    class RejectedGateway(Gateway):
        async def write_register(self, unit, address, value):
            self.writes.append((address, value))
            err = ModbusError('Modbus exception 2')
            err.exception_code = 2
            raise err
    rejected = RejectedGateway()
    try:
        await scope['async_install_firmware'](lambda: rejected, url, 53, lambda *args: None)
    except ModbusError as err:
        assert err.exception_code == 2
        assert rejected.poll == 0
        assert len(rejected.writes) == 2
    else:
        raise AssertionError('Explicit rejection was swallowed')

    for lost in (False, True):
        gateway = Gateway(lost_reply=lost)
        reports = []
        raw = await scope["async_install_firmware"](lambda: gateway, url, 53, lambda *args: reports.append(args))
        assert raw == 53
        assert [w[0] for w in gateway.writes] == [46001, 46000]
        assert gateway.writes[-1][1] == 1
        assert reports[-1] == ("Aktualizacja zakończona", 100)
        assert any("restart" in r[0] for r in reports)
    # Reported hardware sequence: error 3, reboot gap, then version 53.
    for status in (3, 4, 10, 11, 12, 13):
        gateway = Gateway(error=status)
        reports = []
        assert await scope['async_install_firmware'](lambda: gateway, url, 53, lambda *a: reports.append(a)) == 53
        assert reports[-1] == ('Aktualizacja zakończona', 100)
        assert any('Zgłoszony status' in r[0] for r in reports)
        assert len(gateway.writes) == 2
    # A persistent download error without the new version must still fail.
    class FailedGateway(Gateway):
        async def read_batch(self, requests):
            result = await super().read_batch(requests)
            if 'version' in result:
                result['version'] = [48]
            return result
    ticks = iter(range(100))
    scope['time'] = SimpleNamespace(monotonic=lambda: next(ticks))
    failed = FailedGateway(error=3)
    try:
        await scope['async_install_firmware'](lambda: failed, url, 53, lambda *a: None, timeout=6)
    except ValueError as err:
        assert 'Nie potwierdzono' in str(err)
        assert '46082=768' in str(err)
        assert len(failed.writes) == 2
    else:
        raise AssertionError('Persistent error reported as success')
    finally:
        scope['time'] = time
    for gateway, writes in [(Gateway(version=53), 0), (Gateway(version=54), 0),
                             (Gateway(product=123), 0), (Gateway(mismatch=True), 1)]:
        try:
            await scope["async_install_firmware"](lambda: gateway, url, 53, lambda *args: None)
        except ValueError:
            assert len(gateway.writes) == writes
        else:
            raise AssertionError("Unsafe or failed update accepted")
    gateway = Gateway()
    try:
        await scope["async_install_firmware"](lambda: gateway, url, 53, lambda *args: None, timeout=0)
    except ValueError:
        assert len(gateway.writes) == 2
    else:
        raise AssertionError("Unconfirmed firmware reported as installed")

asyncio.run(main())
print("Firmware update protocol checks passed")

# Exercise actual Modbus exception parsing with a synthetic TCP reply.
import struct
source = ast.parse((Path(__file__).resolve().parents[1] / 'modbus_client.py').read_text(encoding='utf-8'))
method = next(n for n in ast.walk(source) if isinstance(n, ast.AsyncFunctionDef) and n.name == '_request')
ns = dict(asyncio=asyncio, struct=struct, AlnorModbusError=ModbusError)
exec(compile(ast.Module(body=[method], type_ignores=[]), 'modbus_client.py', 'exec'), ns)
class Reader:
    async def readexactly(self, size):
        return struct.pack('>HHHB', 1, 0, 3, 1) if size == 7 else bytes([0x90, 2])
class Writer:
    def write(self, data):
        pass
    async def drain(self):
        pass
async def check_exception():
    client = SimpleNamespace(timeout=1, _next_transaction_id=lambda: 1)
    try:
        await ns['_request'](client, Reader(), Writer(), 1, 16, struct.pack('>HH', 46001, 81))
    except ModbusError as err:
        assert err.exception_code == 2
        for detail in ('FC16', '46001', '81', 'Unit ID 1'):
            assert detail in str(err)
    else:
        raise AssertionError('Missing exception context')
asyncio.run(check_exception())
print('Modbus exception context and explicit rejection checks passed')
