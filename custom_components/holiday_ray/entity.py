"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import HolidayRayCoordinator


class HolidayRayEntity(CoordinatorEntity[HolidayRayCoordinator]):
    """Entity attached to the per-country service device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HolidayRayCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=f"{NAME} {coordinator.country}",
            manufacturer=NAME,
            model=f"Public holidays ({coordinator.country})",
            entry_type=DeviceEntryType.SERVICE,
        )
