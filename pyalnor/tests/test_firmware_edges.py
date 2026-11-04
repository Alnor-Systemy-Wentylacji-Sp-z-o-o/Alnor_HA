"""Firmware formats, HTTP failures, streaming limits and install feedback."""
import asyncio
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from aiohttp import ClientSession, web
from pyalnor import (parse_firmware_manifest, validate_manifest_url,
                    async_fetch_firmware_manifest, FirmwareManifestError,
                    async_install_firmware, AlnorValidationError,
                    AlnorConnectionError, AlnorProtocolError, encode_firmware_url)
from pyalnor import firmware_manifest as manifest, firmware_update as update

class ParserEdgeTests(unittest.TestCase):
    def test_production_url_and_json_optional_fields(self):
        url = 'http://su-cloud-production-fw.storage.googleapis.com/0001c848/53/firmware.bin'
        self.assertEqual(manifest._release_from_filename(url).latest_version, 53)
        self.assertIsNone(manifest._release_from_filename(url.replace('/53/', '/latest/')))
        self.assertEqual(validate_manifest_url(None), '')
        for payload, source, expected_url in [
            ({'version':53, 'url':'ftp://example.com/file'}, None, None),
            ({'version':53, 'url':' '}, 'http://example.com/', None),
            ({'version':53, 'url':'http://example.com/fw'}, None, 'http://example.com/fw'),
            ({'version':53}, None, None),
            ({'products':{'brdg-02em23':{'version':53}}}, None, None),
        ]:
            release = parse_firmware_manifest(json.dumps(payload), source)
            self.assertEqual(release.latest_version, 53)
            self.assertEqual(release.release_url, expected_url)
        release = parse_firmware_manifest(json.dumps({'version':53, 'release_notes':'x'*5000, 'release_date':' today '}))
        self.assertEqual(len(release.release_summary), 4096)
        self.assertEqual(release.published_at, 'today')
        release = parse_firmware_manifest(json.dumps({'version':53, 'release_notes':' ', 'published_at':' '}))
        self.assertIsNone(release.release_summary)
        self.assertIsNone(release.published_at)

    def test_invalid_version_filename_and_directory_fallbacks(self):
        for payload in ({'version':None}, {'filename':'other.bin'}, {'version':'bad'},
                        {'other':{}}, {'products':{'other':{}}},
                        {'products':{'brdg-02em23':{'file':'other.bin'}}}):
            with self.assertRaises(FirmwareManifestError):
                parse_firmware_manifest(json.dumps(payload))
        base = 'http://example.com/'
        text = '<a href="brdg_02em23_v999.bin">invalid</a> brdg_02em23_v48.bin brdg_02em23_v53.bin'
        self.assertEqual(parse_firmware_manifest(text, base).latest_version, 53)
        for text in ('no firmware', 'brdg_02em23_v999.bin'):
            with self.assertRaises(FirmwareManifestError):
                parse_firmware_manifest(text, base)
        self.assertIsNone(manifest._release_from_headers(base, 'attachment; filename="unknown.bin"'))

class HttpEdgeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        async def handler(request):
            if request.path == '/head-ok':
                return web.Response(text='53')
            if request.method == 'HEAD':
                return web.Response(status=405)
            if request.path == '/get-binary':
                return web.Response(body=b'firmware', headers={'Content-Disposition':'attachment; filename="brdg_02em23_v53.bin"'})
            if request.path == '/stream-oversize':
                response = web.StreamResponse()
                await response.prepare(request)
                try:
                    await response.write(b'x' * (manifest.MAX_SOURCE_BYTES + 1))
                    await response.write_eof()
                except ConnectionResetError:
                    pass  # Client intentionally stops at the hard size limit.
                return response
            if request.path == '/unknown-charset':
                return web.Response(body=b'53', headers={'Content-Type':'text/plain; charset=no-such-codec'})
            return web.Response(text='53')
        app = web.Application()
        app.router.add_route('*', '/{path:.*}', handler)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, '127.0.0.1', 0)
        await site.start()
        self.base = f'http://127.0.0.1:{self.runner.addresses[0][1]}'
        self.session = ClientSession()

    async def asyncTearDown(self):
        await self.session.close()
        await self.runner.cleanup()

    async def test_head_without_release_get_binary_and_network_failure(self):
        for path in ('/head-ok', '/get-binary'):
            self.assertEqual((await async_fetch_firmware_manifest(self.session, self.base+path)).latest_version, 53)
        # HEAD is an optimization; a HEAD connection failure must still allow GET.
        with patch.object(self.session, 'head', side_effect=OSError('HEAD blocked')):
            self.assertEqual((await async_fetch_firmware_manifest(self.session, self.base+'/get-text')).latest_version, 53)
        # A GET transport failure must preserve its cause and caller-owned session.
        for error in (OSError('lost'), TimeoutError('deadline')):
            with patch.object(self.session, 'get', side_effect=error):
                with self.assertRaises(FirmwareManifestError) as caught:
                    await async_fetch_firmware_manifest(self.session, self.base+'/get-text')
                self.assertIs(caught.exception.__cause__, error)
        self.assertFalse(self.session.closed)

    async def test_unconfigured_url_stream_limit_and_unknown_charset(self):
        for url in ('', self.base+'/stream-oversize', self.base+'/unknown-charset'):
            with self.assertRaises(FirmwareManifestError):
                await async_fetch_firmware_manifest(self.session, url)

class InstallEdgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_url_and_timeout_fail_before_gateway_access(self):
        provider = Mock()
        with self.assertRaises(AlnorValidationError):
            encode_firmware_url('https://example.com/fw')
        with self.assertRaises(AlnorValidationError):
            await async_install_firmware(provider, 'http://example.com/fw', 53, lambda *a: None, timeout=-1)
        provider.assert_not_called()

    async def test_downloading_idle_disconnect_and_explicit_poll_rejection(self):
        for reject in (False, True):
            reports = []
            version_reads = 0
            statuses = iter([256 + 42, 0])
            async def read(requests):
                nonlocal version_reads
                if len(requests) == 2:
                    return {'product':[0xC848,1], 'version':[48]}
                key, *_ = requests[0]
                if key == 'url':
                    return {'url':encode_firmware_url('http://example.com/fw')}
                if key == 'status':
                    return {'status':[next(statuses)]}
                version_reads += 1
                if version_reads == 1:
                    if reject:
                        raise AlnorProtocolError('rejected', exception_code=2)
                    raise AlnorConnectionError('reboot gap')
                return {'version':[53 if version_reads == 4 else 48]}
            client = SimpleNamespace(read_batch=read, write_registers=AsyncMock(), write_register=AsyncMock())
            with patch.object(update, 'asyncio', SimpleNamespace(sleep=AsyncMock())):
                if reject:
                    with self.assertRaises(AlnorProtocolError):
                        await async_install_firmware(lambda:client, 'http://example.com/fw', 53, lambda *a: reports.append(a))
                    self.assertEqual(version_reads, 1)
                else:
                    result = await async_install_firmware(lambda:client, 'http://example.com/fw', 53, lambda *a: reports.append(a))
                    self.assertEqual(result, 53)
                    self.assertIn(('Pobieranie firmware', 42), reports)
                    self.assertTrue(any('ponowne' in message for message, _ in reports))
                client.write_register.assert_awaited_once_with(1, 46000, 1)
