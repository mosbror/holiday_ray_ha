"""Config, reauth and options flows."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.holiday_ray.const import DOMAIN

from .conftest import BASE, KEY


async def _start(hass: HomeAssistant, key: str = KEY):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": key})


async def test_full_flow(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    assert result["step_id"] == "country"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "fi"})
    assert result["step_id"] == "language"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"language": "sv"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["country"] == "FI"
    assert result["data"]["timezone"] == "Europe/Helsinki"
    assert result["data"]["language"] == "sv"
    assert result["result"].unique_id == "fi"
    # The key check itself only used the free /countries endpoint.
    assert str(mock_api.mock_calls[0][1]) == f"{BASE}/countries"


async def test_invalid_auth(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/countries", status=401, json={"error": "Invalid API key"})
    result = await _start(hass, "bad")
    assert result["errors"] == {"base": "invalid_auth"}


async def test_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/countries", status=502)
    result = await _start(hass)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_duplicate_country_aborts(
    hass: HomeAssistant, entry: MockConfigEntry, mock_api
) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "se"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, entry: MockConfigEntry, mock_api) -> None:
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"api_key": "hrk_new_placeholder"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data["api_key"] == "hrk_new_placeholder"


async def test_reauth_wrong_key(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock
) -> None:
    aioclient_mock.get(f"{BASE}/usage", status=401, json={"error": "Invalid API key"})
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": "nope"})
    assert result["errors"] == {"base": "invalid_auth"}


async def test_options_flow(hass: HomeAssistant, entry: MockConfigEntry, mock_api) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_filter": "public_holiday"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["next_filter"] == "public_holiday"


@pytest.mark.parametrize(
    ("choice", "title", "unique_id"),
    [("BY", "Holiday-Ray DE-BY", "de_by"), ("nationwide", "Holiday-Ray DE", "de")],
)
async def test_region_step_for_a_country_with_regions(
    hass: HomeAssistant, mock_api, choice: str, title: str, unique_id: str
) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "de"})
    assert result["step_id"] == "region"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"region": choice})
    assert result["step_id"] == "language"
    with patch("custom_components.holiday_ray.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"language": "de"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title
    assert result["result"].unique_id == unique_id
    assert result["data"].get("region") == (None if choice == "nationwide" else choice)
