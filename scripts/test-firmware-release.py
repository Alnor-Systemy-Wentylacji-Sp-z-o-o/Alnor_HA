"""Firmware release/availability regression checks without HA dependencies."""
import ast
import re
from collections import namedtuple
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

ROOT = Path(__file__).resolve().parents[1]
Release = namedtuple('Release', 'latest_version release_url release_summary published_at', defaults=[None,None,None])
scope = {'re':re, 'unquote':unquote, 'urljoin':urljoin, 'urlparse':urlparse,
         'FirmwareRelease':Release, 'FirmwareManifestError':ValueError,
         'MIN_BRDG_FIRMWARE_VERSION':0, 'MAX_BRDG_FIRMWARE_VERSION':255}
tree = ast.parse((ROOT / 'firmware_manifest.py').read_text(encoding='utf-8'))
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('_validate_version','_release_from_filename','_release_from_headers') or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('_FIRMWARE_FILENAME_RE','BUILTIN_BRDG_RELEASE','BUILTIN_BRDG_DOWNLOAD_URL') for t in n.targets)]
exec(compile(ast.Module(body=nodes,type_ignores=[]), 'firmware_manifest.py','exec'),scope)
parse = scope['_release_from_filename']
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
except ValueError:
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
