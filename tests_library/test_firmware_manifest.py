"""Real local HTTP requests and parser checks, without Home Assistant."""
import asyncio
import json
import unittest

from aiohttp import ClientSession, web

from pyalnor.firmware_manifest import (
    FirmwareManifestError, async_fetch_firmware_manifest,
    parse_firmware_manifest, validate_manifest_url, MAX_SOURCE_BYTES,
)


class ParserTests(unittest.TestCase):
    def test_supported_formats(self):
        base = 'http://example.com/releases/'
        self.assertEqual(parse_firmware_manifest('53').latest_version, 53)
        for payload in (
            {'version': 54}, {'BRDG-02EM23': {'version': 54}},
            {'products': {'0001C848': {'filename': 'brdg_02em23_v54.bin'}}},
        ):
            self.assertEqual(parse_firmware_manifest(json.dumps(payload), base).latest_version, 54)
        release = parse_firmware_manifest('<a href="brdg_02em23_v48.bin">48</a><a href="brdg_02em23_v53.bin">53</a>', base)
        self.assertEqual(release.release_url, base + 'brdg_02em23_v53.bin')

    def test_invalid_sources(self):
        for value in ('', '256', '[]', '{bad json', '{}'):
            with self.assertRaises(FirmwareManifestError):
                parse_firmware_manifest(value)
        with self.assertRaises(ValueError):
            validate_manifest_url('file:///firmware')


class HttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        async def handler(request):
            self.calls.append((request.method, request.path))
            path = request.path
            if path == '/redirect':
                raise web.HTTPFound('/brdg_02em23_v53.bin')
            if path == '/brdg_02em23_v53.bin':
                return web.Response(body=b'firmware', content_type='application/octet-stream')
            if path == '/attachment':
                return web.Response(headers={'Content-Disposition': 'attachment; filename="brdg_02em23_v54.bin"'})
            if request.method == 'HEAD':
                return web.Response(status=405)
            if path == '/fragmented':
                response = web.StreamResponse(headers={'Content-Type': 'application/json'})
                await response.prepare(request)
                await response.write(b'{"latest_')
                await asyncio.sleep(0.02)
                await response.write(b'version": 53}')
                await response.write_eof()
                return response
            if path == '/oversize':
                return web.Response(body=b'x' * (MAX_SOURCE_BYTES + 1))
            if path == '/invalid_binary':
                return web.Response(body=b'\xff\xfe', content_type='application/octet-stream')
            if path == '/json':
                return web.json_response({'version': 53, 'url': 'brdg_02em23_v53.bin'})
            return web.Response(status=404)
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

    async def test_redirect_binary_uses_head_and_keeps_session_open(self):
        result = await async_fetch_firmware_manifest(self.session, self.base + '/redirect')
        self.assertEqual(result.latest_version, 53)
        self.assertFalse(any(method == 'GET' for method, _ in self.calls))
        self.assertFalse(self.session.closed)

    async def test_content_disposition(self):
        result = await async_fetch_firmware_manifest(self.session, self.base + '/attachment')
        self.assertEqual(result.latest_version, 54)
        self.assertEqual(result.release_url, self.base + '/attachment')

    async def test_head_fallback_and_fragmented_body(self):
        for path in ('/json', '/fragmented'):
            result = await async_fetch_firmware_manifest(self.session, self.base + path)
            self.assertEqual(result.latest_version, 53)
            self.assertIn(('GET', path), self.calls)

    async def test_errors_are_reported_without_closing_session(self):
        for path in ('/missing', '/oversize', '/invalid_binary'):
            with self.assertRaises(FirmwareManifestError):
                await async_fetch_firmware_manifest(self.session, self.base + path)
        self.assertFalse(self.session.closed)
