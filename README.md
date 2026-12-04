# Alnor integration for Home Assistant

![Alnor](brand/logo.png)

This custom integration connects Home Assistant locally to an Alnor BRDG gateway over Modbus TCP. It discovers supported RF devices behind the gateway and exposes them using native Home Assistant entities.

## Requirements

- Home Assistant 2026.7 or newer.
- Alnor BRDG-02EM23 reachable from Home Assistant.
- TCP port 502 available between Home Assistant and the gateway.
- The gateway and Home Assistant should be in the same local network for automatic MAC-based discovery and address recovery.

## Installation

This repository is prepared for Marketplace/HACS distribution. Public availability
requires a public repository and a published GitHub release with its package attached.

### Marketplace or HACS

Add this repository as a custom repository, category **Integration**:

https://github.com/Alnor-Systemy-Wentylacji-Sp-z-o-o/Alnor_HA

Install **Alnor**, restart Home Assistant, then open
**Settings → Devices & services → Add integration → Alnor**.
Select a detected gateway or enter its IP address manually.

### Manual installation

Download `alnor-<version>.zip` from the GitHub release and extract it into
`/config/`. It contains `custom_components/alnor_brdg_discovery/`, including
`frontend` and `pyalnor`. Restart Home Assistant and add **Alnor**.

The separate asset `alnor_brdg_discovery.zip` is for the Marketplace/HACS installer:
its contents start at `manifest.json` and belong inside
`/config/custom_components/alnor_brdg_discovery/`.

The integration verifies the BRDG product registers before creating the config entry. A physical gateway is identified by its MAC address; its IP address is treated only as current connection information.

## Multiple gateways

Each BRDG creates a separate config entry. When several gateways are connected to the same router, the setup flow displays a list containing the model, IP address and MAC address. Duplicate setup of the same MAC address is blocked.

If DHCP changes a gateway IP address, the integration searches for the saved MAC address, verifies the device on TCP port 502 and updates the config entry automatically. Recovery is performed both from DHCP discovery and after repeated Modbus communication failures.

## RF-device identity

Connected devices are identified by their unique RF address. UID is only the current communication address assigned by a BRDG.

When the same RF address appears at a new UID, Home Assistant keeps the physical RF identity and reloads the relevant entities using the new UID. When an RF device is no longer present in the authoritative BRDG binding list, its stale device and entity registry entries are removed.

The invalid RF values `0x00000000` and `0xFFFFFFFF` are rejected and reported in **Settings → System → Repairs**.

## Supported devices

Confirmed mappings included in this version:

- BRDG-02EM23 gateway.
- VMD-02RPS66-2 ventilation unit.
- VMS-02C05 CO₂ sensor.
- VMS-02HB04 humidity sensor.
- Other models listed in the protocol mapping are exposed only when their register map is confirmed by the integration.

VMI-02MPH04 is intentionally not available for binding until its live-data register map is verified.

## Supported functionality

### Fan

Each supported VMD ventilation unit provides a native `fan` entity:

- turn on and turn off;
- three manual speed levels represented as 33%, 67% and 100%;
- Away, Auto and Boost preset modes.

### Sensors

Depending on the connected model and available registers, the integration exposes:

- operating mode;
- supply and extract fan percentages;
- indoor, outdoor, supply and extract temperatures;
- indoor humidity from the ventilation unit and readings from supported humidity sensors;
- supply and extract airflow;
- CO₂ concentration;
- bypass position;
- preheater demand;
- filter life in days and percent;
- diagnostic error and binding states.

Some technical diagnostic entities are disabled by default and can be enabled from their settings. Fan RPM readings are enabled by default; the internal control-method diagnostic is hidden by default.

### Binary sensors

Supported models may expose filter replacement, defrost, RF communication, fault, invalid-value, CO₂-sensor and humidity-sensor states.

### Select, number and button entities

The integration provides entities for:

- requested operating mode and bypass mode;
- binding model and free target UID;
- supply and extract percentages for standby, low, medium and high modes;
- starting and aborting binding;
- refreshing the device list;
- resetting the filter counter.

## Configuration options

Open the integration menu and select **Configure** to change:

- polling interval: 10–300 seconds;
- consecutive failures before automatic address recovery: 1–10;
- recovery scan cooldown: 30–600 seconds.

Use **Reconfigure** to enter a new host or port manually. The integration accepts the address only if the detected gateway has the same stored MAC address.

## Diagnostics and Repairs

The integration provides downloadable diagnostics with network and RF identifiers redacted.

A Repairs issue is created when:

- the gateway cannot be found after MAC-based recovery;
- a connected device reports an invalid unique RF address.

The issue is removed automatically after communication or identity becomes valid again.

## Data updates

Normal data is polled at the configured interval. Writes use optimistic UI updates followed by readback checks. If a write fails, the integration attempts MAC-based gateway recovery and retries once before returning a translated Home Assistant error.

## Automation examples

Turn on automatic ventilation:

```yaml
action:
  - action: fan.set_preset_mode
    target:
      entity_id: fan.rekuperator_wentylacja
    data:
      preset_mode: auto
```

Enable Boost when CO₂ is high:

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.salon_dwutlenek_wegla
    above: 1000
conditions: []
actions:
  - action: fan.set_preset_mode
    target:
      entity_id: fan.rekuperator_wentylacja
    data:
      preset_mode: boost
mode: restart
```

## Troubleshooting

### Gateway is not found

- Confirm that BRDG has power and appears in the router client list.
- Confirm that Home Assistant can reach the gateway IP.
- Confirm that TCP port 502 is not blocked and that no exclusive Modbus test program is holding the connection.
- Use manual setup with the current IP address if local DHCP/ARP discovery is unavailable.

### Gateway changed its IP address

The integration normally updates it automatically by MAC. If it remains unavailable, verify that Home Assistant and BRDG are in the same layer-2 network or reserve the gateway address in the router DHCP settings. You can also use **Reconfigure** to enter the current IP; a different physical MAC is rejected.

### Duplicate devices after an older version

Version 1.8 performs one-time cleanup of legacy IP/UID registry entries. A remaining inactive device can be removed from its three-dot menu. The BRDG hub is protected from direct removal.

### Remove an RF device from Home Assistant

Use **Delete** in the RF device's three-dot menu. The integration remembers its RF identity for this gateway, so restarts, rescans and UID changes do not add it again. This only removes it from Home Assistant: its BRDG binding remains and its UID is still occupied. Devices removed before version 1.9.12 must be deleted once more after updating to save this preference.

### RF device shows no entities

Check the Repairs dashboard. Invalid or missing RF identity prevents creation of unstable entities. Also verify that the model is supported and that its register map is included in this integration.

## Known limitations

- MAC lookup currently uses Home Assistant DHCP/ARP information. Reading a factory serial number or MAC directly from dedicated BRDG Modbus registers would be more robust across routed VLANs.
- Automatic mDNS discovery is implemented in the integration, but it becomes active only after BRDG firmware advertises `_alnor-brdg._tcp.local.`.
- Firmware update entities are not provided because no verified BRDG/VMD firmware-update protocol or version catalogue has been supplied.
- The custom integration automatically loads its bundled UI adapter from `frontend/`; no separate frontend integration is required. See `frontend/README.md`.
- This package is a custom integration. It is not an accepted Home Assistant Core integration and is not certified under Works with Home Assistant.

## Removal

1. Open **Settings → Devices & services → Alnor**.
2. Open the menu for the gateway config entry and choose **Delete**.
3. Restart Home Assistant if you also remove the files from `/config/custom_components/alnor_brdg_discovery/`.

## Path toward Home Assistant Core and Works with Home Assistant

Before an official submission, the protocol code must be extracted to a public, versioned asynchronous Python package, a real GitHub code owner must be assigned, Home Assistant Core tests must be added, and the documentation must be published in the Home Assistant documentation repository. BRDG firmware should also advertise the supported mDNS service. Certification is a separate review performed by the Home Assistant organization.


## BRDG firmware status

The integration reads the installed BRDG firmware number from register `40004`
(Unit ID 1). The official latest released version can be entered under
**Configure → Options**. A value of `0` means that the latest version is unknown.
Since 1.9.41, the update entity can install the known BRDG-02EM23 firmware 53
on a gateway running an older version. Open the update entity in Diagnostics
and choose Install. The gateway downloads the configured production HTTP URL
itself, using registers 46001–46081 and action 46000=1. Download progress comes
from 46082; installation is confirmed only when 40004 reports version 53.
Other custom releases remain informational. The implementation follows Remote
Access rev. 22, pages 59–61, and has been tested with a simulated gateway;
installation on physical hardware has not yet been verified.

## Automatic latest firmware lookup

Version 1.9.1 accepts a public HTTP/HTTPS firmware manifest URL in integration options. It is checked at startup and every six hours. A failed remote check never makes local ventilation control unavailable; the last successful release value is retained. Both a plain numeric text file and the bundled JSON example are supported.
## Boost supply and extract settings

Each supported VMD receives two editable Home Assistant `number` entities:

- **Boost supply speed** — setting tag `149`;
- **Boost extract speed** — setting tag `150`.

Both use a `0–100%` range with `0.5%` steps. The integration performs the complete generic-settings mailbox transaction atomically, monitors the write status and confirms the new value by reading it back. Periodic reads are cached for five minutes to limit non-cached RF setting traffic; a write is verified immediately.


## Boost settings behavior

Boost supply (tag 149) and Boost extract (tag 150) are editable percentage fields from 0 to 100% with 0.5% resolution. The integration reads both values once after the VMD first becomes available, stores them in the coordinator, and confirms each later write by reading the changed tag back. Writes use the same atomic FC16 block as the Alnor service tool: registers 40949-40952 receive `[tag, 0, raw value, 0]` in a single request.

## Bundled frontend (1.9.56)

Install or update the single Alnor integration, including the entire `frontend/`
directory and `pyalnor/`. Restart HA and reload browser/app clients. The binding
wizard, visualization and fan/device-page controls load automatically, once for
all gateways. No separate Alnor Frontend integration is required.
See [frontend/README.md](frontend/README.md). This remains a custom-integration
profile. Since 1.9.57 panels use the same public registration helper as KNX;
the gateway also exposes a native configuration link. Core acceptance requires
review of the panel design; DOM overrides remain custom extensions. See
`reports/FRONTEND_PRECEDENTS.md` for KNX, ZHA and Z-Wave JS precedents.

## Custom actions and translations (1.9.55)

Actions are registered when the integration is set up, independently of whether
any gateway entry is loaded. Existing action IDs and payloads are preserved:

| Action | Target | Fields |
| --- | --- | --- |
| `alnor_brdg_discovery.set_operating_mode` | VMD `fan` | `mode`: off, away, low, medium, high, auto, boost |
| `alnor_brdg_discovery.set_timed_mode` | VMD `fan` | `mode`: low, medium, high; `duration`: integer |
| `alnor_brdg_discovery.set_timed_speed` | Requested-mode `select` | Same timed fields; compatibility action used by the frontend |

For timed Low, duration is a raw register value from 1 to 255; its unit still
needs hardware confirmation. Medium/High use 1–1080 minutes. Fractions, booleans,
non-finite values and values outside these limits are rejected. No timer write
sequence or 45-second optimistic manual-mode behavior was changed.

When targeting a device or area with `set_timed_speed`, only operating-mode
select entities are called. Explicitly targeting unrelated selectors (such as
bypass or binding UID) raises a translated validation error before writes.
All target/permission resolution is delegated to Home Assistant's entity-action
helpers. Runtime action behavior still requires the later full HA test stage.

```yaml
action: alnor_brdg_discovery.set_timed_mode
target:
  entity_id: fan.rekuperator_wentylacja
data:
  mode: medium
  duration: 30
```

Action names, fields, selector labels and action errors are translated through
`strings.json` and English/Polish translation files. Library error details remain
in local logs and structured diagnostic fields rather than untranslated action
error messages. Firmware updates still require an explicit user action.

### Diagnostics privacy

Downloads redact the config-entry title, host/MAC/RF identifiers, configured URLs,
release text, free-form errors and update-history messages. RF-keyed cache/map
rows receive distinct anonymous labels, preserving their count and UID assignments.
Numeric readings, firmware versions, timestamps and structured update exception
codes/register context remain available. Diagnostics work even if setup did not
finish and do not modify runtime state or perform network requests.


## Testy Home Assistant / Home Assistant tests

Środowisko, zakres i polecenia uruchomienia: [TESTING_HA.md](TESTING_HA.md).
Test environment, scope and commands: [TESTING_HA.md](TESTING_HA.md).

## Distribution and licensing

Release preparation: [DISTRIBUTION.md](DISTRIBUTION.md). Integration and frontend code: MIT ([LICENSE](LICENSE)). Brand and product visual materials have separate terms in [ASSETS_LICENSE.md](ASSETS_LICENSE.md).
