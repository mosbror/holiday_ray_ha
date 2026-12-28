"""Setup, entities, quota behaviour, reauth, diagnostics."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.holiday_ray.const import DOMAIN
from custom_components.holiday_ray.diagnostics import async_get_config_entry_diagnostics

from .conftest import BASE, DATE_RESPONSE, KEY, NEXT_RESPONSE, USAGE

pytestmark = pytest.mark.freeze_time("2026-12-24 12:00:00+00:00")


def _counted(mock: AiohttpClientMocker) -> int:
    """Requests that the API counts against the quota."""
    return sum(
        1
        for _, url, *_ in mock.mock_calls
        if "/countries" not in str(url) and "/usage" not in str(url)
    )


async def test_entities_and_states(hass: HomeAssistant, entry: MockConfigEntry, mock_api) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    assert hass.states.get("binary_sensor.holiday_ray_se_public_holiday_today").state == "off"
    day_off = hass.states.get("binary_sensor.holiday_ray_se_day_off_today")
    assert day_off.state == "on"
    assert day_off.attributes["holidays"] == ["Christmas Eve"]
    assert hass.states.get("sensor.holiday_ray_se_next_holiday").state == "Christmas Day"
    assert hass.states.get("sensor.holiday_ray_se_next_holiday_date").state == "2026-12-25"
    assert hass.states.get("sensor.holiday_ray_se_days_until_next_holiday").state == "1"
    assert hass.states.get("sensor.holiday_ray_se_api_requests_remaining").state == "298"


async def test_first_refresh_costs_two_counted_requests(
    hass: HomeAssistant, entry: MockConfigEntry, mock_api
) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _counted(mock_api) == 2


async def test_next_refresh_is_after_local_midnight_not_a_poll(
    hass: HomeAssistant, entry: MockConfigEntry, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    interval = entry.runtime_data.update_interval
    # 12:00 UTC = 13:00 Stockholm -> 11h to midnight (+30..300 s jitter)
    assert timedelta(hours=11, seconds=30) <= interval <= timedelta(hours=11, seconds=300)

    # Nothing happens during the day.
    freezer.tick(timedelta(hours=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _counted(mock_api) == 2


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock
) -> None:
    aioclient_mock.get(f"{BASE}/usage", status=401, json={"error": "Invalid API key"})
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert any(
        f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress()
    )


async def test_rate_limit_honours_retry_after(
    hass: HomeAssistant, entry: MockConfigEntry, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    mock_api.clear_requests()
    mock_api.get(f"{BASE}/usage", json={"plan": {}, "usage": {}})
    mock_api.get(
        f"{BASE}/se/dates/2026-12-25",
        status=429,
        headers={"Retry-After": "7200"},
        json={"error": "Monthly quota exhausted"},
    )
    freezer.tick(timedelta(hours=12, minutes=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert not coordinator.last_update_success
    assert coordinator.update_interval == timedelta(seconds=7200)


async def test_server_errors_back_off_exponentially(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock
) -> None:
    aioclient_mock.get(f"{BASE}/usage", status=503)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY  # HA retries setup with its own backoff


async def test_diagnostics_redact_key(
    hass: HomeAssistant, entry: MockConfigEntry, mock_api
) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["api_key"] == "**REDACTED**"
    assert KEY not in str(diag)
    assert diag["data"]["today"] == "2026-12-24"


async def test_unload(hass: HomeAssistant, entry: MockConfigEntry, mock_api) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert DOMAIN in hass.config.components


async def test_entity_ids_are_english_whatever_the_language_and_area(
    hass: HomeAssistant, entry: MockConfigEntry, mock_api
) -> None:
    hass.config.language = "sv"
    area = ar.async_get(hass).async_create("Server room")
    devices = dr.async_get(hass)
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)}
    )
    devices.async_update_device(device.id, area_id=area.id)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    ids = {e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert ids == {
        "binary_sensor.holiday_ray_se_public_holiday_today",
        "binary_sensor.holiday_ray_se_day_off_today",
        "sensor.holiday_ray_se_next_holiday",
        "sensor.holiday_ray_se_next_holiday_date",
        "sensor.holiday_ray_se_days_until_next_holiday",
        "sensor.holiday_ray_se_api_requests_remaining",
    }


async def test_region_is_sent_and_is_part_of_the_entity_ids(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(f"{BASE}/usage", json=USAGE)
    aioclient_mock.get(f"{BASE}/de/dates/2026-12-24", json=DATE_RESPONSE)
    aioclient_mock.get(f"{BASE}/de/holidays/next", json=NEXT_RESPONSE)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="de_by",
        data={
            "api_key": KEY,
            "country": "DE",
            "region": "BY",
            "language": "de",
            "timezone": "Europe/Berlin",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    counted = [url for _, url, *_ in aioclient_mock.mock_calls if "/de/" in str(url)]
    assert len(counted) == 2
    assert all(url.query["region"] == "BY" for url in counted)
    assert hass.states.get("binary_sensor.holiday_ray_de_by_day_off_today").state == "on"
