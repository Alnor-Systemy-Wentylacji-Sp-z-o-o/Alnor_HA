# Alnor integration for Home Assistant

![Alnor](custom_components/alnor_brdg_discovery/brand/logo.png)

[Polski](docs/README_PL.md) · Version **2.0.0**

Alnor connects Home Assistant locally to a BRDG-02EM23 gateway over Modbus TCP.
It provides native entities, a ventilation visualization and a guided RF binding
wizard in one integration. No separate frontend integration is needed.

## Repository layout

- `custom_components/alnor_brdg_discovery/` — integration, translations, frontend and brand assets.
- `pyalnor/` — standalone library source project, published separately on PyPI.
- `tests/` — HA and adapter tests and HA test requirements.
- `scripts/` — validation, testing and package building.
- `docs/` — [Polish guide](docs/README_PL.md), technical documentation and reports.
- `examples/` — example firmware manifest.

Run development commands from the repository root. See the [documentation index](docs/README.md).

## Requirements and supported devices

- Home Assistant 2026.7 or newer (declared installation minimum). Automated HA
  regression tests currently use HA 2026.10.4 / Python 3.14; this does not certify
  every newer or older HA release.
- BRDG-02EM23 reachable on TCP port 502.
- For MAC discovery/recovery, place HA and BRDG on the same local layer-2 network.
  DHCP/ARP visibility is required even for manual IP identification; entering an
  IP alone does not bypass this requirement. Routed VLANs/containers may need
  network changes. A DHCP reservation is recommended.

| Internal model | User-facing model |
| --- | --- |
| VMD-02RPS66 | Ventilation unit manufactured up to 2022 |
| VMD-02RPS66-2 | Ventilation unit |
| VMI-02MC02 | HRQ-SENS-I-CO2 |
| VMS-02C05 | HRQ-SENS-CO2 |
| VMS-02HB04 | HRQ-SENS-RH |

Available readings depend on the physical model and firmware. Zoning boards are
not offered for binding. Unsupported products are not assigned a guessed map.

## Installation and updates

This is a custom integration prepared for Marketplace/HACS distribution. Passing
validators does not mean catalog inclusion, Core acceptance or Works with Home
Assistant certification.

For Marketplace/HACS, add this repository as a custom repository of type
**Integration**:

https://github.com/Alnor-Systemy-Wentylacji-Sp-z-o-o/Alnor_HA

Install **Alnor**, restart HA, then open **Settings → Devices & services → Add
integration → Alnor**. Choose a discovered gateway or enter its address manually.
All already-configured gateways are excluded from the discovery selection.

For manual installation, extract the release asset `alnor-2.0.0.zip` into
`/config/`. It contains `custom_components/alnor_brdg_discovery/`. The separate
`alnor_brdg_discovery.zip` starts at `manifest.json` and belongs directly inside
`/config/custom_components/alnor_brdg_discovery/`.

When updating, replace the complete integration including **frontend**, restart
HA and refresh browser/app clients. Keep the existing config entries.
The manifest pins **pyalnor==0.1.0**, which HA installs as an external dependency
from PyPI. The ZIP no longer contains a copy of the protocol library. Initial
installation requires HA access to PyPI; ventilation remains local afterwards.

For a manual update from a bundled-library build, remove only the obsolete
`/config/custom_components/alnor_brdg_discovery/pyalnor/` subdirectory. Do not
remove the integration entry or HA configuration. The top-level `pyalnor/`
source project in the GitHub repository remains for library development.

## Language and panels

Open **Alnor** in the sidebar for the visualization. As an administrator, use
**Add device** there or **BRDG device → Configuration → Add device** for binding.
The device's native Visit link also opens its gateway-specific wizard. The wizard
is hidden from the sidebar and requires administrator access.

The visualization, wizard, GIF descriptions, status/error messages and extended
fan controls follow the current HA user's language (`hass.locale.language`, with
`hass.language` fallback). Polish and English are supported; other languages fall
back to English. Switching language preserves the wizard step, UID, countdown,
timed-speed draft and layout. User-defined names, product codes, raw diagnostic
states and measurement values are not translated. Shared firmware progress and
approved release notes use the HA **server language**, because update attributes
are shared by all users. Native entity/action labels use HA's normal translations.

Frontend strings are in `custom_components/alnor_brdg_discovery/frontend/assets/alnor-localize.js`. Model-specific image
paths are in `custom_components/alnor_brdg_discovery/frontend/assets/alnor-binding-panel.js`; GIFs are in
`custom_components/alnor_brdg_discovery/frontend/assets/images/`. Copy the complete frontend directory when updating.

## Binding a device

The guided wizard covers the current ventilation unit and the three sensors above.
Older VMD units remain supported by the backend; the wizard does not invent an
unverified preparation procedure for them.

1. Select the gateway and model.
2. Select a free target UID. This assigns the new device; it does not change the
   address of a device that is already bound.
3. Follow the preparation text and GIF. For the ventilation unit, disconnect and
   reconnect power and wait for a steady green LED. For sensors, select Comfort,
   then hold the button for approximately five seconds until the LED alternates
   green/red. Click Done to start the gateway command.
4. For sensors, confirm on the sensor with a single button press, then click
   Done — check binding. Five green flashes indicate successful binding.
5. The result screen shows a countdown/progress bar. A fresh success ends the
   wait immediately; other results are displayed after 30 seconds. A status left
   over from a previous attempt is not accepted as a fresh success.

The latest gateway binding status is visible at every step and may refer to a
previous attempt. Sensor binding is blocked while a ventilation unit reports
binding mode: exit that mode or disconnect its power. Abort remains available
when its HA button entity is available. Success offers Finish or Bind another
device and does not send you back to edit the already-used UID.

## Ventilation controls and readings

The native `fan` entity supports Off, three manual speeds and Standby (`away`),
Auto and Boost presets. The three native speed steps 33/67/100% select speed
levels; they are not the configured fan-output percentages. Custom fan controls
offer all seven modes. A requested mode is retained optimistically for up to
45 seconds while feedback catches up. Actual feedback remains authoritative.

The visualization shows operating modes, unit status, bypass, timed operation
and sensor cards for sensors on the same gateway. It includes indoor humidity
from the unit's own sensor. Outdoor humidity and secondary-heater demand are not
exposed. Fan RPM readings belong to unit data and are enabled by default.
Technical diagnostics may be disabled by default; the control-method diagnostic
also defaults to hidden. User enabled/hidden choices survive reloads.

For each fan, the visualization shows m³/h when fan output and measured flow are
both positive; otherwise it shows fan output %. This display fallback does not
determine whether the unit uses CF. Missing measurements show No reading rather
than an invented zero. A confirmed zero error code shows **0 - no errors**.

### CF and speed settings

The same number entities switch between output % and m³/h based on steering tag
145 (flow methods 1, 2 and 4). Flow settings use RF tags 252–261. The internal tag
135 Absolute maximum flow limits the permitted value and is not shown as a
separate control. Bounds/step also come from the setting metadata.

Steering, the maximum and CF settings refresh in the background every five
minutes at the next normal poll. Failed refreshes retry after at least 30 seconds
at the next poll. The last complete snapshot is retained; an incomplete refresh
blocks setting writes until a good read. A changed steering method invalidates
the old unit-specific settings. Before a CF write, mode, limit and setting
metadata are checked again. Reads/writes are serialized and confirmed values
are not overwritten by an older refresh.

Ordinary percentage speed settings are read with normal data. Percentage Boost
tags 149/150 are read on initial connection, retried if missing, refreshed after
recovery/reload and verified immediately after writes. They are not a five-minute
external-controller synchronization mechanism.

### Timed operation

Choose Low, Medium or High and a duration. Medium/High accept 1–1080 minutes.
**Timed Low currently accepts a raw value 1–255; its time unit still requires
hardware/documentation confirmation.** The UI makes this explicit and performs
no guessed conversion. Remaining time reuses the device's existing 41004 reading;
timed feedback from 41000 is shown and highlighted. Standby, Auto and Boost
remain independent modes. An ordinary mode command may end a timed override.

## Actions and automation

Native `fan`, `select`, `number`, `button` and `update` actions remain available.
Integration actions are listed under **Developer tools → Actions**:

| Action | Target | Data |
| --- | --- | --- |
| `alnor_brdg_discovery.set_operating_mode` | Alnor fan | `mode`: off, away, low, medium, high, auto, boost |
| `alnor_brdg_discovery.set_timed_mode` | Alnor fan | `mode`: low/medium/high; `duration`: integer |
| `alnor_brdg_discovery.set_timed_speed` | Requested operating-mode select | Same timed data; also works without the fan entity |

Example (replace the entity ID with yours):

```yaml
action: alnor_brdg_discovery.set_timed_mode
target:
  entity_id: fan.your_ventilation_unit
data:
  mode: medium
  duration: 30
```

Enum values and service identifiers do not change with the UI language.

## Options, communication and diagnostics

Use the gear beside the gateway entry in **Settings → Devices & services →
Alnor** for options: normal polling 10–300 s (default 30), failures before
recovery 1–10 (default 3), recovery cooldown 30–600 s (default 60), and an optional
firmware manifest URL. **Reconfigure** changes IP/port only after matching the
saved MAC.

A gateway's identity is its MAC; devices behind it use their RF address, not UID.
Recovery prefers current ARP over stale DHCP records and retains entity IDs.
Repairs clears only after a good data read, not merely finding an address.
Incomplete identity reads defer destructive registry cleanup. Data may be
unavailable during an outage; the last read is not reported as a new success.

Download diagnostics from the device menu and inspect **Settings → System →
Logs** / **Repairs** when troubleshooting. Diagnostic exports redact network/RF
identifiers. Custom firmware source URLs and arbitrary manifest errors are not
exposed in update attributes; install progress URLs are redacted. Keep logs and
configuration private when sharing them.

## Firmware

The installed BRDG version is read from the gateway. Firmware 53 is the built-in
approved release; **reading the version never starts an update**. On an older
BRDG, open the update entity and explicitly choose Update. Only the approved
release is installable by this action. The gateway needs Internet access to the
production HTTP download endpoint and restarts during installation. A newer
installed version is not downgraded. Completion requires an actual version
readback; a transient download status alone is not proof of failure or success.

An optional HTTP(S) manifest is checked on startup and then after six hours
(at the next poll); failed checks retry after 15 minutes. Its last good release
information is kept. Custom manifest releases are informational, not arbitrary
firmware-install permissions. Private release URLs/notes are not echoed into HA.

## Removal and limitations

Delete an RF device through its device menu to hide it persistently from HA for
that gateway. Restart/rescan/UID changes do not recreate it. **This does not
unbind it from BRDG**: its UID remains occupied. To remove a gateway, delete its
integration entry. Removing the last active entry removes panels/extensions;
removing one of several leaves the others working. Restart HA if removing files.

mDNS discovery only works if firmware advertises `_alnor-brdg._tcp.local.`.
The device-page and native fan-dialog extensions depend on HA's DOM structure;
they fall back to native controls if unsupported. They are not an approved Core
extension API. Full physical testing across supported hardware/firmware and
routed networks remains separate from automated tests.

Code is MIT licensed; graphics have separate terms in [ASSETS_LICENSE.md](custom_components/alnor_brdg_discovery/ASSETS_LICENSE.md).
See [DISTRIBUTION.md](docs/DISTRIBUTION.md), [TESTING_HA.md](docs/TESTING_HA.md) and
[frontend/README.md](custom_components/alnor_brdg_discovery/frontend/README.md) for packaging, tests and frontend scope.
