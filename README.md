# Holiday-Ray for Home Assistant

Public holidays and days off for your smart home, from the [Holiday-Ray API](https://holidayray.dev).
You need an API key; the Free plan is enough. [Create an account or log in at holidayray.dev](https://holidayray.dev) to get one. Covers Sweden, Ukraine, Finland, Norway, Denmark, Germany, Spain and France.

All holiday logic runs in the API. This integration only fetches and displays the answers.

## What you get

| Entity | Meaning |
| --- | --- |
| `binary_sensor` **Public holiday today** | Statutory public holiday (`is_public_holiday`) |
| `binary_sensor` **Day off today** | Practically a day off (`is_day_off`): weekends, holidays, Midsummer Eve, ... |
| `sensor` **Next holiday** | Name (attributes: date, id, type, both flags) |
| `sensor` **Next holiday date** | Date device class |
| `sensor` **Days until next holiday** | Days |
| `sensor` **API requests remaining** (diagnostic) | Your monthly quota left |

Use **Day off today** for automations (alarm clock, heating), **Public holiday today** for payroll-style logic.
"Today" follows the **country's** time zone (taken from the API), not Home Assistant's.

## Install

**Marketplace / HACS** (Home Assistant 2026.11+: Settings > Marketplace; older: HACS): add this
repository as a custom repository (category *Integration*), install **Holiday-Ray**, restart.

**Manual:** copy `custom_components/holiday_ray` to `<config>/custom_components/` and restart.

## Configure

Settings > Devices & services > Add integration > **Holiday-Ray**: enter your API key, pick a country
and a language. The key is checked against `GET /v1/countries`, which does not use your quota.
Germany also asks for a state (or nationwide only). Add the integration once per country or state.
To change an entry's country, state or language, use **Reconfigure** in its menu; entity IDs stay the same. Options: which holidays count for the *next holiday* sensors
(public holidays and days off / public holidays only / days off only).

If the key is revoked, Home Assistant asks you to re-authenticate.

## Quota: how many requests does this use?

| Event | Counted requests |
| --- | --- |
| Refresh (once per day, shortly after local midnight) | 2 (`dates/today`, `holidays/next`) |
| Home Assistant start or integration reload | 2 |
| Key check, country list, quota sensor (`/countries`, `/usage`) | 0 (never counted) |

**Default setup: about 60 to 62 requests/month**, plus 2 per Home Assistant restart. The Free plan
allows 300. There is no fixed polling interval. On errors it backs off (15 min, doubling up to 6 h),
and on `429` it waits for `Retry-After` (capped at 24 h), never in a tight loop.

## No integration? Use YAML

[`yaml/holiday_ray.yaml`](yaml/holiday_ray.yaml) is a drop-in `rest:` package (same quota behaviour),
and [`yaml/automations_examples.yaml`](yaml/automations_examples.yaml) has example automations.

## Development

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

## Releasing

Bump `version` in `manifest.json`, then publish a GitHub release tagged `v<version>` (a bare tag is not
enough). The *Validate* workflow (hassfest, HACS action, ruff, pytest) must pass first.

## License

Copyright (c) 2026 Mosbror. Licensed under the [Apache License 2.0](LICENSE).

The Holiday-Ray name and logo, including the images in `custom_components/holiday_ray/brand/`, are not
covered by that license. All rights to them are reserved.
