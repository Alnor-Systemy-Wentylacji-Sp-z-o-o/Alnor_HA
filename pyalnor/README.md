# pyalnor

Asynchronous Modbus TCP library for Alnor BRDG gateways, independent of Home Assistant.
Development version: **0.1.0.dev6**. Python 3.11 or newer; HTTP release discovery uses aiohttp.

## Install and test

Run these commands in this directory (or copy this entire directory into its own repository first):

```sh
python -m venv .venv
# Activate .venv using your platform's standard activation command.
python -m pip install . build
python scripts/test.py
python -m build
```

Tests import the installed package. They cover local TCP frames, device register maps,
commands, firmware parsing and local HTTP responses, reachability, mode decoding and
firmware update scenarios with a simulated gateway. They never contact physical hardware.
Home Assistant adapter tests are maintained by the integration, outside this project.
The source distribution includes the tests and their helper scripts.

## Usage

```python
import asyncio
from pyalnor import AlnorModbusClient, AlnorDeviceApi

async def main():
    client = AlnorModbusClient("192.168.0.115")
    api = AlnorDeviceApi(lambda: client)
    print(await api.read_hub())

asyncio.run(main())
```

The client opens/closes connections for operations and serializes concurrent requests.
Share one client per gateway. Imports do not scan networks or install firmware.
Firmware installation requires an explicit call to `async_install_firmware`.
`async_fetch_firmware_manifest` in `pyalnor.firmware_manifest` accepts an existing
`aiohttp.ClientSession` owned and closed by the caller.

## Layout and releases

The package modules are in this directory. Explicit setuptools package mapping keeps
this layout compatible with the temporarily bundled Home Assistant integration.
Only package modules are included in the wheel; tests and scripts are in the sdist.
This directory is self-contained and can become a separate repository without changes.

Publication is still pending: confirm the PyPI name, license, maintainer and public
repository, polish the public API/errors, then configure releases. The classifier
`Private :: Do Not Upload` intentionally prevents premature publication.

See [API.md](API.md) for public entry points, exception fields, callback ownership and retry semantics.

## Coverage

```sh
python -m pip install ".[test]"
python -m coverage run scripts/test.py
python -m coverage report
python -m coverage html
```

Run from this directory after installing the library. CI requires 100% of executable
statements and branches. Tests use local TCP/HTTP peers and controlled clocks or
transport failures; this does not replace hardware validation.
