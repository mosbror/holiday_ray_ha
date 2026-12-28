"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import HolidayRayCoordinator

# English entity ID suffixes that differ from the entity key.
_ID_SUFFIXES = {"quota_remaining": "api_requests_remaining"}


class HolidayRayEntity(CoordinatorEntity[HolidayRayCoordinator]):
    """Entity attached to the per-country service device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HolidayRayCoordinator, platform: str, key: str) -> None:
        super().__init__(coordinator)
        # Without this, Home Assistant builds the ID from the area and the translated name.
        area = coordinator.area_code.lower().replace("-", "_")
        self.entity_id = f"{platform}.{DOMAIN}_{area}_{_ID_SUFFIXES.get(key, key)}"
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=f"{NAME} {coordinator.area_code}",
            manufacturer=NAME,
            model=f"Public holidays ({coordinator.area_code})",
            entry_type=DeviceEntryType.SERVICE,
        )
