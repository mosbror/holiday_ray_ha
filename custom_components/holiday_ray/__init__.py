"""The Holiday-Ray integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import HolidayRayApi
from .const import CONF_API_KEY, CONF_BASE_URL, CONF_VERIFY_SSL, DEFAULT_BASE_URL
from .coordinator import HolidayRayConfigEntry, HolidayRayCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: HolidayRayConfigEntry) -> bool:
    """Set up Holiday-Ray from a config entry."""
    api = HolidayRayApi(
        async_get_clientsession(hass),
        entry.data.get(CONF_BASE_URL, DEFAULT_BASE_URL),
        entry.data[CONF_API_KEY],
        verify_ssl=entry.data.get(CONF_VERIFY_SSL, True),
    )
    coordinator = HolidayRayCoordinator(hass, entry, api)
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
