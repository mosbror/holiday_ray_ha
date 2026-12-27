<INSTRUCTIONS>
# Holiday-Ray Home Assistant Integration Guidelines

## Project Purpose
This repository contains the Home Assistant custom integration for Holiday-Ray. It should provide sensors/binary sensors that surface holiday data from the Holiday-Ray API and be suitable for HACS distribution.

## Scope
- Only integrate with the Holiday-Ray API; do not reimplement holiday calculations locally.
- Prefer read-only entities (sensors/binary_sensors). Avoid switches unless explicitly required.
- Keep the integration lightweight and focused on holiday automation use cases.

## Repository Structure
- All runtime files live under `custom_components/holiday_ray/`.
- Translations in `custom_components/holiday_ray/translations/`.
- HACS metadata lives at repo root (`hacs.json`).
- Documentation at repo root (`README.md`).

## Coding Conventions
- Python follows Home Assistant core style.
- Avoid non-ASCII unless required by user-facing text.
- Use `DataUpdateCoordinator` for API polling.
- Keep config flow UI-first (no YAML-only setup).

## Testing Guidelines
- Prefer pytest when adding tests.
- Add tests for new entities and coordinator logic where feasible.

## Non-Goals
- Implementing holiday calculations locally
- UI dashboards or Lovelace cards
- Writing back to the Holiday-Ray API

## Notes
- This integration is intended for local/personal use first, then HACS release later.
</INSTRUCTIONS>
