# Changelog

## 0.1.0

- Prepare the first public PyPI release with company authorship/maintenance,
  MIT SPDX metadata, project links and an installable wheel/source distribution.
- Preserve the protocol API and behavior of 0.1.0.dev6; no gateway command changes.
- Add a manual release workflow with a build-only default, Python 3.11/3.14
  tests, tag/version agreement, artifact tests and PyPI Trusted Publishing.
- The 0.x API remains classified Alpha; automated tests do not imply hardware
  certification across all gateway and VMD firmware versions.

## 0.1.0.dev6

- Handle ACK (Modbus exception 5) from an uninitialized RF mailbox and during response polling: select the tag once, wait within the response deadline, and preserve other exceptions.
- Accept valid UINT8 RF mailbox type 0x00; inspect unit-resolution unsigned integer widths when reading fan steering instead of assuming one returned width.
- Add PRS v35 CF steering detection and flow setting tags 252–261, with RF encoding validation, limits and verified writes; tag 135 is read-only.
- Cover 100% of statements and branches with standalone tests; enforce the threshold in CI.
- Test RF mailbox wire transactions, stale replies/statuses, timeouts, partial frames, cancellation, serialization and firmware source/install failures.
- Remove unreachable stream checks and duplicate mailbox guards; validate FC16 integer values before opening a connection.

## 0.1.0.dev5

- Define public exports and a shared exception hierarchy with compatible legacy imports.
- Distinguish transport, protocol, input and firmware failures; expose structured Modbus and firmware timeout context.
- Validate register ranges before connecting; preserve cancellation and original error causes.
- Document API, callback ownership, partial snapshots and retry semantics.

## 0.1.0.dev4

- Prepare a self-contained project with its own build configuration and protocol tests.
- Keep Home Assistant adapter tests outside this project.
