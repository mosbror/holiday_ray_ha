"""The Holiday-Ray integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .api import HolidayRayApi
from .const import CONF_API_KEY, CONF_TIMEZONE
from .coordinator import HolidayRayConfigEntry, HolidayRayCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: HolidayRayConfigEntry) -> bool:
    """Set up Holiday-Ray from a config entry."""
    api = HolidayRayApi(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    # Async lookup: a zone's first use reads its data from disk.
    time_zone = (
        await dt_util.async_get_time_zone(entry.data.get(CONF_TIMEZONE, ""))
        or dt_util.get_default_time_zone()
    )
    coordinator = HolidayRayCoordinator(hass, entry, api, time_zone)
    # Raises ConfigEntryAuthFailed (starts reauth) or ConfigEntryNotReady (retry).
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HolidayRayConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: HolidayRayConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
