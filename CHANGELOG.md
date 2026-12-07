# Changelog

## 2.0.0

- Organize the repository into custom_components/alnor_brdg_discovery, docs,
  tests and examples; update HACS discovery, CI, packaging and documentation paths.
  Keep the installable layout and version unchanged.
- Pin pyalnor==0.1.0 from PyPI, switch backend and compatibility imports to the
  installed package, and omit protocol source from both integration archives.
  Keep the standalone library source project in the repository.
- Run integration/adapter regressions against the installed distribution,
  verify the package origin and shared API/exception identities, and stage
  exactly the distributed payload for HA tests.
- Fix firmware-manifest startup/options refresh on recently booted hosts:
  distinguish no previous attempt from monotonic time zero. Preserve the
  six-hour refresh and fifteen-minute error retry intervals.
- Reproduce the Linux CI failures with deterministic uptime tests, retaining
  secret-redaction assertions and 100% config-flow coverage.
- Start official Alnor integration release numbering at 2.0.0, including the
  functionality and fixes from the historical 1.9.x test builds.
- Synchronize the manifest, bundled frontend, localization cache versions and
  installation documentation. Preserve existing entities and configuration.
- The standalone pyalnor library uses independent version 0.1.0. Catalog/Core
  acceptance and certification remain separate from this release designation.

## Historical test builds

## 1.9.76

- Localize the visualization, binding wizard, preparation/confirmation GIF descriptions, status/countdown messages, sensor cards, filter confirmation, layout feedback and optional device/fan controls in Polish and English.
- Follow the current HA user's locale on each render, fall back to English, and retain in-progress steps, UID, countdowns and control drafts when switching language. Preserve user-defined names and protocol identifiers.
- Localize shared firmware progress and approved release notes using the HA server language; retain URL redaction and private-metadata restrictions. Correct English binding-model labels.
- Show localized command failures for mode, bypass and filter controls. Use the language-neutral Alnor sidebar title.
- Rewrite PL/EN installation, operation, CF, timed-mode, firmware, removal and troubleshooting documentation to match current behavior, including the unresolved Timed Low unit and network limitations.
- Add catalog/placeholder checks, actual ES-module browser tests for live locale switching and all guide steps, and HA tests for localized firmware messages and redaction.

## 1.9.75

- Recover a changed gateway IP using its MAC identity, prefer current ARP information to stale DHCP records, and retain the serialized transport and existing HA identities. Coalesce concurrent successful recoveries and clear Repairs only after a valid data snapshot.
- Preserve confirmed percentage settings on partial reads only for the same RF identity; defer destructive registry cleanup while bound RF identities cannot be read.
- Refresh steering detection, CF limits and flow settings every five minutes (on the next normal poll), retry failed refreshes after at least 30 seconds, and retain the last complete snapshot. Block setting writes after an incomplete refresh.
- Serialize CF reads and writes, cancel stale background reads after recovery/UID changes, recheck steering and flow limits before writing, and clear optimistic number values on failed writes.
- Add communication regression scenarios using actual HA coordinator, registry, state and service behavior with controlled hardware I/O.

## 1.9.74

- Hide complete custom firmware-source URLs and raw manifest errors from HA states and logs. Publish a stable failure code, valid timestamps and firmware versions. Only the approved public release link/notes are exposed; private custom metadata remains internal.
- Redact URLs in installation progress/history and suppress raw exception text/chaining in reported installation failures, retaining structured Modbus diagnostics.
- Respect user choices for steering-diagnostic enabled/hidden flags on reload. New entities still default to disabled/hidden; internal CF detection continues independently.
- Add real HA regression scenarios for secret-bearing metadata, progress, logs, failed installs and all four registry-preference combinations across repeated reloads.

## 1.9.73

- Fix all seven hassfest brand-image warnings: provide a 256×256 icon with the original 512×512 @2x source, and proportional 256×128 / 512×256 logos with transparent margins cropped.
- Remove identical dark-theme image copies; Home Assistant falls back to the same normal variants. Preserve the artwork and colors.

## 1.9.72

- Binding-model select states/options now use lowercase translation keys (for example `vms-02c05`). Direct select automations must use the lowercase option; existing saved model settings, entity IDs and visible labels are preserved. The binding wizard handles both backend option formats.
- Add Marketplace/HACS metadata, company maintainer, documentation/issue links, category/connectivity metadata and the direct HTTP dependency. Declare config-entry-only setup.
- Add an MIT license for integration/frontend code, separate visual-material notices, two verified ZIP layouts and version/tag checks.
- Add official hassfest/HACS CI and reviewable package artifacts; update GitHub actions to current Node.js 24 versions. Repository visibility, settings and release publication remain manual.

## 1.9.71

- Add an isolated HA 2026.10.4 / Python 3.14 test environment, real config-flow and gateway lifecycle tests, and an Ubuntu GitHub Actions workflow.
- Cover all config-flow statements and branches, including discovery, manual setup, duplicates, reconfiguration, options and validation failures. Test actual platform/registry setup, reload, removal, multiple gateways and failure rollback.
- Use config-entry-scoped registry lookups and via_device_id on newer HA; retain legacy API compatibility. Document the separate, noncanonical Windows check and the required Linux CI run.

## 1.9.70

- Render device names, model names, state text and action messages as text in the ventilation panel; preserve Polish characters and escape HTML in labels and option values.
- Register the shared UI after gateway setup. Keep it while other gateways are loaded, and remove panels and extra JavaScript after the last gateway unloads.
- Restore native device/fan controls in open browser views on unload, and reinstall extensions after adding a gateway again, regardless of script loading order.
- Add backend lifecycle and browser regression tests for teardown, reactivation and unsafe names.

## 1.9.60

- Highlight the matching Low/Medium/High button during timed operation, retaining the timed-mode label. Highlight active timed feedback and a valid positive remaining-time reading in the timed card.
- Clear timed highlights when a normal or special mode takes over; unavailable remaining time is not highlighted.

## 1.9.59

- Fix the communication options dialog returning HTTP 500: use a serializable string field and validate/normalize the firmware URL on submission instead of putting a custom callable in the form schema.
- Show translated URL validation errors next to the field and retain entered values after an error.
- Add real voluptuous-serialize regression tests for default/stored forms, saving, invalid URLs and numeric limits.

## 1.9.58

- Style the visualization header binding link as a button matching Edit layout, retaining native link navigation.

## 1.9.57

- Register custom panels through panel_custom.async_register_panel, following the official KNX integration pattern instead of assembling panel configuration manually.
- Add a standard BRDG configuration URL to the gateway-specific binding wizard, independent of DOM overrides. Preserve the current single-install custom UI.
- Document KNX, ZHA and Z-Wave JS frontend precedents and distinguish native integration-specific frontend features from custom DOM overrides; no Core approval is implied.

## 1.9.56

- Restore a single-install custom integration: the bundled frontend adapter automatically registers visualization, binding wizard/GIFs and device/fan controls when Alnor starts.
- Keep UI code in its own frontend package while removing the separate frontend config flow and component manifest. Preserve action IDs, UI routes and registry-based ownership checks.
- Add a single installation archive containing the integration, library and frontend assets. Update lifecycle tests, asset paths and migration documentation.

## 1.9.55

- Register the three existing entity actions once in async_setup using HA platform helpers; keep IDs/payloads compatible and correctly route timed select actions for device/area targets.
- Move action/field/selector labels into English and Polish translations; translate mode/timed/update failures and reject fractional, boolean and non-finite duration input.
- Harden diagnostics for titles, URLs, free-form errors, firmware history and RF-keyed caches; preserve distinct anonymous map rows and structured update failure context, including after failed setup.
- Add schema, routing, translation/placeholder, diagnostics privacy and update-adapter tests. Correct obsolete quality-scale exemptions for custom actions and HTTP session injection.

## 1.9.54

- Extract visualization, binding wizard/GIFs and native UI extensions into the optional `alnor_frontend` custom component (0.1.0), with its own config flow, assets, lifecycle and tests.
- Remove automatic UI registration, frontend dependency, panel navigation and presentation-only fan markers from the device integration. Preserve native entities, actions and optimistic mode feedback.
- Install the companion separately to retain the previous custom UI. The companion supports all gateways; native dialog/page extensions are an explicit setup choice.
- Add ownership lookup for API-context fan dialogs, lifecycle/rollback and boundary tests, plus browser tests for the device configuration link and native fallbacks.

## 1.9.53

- Expand standalone library tests to cover all executable statements and branches, including real local TCP/RF mailbox failures, serialization and firmware HTTP edge cases.
- Enforce 100% statement and branch coverage in CI. Remove an unreachable readexactly empty-result check and redundant mailbox length guards; retain transport length validation.
- Keep specific write validation reachable and reject non-integer FC16 register values before connecting (pyalnor 0.1.0.dev6).

## 1.9.52

- Define pyalnor 0.1.0.dev5 public API and exception hierarchy, retaining existing HA exception compatibility.
- Add structured Modbus rejection and firmware timeout details, early register validation and API contract tests.

## 1.9.51

- Prepare pyalnor 0.1.0.dev4 as a self-contained project with build configuration, protocol tests and standalone CI. Keep integration boundary and coordinator adapter tests separate.

## 1.9.50

- Audit the HA/library boundary: protocol constants, product IDs, binding definitions and mode/error/status mappings now have one source in pyalnor 0.1.0.dev3.
- Move TCP reachability checks and shared firmware decoding into the library. Keep HA network selection, DHCP/ARP discovery, entity presentation, storage and recovery policy in the adapter.
- Add automated guards against duplicated protocol constants/maps, direct transport reads in integration modules and HA imports in the library.

## 1.9.49

- Extract firmware-source fetching, URL validation, release models and JSON/text/directory parsing into pyalnor 0.1.0.dev2. The HA adapter supplies its shared aiohttp session; approved release metadata, refresh scheduling and cache remain in the integration.
- Read fragmented HTTP responses to completion within the existing size limit; retain HEAD/redirect detection without consuming identified firmware binary bodies.
- Add standalone HTTP and parser tests. Firmware installation remains a separate explicit action.

## 1.9.48

- Move BRDG/VMD/VMI/VMS register reads and decoding into pyalnor.AlnorDeviceApi (0.1.0.dev1), including optional-block handling and speed-setting read fallback.
- Delegate binding, normal/timed ventilation modes, bypass, filter reset, speed settings and verified Boost writes to the library. Retain HA recovery callbacks, cache persistence, ignored devices, identity management and optimistic UI behavior.
- Add device-family, failure, command-order, recovery and coordinator-adapter regression tests.

## 1.9.47

- Extract Modbus transport, tagged settings, BRDG probing, firmware update protocol and VMD mode interpretation into the standalone pyalnor package (0.1.0.dev0).
- Preserve custom-integration installation through compatibility exports from the bundled package; no unpublished PyPI requirement is introduced.
- Add socket-level library tests, direct-import firmware regression tests and wheel/source-distribution build configuration. Remaining device register maps in the coordinator are a subsequent extraction step.

## 1.9.46

- Replace logo assets with the supplied Alnor_logo artwork and icon assets with Alnor_falka, including dark-theme and @2x filenames. Preserve the supplied 512×512 PNG files unchanged.

## 1.9.45

- Continue checking installed firmware after a download-error status, instead of failing immediately: hardware testing showed status 3 followed by a successful update.
- Confirm success from register 40004 and preserve download errors for diagnostics if the five-minute confirmation window expires. Do not resend the update command.

## 1.9.44

- Pass the production firmware directory URL to the gateway self-update register, following Remote Access rev. 22 p. 60, while retaining the full binary URL as the HA release link. This addresses the reported firmware-not-found response; hardware verification is pending.
- Include the download URL and raw register 46082 value in download errors and retain the URL in update diagnostics.

## 1.9.43

- Write and verify only the firmware URL and its NUL terminator instead of padding to all 81 registers. This narrows the rejected FC16 range reported on firmware 48; hardware compatibility remains to be confirmed.
- Report the actual URL register range and retain the stop-before-start behavior on any rejected or unverified URL write.

## 1.9.42

- Include firmware update stage, Modbus function, unit, register address and count in exception messages.
- Keep a timestamped update-stage history in downloadable diagnostics (until restart/reload or the next attempt).
- Stop on explicit Modbus exception replies; only communication failures during start/reboot are treated as potentially accepted commands. No automatic installation or retry was added.

## 1.9.41

- Enable installation of the known BRDG firmware 53 via Ethernet registers 46001–46081 and action 46000=1, following Remote Access rev. 22.
- Verify gateway identity, older installed version and URL readback before starting; never retry the start command automatically.
- Show download progress from 46082 and confirm success only after firmware 53 is read from 40004 after reboot.
- Keep the update entity in Diagnostics so the binding configuration card does not hide it.

## 1.9.40

- Use the supplied BRDG-02EM23 production firmware 53 URL as the default known release when no custom firmware source is configured.
- Recognize versioned production URLs under /0001c848/<version>/firmware.bin without reading the binary payload.
- Installation remains unsupported until the gateway's update command/API is provided; release availability is not an installation action.

## 1.9.39

- Replace the Alnor fan more-info speed strip with seven mode buttons: Off, Away, Low, Medium, High, Auto and Boost. Other fan dialogs remain native.
- Route all seven buttons through the existing native fan mode command, preserving 45-second optimistic feedback and actual device confirmation.
- Retain native controls when the expected HA dialog structure is unavailable.

## 1.9.38

- Extend optimistic speed selection to a 45-second confirmation window for both native fan and mode selector, ending early on actual device confirmation. Extend the fan availability grace to cover this window.

## 1.9.37

- Keep optimistic speed selection until actual VMD mode confirms the command or the existing 15-second polling window expires; a cached requested mode no longer ends the hold early.

## 1.9.36

- Use actual VMD mode 41000 for native fan and mode selector feedback, falling back to valid requested mode only when actual mode is missing.
- Map timed speeds to the corresponding native fan speed and expose timed_mode and remaining_time_minutes attributes. Preserve optimistic command feedback and independent special presets.

## 1.9.35

- Start timed ventilation using only the duration command 41501/41502/41503. Remove the following ordinary 41500 write, which can cancel the timed override.
- Prioritize actual timed mode 41000 over the cached requested mode 41500 in the panel. Keep ordinary and special-mode commands unchanged.

## 1.9.34

- Run timed ventilation through the existing requested-mode select entity, removing the panel's dependency on an enabled fan entity. Keep the fan action for compatibility.
- Explain when the requested-mode control is unavailable instead of only disabling the timed start button.

## 1.9.33

- Add the VMD set_timed_mode action and ventilation panel controls for Low/Medium/High: write duration to 41501/41502/41503, then the normal requested mode to 41500.
- Serialize timed and ordinary mode commands; retain existing manual and special-mode writes.
- Reuse actual mode 41000 and remaining time 41004 for timed status, without synthesizing a countdown or declaring success from the requested mode.
- Medium/High accept 1–1080 minutes. Low accepts raw 1–255 with an explicit unit warning and TODO because the Alnor manual has conflicting metadata for 41501.

## 1.9.32

- Show the selected recuperator's built-in indoor humidity reading in the ventilation panel's unit status section.

## 1.9.31

- Show measured supply/exhaust airflow when both the respective fan output and airflow are positive; otherwise show fan output in percent, including zero or unavailable airflow.

## 1.9.30

- Display ventilation errors using the description enum when the numeric error sensor is disabled or unavailable. Missing error data is no longer shown in green.

## 1.9.29

- End the binding countdown immediately on fresh gateway success, ignoring success left over from an earlier attempt.
- Remember success received during sensor confirmation and show it when proceeding to the result step.

## 1.9.28

- Show the latest gateway binding status and its raw HA state in every wizard step, including preparation, confirmation and the 30-second countdown.

## 1.9.27

- Show live measurement cards for CO2 and humidity sensors below the ventilation panel, scoped to the selected recuperator's gateway.
- Refresh the device and entity lists every 15 seconds so added and removed sensors appear without reopening the panel; preserve layout edits during refresh.

## 1.9.26

- Remove secondary heater information from the ventilation panel.
- Keep fan controls available during a bounded mode-change readback gap and serialize rapid writes.
- Block sensor binding when a recuperator on the same gateway reports pairing error code 254, in both the wizard and backend.

## 1.9.25

- Display "0 - brak błędów" for error code zero in the ventilation panel, even when the description entity has no usable value.

## 1.9.24

- Add HRQ-SENS-I-CO2 and HRQ-SENS-RH to the wizard using the same five-step procedure and GIFs as HRQ-SENS-CO2.
- Simplify the configuration card description and rename its action to "Dodaj urządzenie".

## 1.9.23

- Explicitly hide the replaced Alnor configuration card despite Home Assistant host display styles, preventing duplicate configuration sections.
- Restore native card visibility when navigating to another device.

## 1.9.22

- Replace the Alnor gateway configuration controls with a binding wizard link using a custom frontend extension. Preserve native controls when the extension cannot identify the configuration card.
- Rename the update entity to distinguish update availability from the installed firmware version.

## 1.9.21

- Open the binding wizard from the gateway device configuration link and hide it from the sidebar.
- Select the gateway identified by the device link automatically.

## 1.9.20

- Finish successful binding on a clear success screen with actions to open the gateway or bind another device from step one.
- Reserve UID selection retries for failed attempts and clear the previous UID when restarting.

## 1.9.19

- Use consistent shaded instruction and hint blocks throughout the recuperator and CO2 sensor binding guides.

## 1.9.18

- Clarify the HRQ-SENS-CO2 preparation instructions and remove their list numbering.
- Add the confirmation GIF and explain that five green LED flashes indicate successful binding.
- Remove the duplicate confirmation message and refresh the binding panel cache version.

## 1.9.17

- Add the HRQ-SENS-CO2 surface-mounted sensor binding guide with its preparation GIF and a separate physical confirmation step.
- Start binding after preparation; show the 30-second result countdown after the user confirms pressing the sensor button, without sending a second binding command.

## 1.9.16

- Hide previous gateway binding results for 30 seconds after starting a new attempt, while keeping cancellation available. Refresh the result display when the waiting period ends.

## 1.9.15

- Treat never-pressed HA buttons as available in the binding wizard.
- Allow returning to configuration after success or failure without sending an abort command; remove the stale waiting message.

## 1.9.14

- Add a separate admin binding wizard for Rekuperator: model, free UID, preparation instructions, then explicit binding action.
- Support optional images, alternative text and captions for each instruction.

## 1.9.13

- Use customer-facing names for binding choices and RF device models. Internal binding keys remain stable.
- Remove Zoning Board support and clean up its existing Home Assistant registry entries.
- Fall back to the default binding model when a removed model was previously selected.
- Add source strings and local validation checks as preparation for Core.

## 1.9.12

- Removing an RF device in Home Assistant now persists its RF identity so restarts, rescans and UID changes do not recreate it.
- The physical BRDG binding remains unchanged and its UID stays occupied.
- Redacted the saved list of removed RF identities in diagnostics.

## 1.9.11

- Removed both experimental unbind methods (commands 2 and 4) after hardware tests showed neither worked.
- Removed their buttons and translations, and automatically clean up saved test-button entities during setup.

## 1.9.11b1 - TEST
- Added two experimental per-device unbind buttons:
  - Method A writes `(UID << 8) | 2` to BRDG register 43004.
  - Method B writes `(UID << 8) | 4` to BRDG register 43004.
- Before each test the integration snapshots the occupied UID list.
- After the command it verifies whether the selected UID disappeared.
- If the UID remains bound, the integration sends the documented binding-abort command and reports a visible HA error.
- If the UID disappears, the integration reloads itself so the device is removed from HA and the UID becomes free.
- This is an experimental build; commands 2 and 4 are hypotheses, not documented unbind commands.

## 1.9.10

- RF device names now show the currently assigned BRDG UID directly in the Home Assistant device list.
- Added a diagnostic `Current UID` entity to every supported RF device, not only the zoning board.

## 1.9.9

- Home Assistant can now remove RF child devices without the integration rejecting the operation. The BRDG hub itself remains protected.
- Native fan UI now separates manual speeds from special presets: Manual is shown as the active operating mode for Off/Low/Medium/High, while Away/Auto/Boost are shown as special modes.
- While Away/Auto/Boost is active, the native fan entity no longer reports a manual percentage, preventing a manual speed from appearing selected at the same time.
- Selecting Manual re-enables manual speed control using the last selected manual speed (Low by default).

## 1.9.7


## 1.9.8

- Added incoming/listening binding for the zoning board product type `0x0001C89C`.
- Added stable RF identity and basic diagnostic entities for the zoning board: product type, current UID and firmware version.
- Zoning-specific I/O registers are intentionally not exposed until their register map is verified.

- Fixed Boost writes to reproduce the confirmed Alnor service-tool transaction exactly.
- Tags 149 and 150 are now written with one atomic Modbus FC16 request starting at register `40949`.
- The four written words are `[tag, 0, raw percentage value, 0]`; for example, Boost supply 90% is `0095 0000 00B4 0000`.
- Removed the unreliable split write that first wrote `40951-40952` and then triggered the tag separately through `40949`.
- Kept post-write tag readback verification, so Home Assistant accepts the new value only when VMD reports it back.

## 1.9.6

- Fixed Boost tag reads timing out before the VMD RF response arrived.
- Increased generic setting read timeout to 20 seconds and write status timeout to 30 seconds.
- Prevented stale value `2` in register 40954 from being mistaken for completion of a new write.
- Kept Boost percentage boxes editable while the first read is pending.
- Added `readback_confirmed` attribute and warning logs for failed initial reads.

# Changelog

## 1.9.5

- Boost percentage fields remain editable whenever the VMD is online, even if the first generic-setting read fails.
- Initial reads for tags 149 and 150 now reject stale 409xx mailbox data and wait for the expected percentage data type.
- Last confirmed Boost values are persisted by RF identity and restored after restart or UID migration.
- Every Home Assistant start still performs one fresh read of both Boost tags; cached values are only a fallback.
- A successful write is stored only after the same tag is read back and matches the requested percentage.

## 1.9.4

- Boost supply (tag 149) and Boost exhaust (tag 150) now use editable percentage number boxes, matching the other VMD speed settings.
- The two Boost values are read once when a VMD is first connected after integration startup and then retained locally instead of being polled periodically.
- If an initial tag read fails, only the missing value is retried on the next coordinator refresh.
- Every Boost write is confirmed immediately by reading the same tag back; the displayed value is updated only after the readback matches.

## 1.9.3

- Added editable Boost supply setting using generic setting tag `149`.
- Added editable Boost exhaust setting using generic setting tag `150`.
- Both Home Assistant number entities use the `0–100%` range with `0.5%` steps.
- Added atomic generic-setting transactions using `40911/40901-40910` for reads and `40951-40952/40949` for writes.
- Added write-status monitoring through register `40954` and immediate readback verification.
- Added a five-minute read cache to avoid unnecessary non-cached RF setting queries.

## 1.9.2

- Added firmware version discovery from binary filenames such as `brdg_02em23_v53.bin`.
- Added support for direct binary URLs, HTTP redirects to the current binary, and HTML directory listings.
- The checker never downloads the firmware binary body; it reads the version from the resolved filename.
- When a directory lists multiple matching files, the highest numeric version is selected.
- Existing JSON and plain-number sources remain supported.

## 1.9.0

- Reads the BRDG firmware version from holding register `40004` (Unit ID 1).
- Exposes the installed version as gateway device information and a diagnostic sensor.
- Adds a read-only firmware `update` entity that reports whether a newer version is available.
- Adds an option for the official latest released firmware number; `0` means unknown.

# Changelog

## 1.8.0

- Added stable gateway identity based on the normalized physical MAC address.
- Added multi-gateway discovery and selection with IP, MAC and model details.
- Added automatic DHCP address recovery during runtime and at startup.
- Added optional mDNS/Zeroconf discovery for `_alnor-brdg._tcp.local.`.
- Added stable RF-device identity based on the verified RF unique address.
- Added automatic RF UID migration and stale duplicate cleanup.
- Added native `fan` entities for VMD ventilation units.
- Added diagnostics, Repairs issues, reconfiguration and communication options.
- Migrated runtime storage to `ConfigEntry.runtime_data`.
- Added entity, exception and icon translations in English and Polish.
- Added entity categories and disabled noisy diagnostic entities by default.
- Added automatic stale registry-device cleanup and safe manual removal support.
- Updated the Alnor frontend panel to use stable entity identities instead of localized names.
- Added quality-scale tracking and detailed English and Polish documentation.

## Known external requirements

The package cannot itself complete Home Assistant Core review or Works with Home Assistant certification. A public integration owner, a public versioned protocol package, Core tests, published official documentation, BRDG mDNS firmware support and the certification process are still external project steps.

## 1.9.1

- Replaced the manually entered latest BRDG firmware number with a remote manifest URL.
- Added asynchronous JSON/plain-text manifest fetching through the Home Assistant web session.
- Added six-hour refresh, 15-minute retry, validation, size limits and last-known-good caching.
- Added release URL, notes, publication date and source diagnostics to the firmware update entity.
