"""Firmware release/availability regression checks without HA dependencies."""
import ast
import re
from collections import namedtuple
from pathlib import Path
import pyalnor  # Resolve the installed dependency before exposing local sources.
from urllib.parse import unquote, urljoin, urlparse

REPOSITORY = Path(__file__).resolve().parents[1]
ROOT = REPOSITORY / "custom_components/alnor_brdg_discovery"
import sys
import asyncio  # Import stdlib before adding the HA integration directory.
sys.path.insert(0, str(REPOSITORY))
from pyalnor.firmware_manifest import FirmwareRelease as Release, FirmwareManifestError
from pyalnor.firmware_manifest import _release_from_filename as parse
scope = {'FirmwareRelease': Release}
tree = ast.parse((ROOT / 'firmware_manifest.py').read_text(encoding='utf-8'))
nodes = [n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id.startswith('BUILTIN_') for t in n.targets)]
exec(compile(ast.Module(body=nodes, type_ignores=[]), 'firmware_manifest.py', 'exec'), scope)
url = 'http://su-cloud-production-fw.storage.googleapis.com/0001c848/53/firmware.bin'
assert scope['BUILTIN_BRDG_DOWNLOAD_URL'] + '/firmware.bin' == url
assert parse(url).latest_version == 53
assert parse(url.replace('http:', 'https:')).latest_version == 53
assert parse(url.replace('/53/', '/52/')).latest_version == 52
assert parse(url.replace('0001c848', '0001c845')) is None
assert parse(url.replace('storage.googleapis.com', 'storage.googleapis.com.fake')) is None
assert parse('https://example.com/brdg_02em23_v54.bin').latest_version == 54
try:
    parse(url.replace('/53/', '/999/'))
except FirmwareManifestError:
    pass
else:
    raise AssertionError('Out-of-range firmware accepted')
tree = ast.parse((ROOT / 'coordinator.py').read_text(encoding='utf-8'))
methods = [n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name in ('_effective_firmware_release','_effective_latest_firmware_version')]
cls = ast.ClassDef(name='Coordinator',bases=[],keywords=[],body=methods,decorator_list=[])
exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])), 'coordinator.py','exec'),scope)
c = scope['Coordinator']()
c._firmware_release = None
c.firmware_manifest_url = ''
c._legacy_latest_brdg_firmware_version = 0
assert c._effective_latest_firmware_version == 53
assert c._effective_firmware_release.release_url == url
c._legacy_latest_brdg_firmware_version = 54
assert c._effective_latest_firmware_version == 54
assert c._effective_firmware_release is None
c._firmware_release = Release(55, 'https://example.com/55')
assert c._effective_latest_firmware_version == 55
c._firmware_release = None
c.firmware_manifest_url = 'https://example.com/manifest'
c._legacy_latest_brdg_firmware_version = 0
assert c._effective_latest_firmware_version is None
update = ast.parse((ROOT / 'update.py').read_text(encoding='utf-8'))
method = next(n for n in ast.walk(update) if isinstance(n,ast.FunctionDef) and n.name == 'version_is_newer')
exec(compile(ast.Module(body=[method],type_ignores=[]),'update.py','exec'),scope)
for version in [0, 35, 52, 53, 54, 255]:
    assert scope['version_is_newer'](None,'53',str(version)) == (version < 53)
print('Firmware 53: URL parsing, product scope, custom sources and version comparison passed')

# Native install action is exposed only for the approved release on older firmware.
from enum import IntFlag
from types import SimpleNamespace
class Features(IntFlag):
    INSTALL = 1
    PROGRESS = 2
scope['UpdateEntityFeature'] = Features
method = next(n for n in ast.walk(update) if isinstance(n, ast.FunctionDef) and n.name == 'supported_features')
method.decorator_list = []
exec(compile(ast.Module(body=[method], type_ignores=[]), 'update.py', 'exec'), scope)
for installed in (None, 'unknown', '0', '52', '53', '54'):
    entity = SimpleNamespace(installed_version=installed, latest_version='53', release_url=url, _installing=False)
    assert bool(scope['supported_features'](entity) & Features.INSTALL) == (installed in ('0', '52'))
entity = SimpleNamespace(installed_version='52', latest_version='54', release_url=url, _installing=False)
assert not scope['supported_features'](entity) & Features.INSTALL
print('Native update installation eligibility checks passed')
