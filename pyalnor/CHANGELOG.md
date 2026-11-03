# Changelog

## 0.1.0.dev5

- Define public exports and a shared exception hierarchy with compatible legacy imports.
- Distinguish transport, protocol, input and firmware failures; expose structured Modbus and firmware timeout context.
- Validate register ranges before connecting; preserve cancellation and original error causes.
- Document API, callback ownership, partial snapshots and retry semantics.

## 0.1.0.dev4

- Prepare a self-contained project with its own build configuration and protocol tests.
- Keep Home Assistant adapter tests outside this project.
