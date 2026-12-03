# Public API (0.1.0.dev6)

Import supported entry points from `pyalnor`. The same symbols remain available
from their existing modules for compatibility. Private names beginning with `_`
are implementation details. Constants and mode dictionaries are available in
`pyalnor.const` and `pyalnor.modes`; callers should not mutate them.

## Transport and device operations

- `AlnorModbusClient(host, port=502, timeout=3.0)` serializes operations per
  instance. Each operation opens and closes its TCP connection. Timeout is in
  seconds and applies to connection/individual reads, not the whole batch.
- `read_batch(requests)` accepts `(key, unit_id, address, count)` tuples and
  returns `{key: list[int]}`. Keys should be unique. Addresses use the documented
  Alnor register numbers directly. Unit IDs: 1..247. Reads: 1..125 registers;
  FC16 writes: 1..123. Empty batches return `{}` without connecting. The result
  is all-or-error; successful earlier reads are not returned on failure.
- `write_register(unit_id, address, value)` and
  `write_registers(unit_id, address, values)` perform FC06/FC16 writes.
- `read_setting_by_tag(unit_id, tag, *, expected_data_type=None,
  response_timeout=20.0)` and `write_setting_by_tag(unit_id, tag, low_word,
  high_word=0, *, status_timeout=30.0)` serialize the shared RF mailbox.
- `AlnorDeviceApi(get_client, *, write_register=None, write_registers=None)`
  resolves the current shared client for each operation. Optional async callbacks
  use the same arguments as the client's write methods and may implement adapter
  recovery. Exceptions raised by user callbacks propagate unchanged.
- Device reads: `read_hub()`, `read_identity(uid)` (RF address, product ID),
  `read_bound_uids()`, `read_device(uid, product)`, `read_speed_settings(uid)`,
  `read_percent_setting(uid, tag)`.
- Commands: `start_binding(uid, product_id, binding_type)`, `abort_binding()`,
  `reset_filter(uid)`, `set_speed_setting(uid, key, value)`, `set_bypass(uid, value)`,
  `async_set_vmd_mode(uid, mode, duration=None)`,
  `write_percent_setting(unit_id, tag, value)` (returns confirmed percentage).
  `async_write_register`/`async_write_registers` expose the configured write policy.
- CF settings (PRS v35): `read_fan_steering_method(uid)` reads tag 145.
  Methods 1, 2 and 4 use flow; method 0 uses direct PWM demand and method 3
  controls pressure. `read_flow_setting(uid, tag)` supports tags 252–261 and
  read-only tag 135 (absolute maximum flow), returning `value`, `minimum`,
  `maximum`, `step`, `data_type`. Values are in m³/h. `write_flow_setting(uid,
  tag, value)` writes tags 252–261 only and returns the verified readback.
  RF encoding comes from Remote Access rev22 Appendix A, independent of the
  direct BMS register's FLOAT32 representation. Unsupported encodings fail.

Snapshots remain dictionaries for compatibility. Optional device blocks may fail
independently: missing keys/`None` mean no valid reading, not zero. Hub reads and
identity failures propagate. Existing VMD timing units/limits and write sequence
are preserved, including the TODO about the Low register's documented units.

## Discovery, modes and firmware

- `probe_brdg(host, port=502, timeout=2.5)` returns a boolean for gateway identity;
  unavailable/malformed/non-BRDG responses return `False`.
- `tcp_port_open(host, port, timeout=0.35)` checks reachability only; `False` does
  not distinguish refusal from timeout.
- `effective_mode(device)` returns the requested-mode code corresponding to the
  actual device mode, or the existing fallback/`None`.
  `mode_confirmed(device, expected)` checks confirmation, preserving timed-mode
  distinctions. `decode_firmware_version(raw)` returns raw, firmware and feature
  versions as a dictionary.
- `FirmwareRelease` is an immutable record containing `latest_version`,
  `release_url`, `release_summary`, `published_at`.
- `validate_manifest_url(value)` normalizes an HTTP(S) source URL; empty means
  unconfigured. `parse_firmware_manifest(text, source_url=None)` returns a release.
- `async_fetch_firmware_manifest(session, url)` uses the caller's aiohttp session;
  the caller owns its lifetime. Fetching a release never installs firmware.
- `encode_firmware_url(url)` accepts an ASCII HTTP URL up to 161 bytes without NUL.
- `async_install_firmware(get_client, url, target, report, *, timeout=300)`
  explicitly starts one update and returns the raw firmware register after
  confirming the target version. `target` is an integer 0..255. The deadline in
  seconds covers polling after the start command, not the preceding writes.
  `report(message, percentage)` is synchronous; percentage may be `None`.
  Legacy Polish progress messages are retained for compatibility with the HA UI;
  their wording is diagnostic, not a machine-readable status contract.

## Exceptions

All library-defined failures derive from `AlnorError`:

| Exception | Meaning / compatibility |
| --- | --- |
| `AlnorValidationError` | Invalid input; also a `ValueError`. |
| `AlnorModbusError` | Existing compatibility base for Modbus failures. |
| `AlnorConnectionError` | Connection failure, timeout or incomplete response; derives from `AlnorModbusError`. |
| `AlnorProtocolError` | Malformed response or explicit gateway rejection; derives from `AlnorModbusError`. |
| `AlnorSettingVerificationError` | Write could not be confirmed; derives from `AlnorModbusError`. |
| `FirmwareManifestError` | Firmware source fetch/parse failure. |
| `FirmwareUpdateError` | Firmware precondition/verification failure; also a `ValueError`. |
| `FirmwareUpdateTimeout` | Target version not confirmed; derives from `FirmwareUpdateError`. |

For explicit Modbus rejections, inspect `exception_code`, `unit_id`, `function`,
`address`, `count` on the exception. They are `None` when no such context exists.
The original network exception remains in `__cause__`. Do not parse error text.
`FirmwareUpdateTimeout` exposes `target_version` and `last_download_status`.
It does not prove installation failed: check the actual version before retrying.
Malformed protocol replies and explicit Modbus rejections abort update polling;
connection losses may indicate a reboot and are tolerated during confirmation.

`asyncio.CancelledError` propagates. Cancellation cannot undo a write already
accepted by hardware. The library does not automatically repeat firmware start
commands or unconfirmed setting writes. Programmer errors and exceptions from
caller-provided callbacks are not wrapped.
